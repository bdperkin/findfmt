"""Streaming TTY pager buffer and subprocess delivery for ``findfmt.cli.terminal``."""

from __future__ import annotations

import contextlib
import io
import os
import shlex
import subprocess
import sys
from typing import TYPE_CHECKING

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

from findfmt.utils._safe_which import safe_which
from findfmt.utils.strings import strip_ansi_escapes

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import IO, TextIO

    from findfmt.cli.terminal import PagerController

__all__: list[str] = []

_PAGER_ABORT_WAIT_SECONDS = 1.0
_MIN_QUOTED_TOKEN_LEN = 2


def _resolve_subprocess_stdout(target: TextIO) -> TextIO | None:
    """Return target stream for Popen stdout when it is a distinct OS-backed stream."""
    if target is sys.stdout:
        return None

    try:
        target.fileno()
    except (OSError, io.UnsupportedOperation, AttributeError):
        return None

    return target


def _unquote_windows_token(token: str) -> str:
    """Strip one pair of matching outer quotes preserved by ``shlex.split(posix=False)``."""
    if len(token) >= _MIN_QUOTED_TOKEN_LEN and token[0] == token[-1] and token[0] in {'"', "'"}:
        return token[1:-1]

    return token


def _split_pager_tokens(pager_env: str, *, posix: bool) -> list[str] | None:
    """Split ``pager_env`` into argv tokens for POSIX or Windows quoting."""
    try:
        tokens = shlex.split(pager_env, posix=posix)
    except ValueError:
        return None

    if not posix:
        return [_unquote_windows_token(token) for token in tokens]

    return tokens


def _resolve_pager_command(env: Mapping[str, str] | None = None) -> list[str] | None:
    """Resolve an executable pager command argv from ``PAGER`` or system defaults."""
    active_env = os.environ if env is None else env
    pager_env = active_env.get("PAGER")
    if pager_env is not None:
        if not pager_env.strip():
            return None

        tokens = _split_pager_tokens(pager_env, posix=(os.name != "nt"))
        if tokens is None:
            return None

        exe = safe_which(tokens[0], env=active_env)
        return [exe, *tokens[1:]] if exe is not None else None

    less_path = safe_which("less", env=active_env)
    if less_path is not None:
        return [less_path, "-R"]

    more_path = safe_which("more", env=active_env)
    return [more_path] if more_path is not None else None


def _terminate_pager_process(proc: subprocess.Popen[str]) -> None:
    """Terminate and reap a pager subprocess with bounded kill escalation."""
    with contextlib.suppress(OSError):
        proc.terminate()

    try:
        proc.wait(timeout=_PAGER_ABORT_WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            proc.kill()

        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            proc.wait(timeout=_PAGER_ABORT_WAIT_SECONDS)
    except OSError:
        pass


class _SafeSubprocessPager:
    """Rich-compatible pager executing vetted argv lists without ``shell=True`` (#923)."""

    def __init__(self, target: TextIO, env: Mapping[str, str] | None = None) -> None:
        """Initialize subprocess pager targeting ``target`` with optional ``env``."""
        self._target = target
        self._env = env

    def show(self, content: str) -> None:
        """Display ``content`` through a vetted pager executable or write directly."""
        cmd = _resolve_pager_command(self._env)
        if cmd is None:
            self._target.write(content)
            self._target.flush()
            return

        try:
            proc = subprocess.Popen(  # noqa: S603 - vetted executable args list
                cmd,
                stdin=subprocess.PIPE,
                stdout=_resolve_subprocess_stdout(self._target),
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
            )
        except OSError:
            self._target.write(content)
            self._target.flush()
            return

        try:
            proc.communicate(content)
        except BaseException:
            if proc.stdin is not None:
                with contextlib.suppress(OSError):
                    proc.stdin.close()

            _terminate_pager_process(proc)
            raise


class _StreamingPagerStream(io.StringIO):
    """Streaming TTY output adapter that buffers at most one screenful before paging.

    Buffers chunks up to ``term_height`` lines without writing to stdout so lines
    ``1..H`` are never duplicated. If output finishes within one screenful, the
    buffer is flushed once to stdout. Once ``term_height`` is exceeded, a streaming
    pager subprocess (or injected ``pager_impl``) is engaged and subsequent chunks
    stream directly without unbounded RAM buffering.
    """

    def __init__(
        self,
        pager_ctrl: PagerController,
        *,
        preserve_raw: bool = False,
    ) -> None:
        """Initialize streaming pager adapter for ``pager_ctrl``."""
        super().__init__()
        self._pager_ctrl = pager_ctrl
        self._target = pager_ctrl.stream
        self._preserve_raw = preserve_raw
        self._color_active = not pager_ctrl.console.no_color
        self._buffer: list[str] = []
        self._complete_lines = 0
        self._has_trailing_partial = False
        self._pager_engaged = pager_ctrl.should_page(0)
        self._direct_mode = False
        self._proc: subprocess.Popen[str] | None = None
        self._pipe: IO[str] | None = None

    def _count_chunk_lines(self, out: str) -> int:
        """Update incremental line count in O(len(out)) and return total lines."""
        if not out:
            return self._complete_lines + (1 if self._has_trailing_partial else 0)

        self._complete_lines += out.count("\n")
        self._has_trailing_partial = not out.endswith("\n")
        return self._complete_lines + (1 if self._has_trailing_partial else 0)

    def _fallback_to_direct(self) -> None:
        """Flush buffered chunks to target stream and switch to direct streaming."""
        self._direct_mode = True
        self._target.write("".join(self._buffer))
        self._buffer.clear()

    def _close_subprocess(self, *, terminate: bool = False) -> None:
        """Close active pager stdin pipe and reap (or terminate on abort) child subprocess."""
        if self._pipe is not None:
            with contextlib.suppress(BrokenPipeError, OSError):
                self._pipe.close()

            self._pipe = None

        if self._proc is not None:
            proc = self._proc
            self._proc = None
            if terminate:
                _terminate_pager_process(proc)
            else:
                with contextlib.suppress(OSError):
                    proc.wait()

    def _write_pipe(self, pipe: IO[str], chunk: str) -> None:
        """Write chunk to active pager stdin, normalizing early exit to BrokenPipeError."""
        try:
            pipe.write(chunk)
        except OSError as err:
            self._close_subprocess()
            raise BrokenPipeError from err

    def _start_subprocess_pager(self) -> None:
        """Spawn streaming pager subprocess and drain buffered lines into its stdin."""
        cmd = _resolve_pager_command(self._pager_ctrl.env)
        if cmd is None:
            self._fallback_to_direct()
            return

        try:
            proc = subprocess.Popen(  # noqa: S603 - vetted executable args list
                cmd,
                stdin=subprocess.PIPE,
                stdout=_resolve_subprocess_stdout(self._target),
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
            )
        except OSError:
            self._fallback_to_direct()
            return

        if proc.stdin is None:
            with contextlib.suppress(OSError):
                proc.wait()

            self._fallback_to_direct()
            return

        self._proc = proc
        self._pipe = proc.stdin
        payload = "".join(self._buffer)
        self._buffer.clear()
        self._write_pipe(proc.stdin, payload)

    def _engage_pager(self) -> None:
        """Engage custom Rich pager_impl or streaming pager subprocess."""
        self._pager_engaged = True
        if self._pager_ctrl.pager_impl is None:
            self._start_subprocess_pager()

    @override
    def write(self, s: str) -> int:
        """Write chunk, buffering up to one screenful before streaming to pager."""
        out = s if (self._color_active or self._preserve_raw) else strip_ansi_escapes(s)
        if self._pipe is not None:
            self._write_pipe(self._pipe, out)
            return len(out)

        if self._direct_mode:
            self._target.write(out)
            return len(out)

        self._buffer.append(out)
        line_count = self._count_chunk_lines(out)
        if self._pager_engaged:
            if self._pager_ctrl.pager_impl is None:
                self._start_subprocess_pager()
        elif self._pager_ctrl.should_page(line_count):
            self._engage_pager()

        return len(out)

    @override
    def flush(self) -> None:
        """Flush active streaming destination if already engaged."""
        if self._pipe is not None:
            with contextlib.suppress(BrokenPipeError, OSError):
                self._pipe.flush()
        elif self._direct_mode:
            self._target.flush()

    @override
    def close(self, *, flush_unpaged: bool = False) -> None:
        """Close stream, optionally flushing unpaged buffered lines on interrupt."""
        if flush_unpaged and not self._pager_engaged and not self._direct_mode and self._buffer:
            self._target.write("".join(self._buffer))
            self._target.flush()

        self._buffer.clear()
        self._close_subprocess(terminate=True)
        super().close()

    def finish(self) -> None:
        """Complete output delivery by closing pager subprocess or flushing buffer."""
        if self._pipe is not None or self._proc is not None:
            self._close_subprocess()
            return

        if self._direct_mode:
            self._target.flush()
            return

        if not self._buffer:
            return

        content = "".join(self._buffer)
        self._buffer.clear()
        if self._pager_engaged:
            if self._preserve_raw and self._pager_ctrl.pager_impl is not None:
                with contextlib.suppress(BrokenPipeError):
                    self._pager_ctrl.pager_impl.show(content)
            else:
                self._pager_ctrl.display(content)
        else:
            self._target.write(content)
            self._target.flush()
