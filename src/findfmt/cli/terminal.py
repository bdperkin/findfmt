"""Terminal control, interactive paging, and ANSI color management."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from typing import TYPE_CHECKING, TextIO, cast

from findfmt.cli._pager_stream import _SafeSubprocessPager, _StreamingPagerStream
from findfmt.utils.strings import _ANSI_ESCAPE_RE

if TYPE_CHECKING:
    from collections.abc import Mapping

    from rich.console import Console
    from rich.pager import Pager

__all__ = [
    "PagerController",
    "get_console",
    "get_terminal_height",
    "is_color_enabled",
    "should_use_pager",
    "strip_ansi",
]
_ANSI_REGEX = _ANSI_ESCAPE_RE
_INTERNAL_REEXPORTS = (_StreamingPagerStream,)


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from text string.

    Args:
        text: Input string potentially containing ANSI escapes.

    Returns:
        Clean string free of ANSI escape sequences.
    """
    return _ANSI_REGEX.sub("", text)


def _resolve_env_color_override(active_env: Mapping[str, str]) -> bool | None:
    """Evaluate color environment variables before falling back to TTY detection."""
    if active_env.get("NO_COLOR", "") != "":
        return False

    force_color_env = active_env.get("FORCE_COLOR", "")
    if force_color_env != "":
        return force_color_env != "0"

    if active_env.get("CLICOLOR_FORCE", "") not in ("", "0"):
        return True

    if active_env.get("CLICOLOR") == "0" or active_env.get("TERM", "").strip().lower() == "dumb":
        return False

    return None


def is_color_enabled(
    stream: TextIO | None = None,
    *,
    env: Mapping[str, str] | None = None,
    force_color: bool | None = None,
) -> bool:
    """Evaluate whether ANSI color sequences should be emitted.

    Precedence order:
    1. If force_color is explicitly set, its boolean value is honored.
    2. If NO_COLOR is present and non-empty, color is disabled.
    3. If FORCE_COLOR is "0", color is disabled; if non-empty, color is forced.
    4. If CLICOLOR_FORCE is set and non-zero, color is forced.
    5. If CLICOLOR is "0" or TERM is "dumb", color is disabled.
    6. Otherwise, color is enabled only if stream is an interactive TTY.

    Args:
        stream: Target output text stream (defaults to sys.stdout).
        env: Environment variable mapping override.
        force_color: Explicit color enable override flag.

    Returns:
        True if colors should be emitted, False otherwise.
    """
    if force_color is not None:
        return force_color

    active_env = os.environ if env is None else env
    env_decision = _resolve_env_color_override(active_env)
    if env_decision is not None:
        return env_decision

    target = stream if stream is not None else sys.stdout
    return bool(getattr(target, "isatty", lambda: False)())


def _on_broken_pipe(self: Console) -> None:
    """Suppress further Console buffer writes and re-raise BrokenPipeError."""
    self.quiet = True
    raise BrokenPipeError


_PIPE_SAFE_CONSOLE_CACHE: list[type[Console]] = []


def _get_pipe_safe_console_cls() -> type[Console]:
    """Lazily construct and cache the broken-pipe-safe Rich Console subclass."""
    if not _PIPE_SAFE_CONSOLE_CACHE:
        console_cls = importlib.import_module("rich.console").Console
        sub = type(
            "_PipeSafeConsole",
            (console_cls,),
            {"on_broken_pipe": _on_broken_pipe},
        )
        _PIPE_SAFE_CONSOLE_CACHE.append(cast("type[Console]", sub))

    return _PIPE_SAFE_CONSOLE_CACHE[0]


def _reconfigure_cp437(stream: TextIO) -> None:
    """Reconfigure text stream to CP437 encoding with replacement error handling."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="cp437", errors="replace")


def _configure_surrogateescape(stream: TextIO) -> None:
    """Configure stream for surrogateescape error handling unless using CP437."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure) and getattr(stream, "encoding", None) != "cp437":
        reconfigure(errors="surrogateescape")


def get_console(
    stream: TextIO | None = None,
    *,
    env: Mapping[str, str] | None = None,
    width: int | None = None,
    force_color: bool | None = None,
) -> Console:
    """Construct a Rich Console honoring environment variables and TTY settings.

    Args:
        stream: Target output text stream (defaults to sys.stdout).
        env: Environment variable mapping override.
        width: Optional terminal output column width override.
        force_color: Explicit color enable override flag.

    Returns:
        Configured Rich Console instance.
    """
    target = stream if stream is not None else sys.stdout
    _configure_surrogateescape(target)
    active_env = os.environ if env is None else env
    color_on = force_color if force_color is not None else is_color_enabled(target, env=active_env)
    is_tty = getattr(target, "isatty", lambda: False)()
    pipe_safe_console = _get_pipe_safe_console_cls()
    if not color_on:
        return pipe_safe_console(
            file=target,
            no_color=True,
            force_terminal=False,
            width=width,
            highlight=False,
        )

    is_dumb_term = active_env.get("TERM", "").strip().lower() in ("dumb", "unknown")
    if is_tty and not is_dumb_term:
        return pipe_safe_console(
            file=target,
            no_color=False,
            width=width,
            highlight=False,
        )

    return pipe_safe_console(
        file=target,
        no_color=False,
        force_terminal=True,
        color_system="standard",
        width=width,
        highlight=False,
    )


def get_terminal_height(fallback: int = 24) -> int:
    """Return current terminal height in lines with fallback.

    Args:
        fallback: Fallback row count when terminal size query fails.

    Returns:
        Detected terminal height row count.
    """
    try:
        height = shutil.get_terminal_size(fallback=(80, fallback)).lines
    except (OSError, ValueError):
        return fallback
    else:
        return height if height > 0 else fallback


def should_use_pager(
    output_lines: int,
    *,
    pager: bool | None = None,
    stream: TextIO | None = None,
    term_height: int | None = None,
) -> bool:
    """Determine whether output should be routed through an interactive pager.

    Args:
        output_lines: Number of lines in the rendered output.
        pager: Explicit CLI override (True=force, False=disable, None=auto).
        stream: Target output stream (defaults to sys.stdout).
        term_height: Terminal height override (defaults to detected terminal height).

    Returns:
        True if interactive pager should be activated, False otherwise.
    """
    if pager is False:
        return False

    target = stream if stream is not None else sys.stdout
    if not bool(getattr(target, "isatty", lambda: False)()):
        return False

    if pager is True:
        return True

    height = term_height if term_height is not None else get_terminal_height()
    return output_lines > height


class PagerController:
    """Controller for interactive terminal paging and TTY/color handling."""

    def __init__(  # noqa: PLR0913 - wide CLI/config signature
        self,
        *,
        pager: bool | None = None,
        stream: TextIO | None = None,
        term_height: int | None = None,
        console: Console | None = None,
        pager_impl: Pager | None = None,
        env: Mapping[str, str] | None = None,
        force_color: bool | None = None,
    ) -> None:
        """Initialize PagerController.

        Args:
            pager: Pager override flag (True=force, False=disable, None=auto).
            stream: Target output text stream (defaults to sys.stdout).
            term_height: Terminal height override for testing.
            console: Optional pre-configured Rich Console.
            pager_impl: Optional custom Rich Pager instance.
            env: Optional environment mapping for color and pager command resolution.
            force_color: Explicit color enable override flag.
        """
        self.pager = pager
        self.stream = stream if stream is not None else sys.stdout
        self.term_height = term_height
        self.pager_impl = pager_impl
        self.env = env
        self.force_color = force_color
        if console is not None:
            self.console = console
        else:
            _configure_surrogateescape(self.stream)

    if TYPE_CHECKING:
        console: Console

    def should_page(self, line_count: int) -> bool:
        """Determine whether output with line_count should be routed through a pager.

        Args:
            line_count: Number of lines in output.

        Returns:
            True if pager should be invoked, False otherwise.
        """
        return should_use_pager(
            line_count,
            pager=self.pager,
            stream=self.stream,
            term_height=self.term_height,
        )

    def display(self, content: str) -> None:
        """Route formatted content to pager or write directly to target stream.

        Args:
            content: Formatted output string to display.
        """
        color_active = is_color_enabled(
            self.stream,
            env=self.env,
            force_color=self.force_color,
        )
        out = content if color_active else strip_ansi(content)
        lines = len(out.splitlines())
        if self.should_page(lines):
            pager_impl = (
                self.pager_impl
                if self.pager_impl is not None
                else cast("Pager", _SafeSubprocessPager(self.stream, self.env))
            )
            try:
                with self.console.pager(pager=pager_impl, styles=True):
                    self.console.print(
                        out,
                        end="",
                        markup=False,
                        highlight=False,
                        soft_wrap=True,
                    )
            except BrokenPipeError:
                return
        else:
            self.stream.write(out)
            self.stream.flush()

    def __getattr__(self, name: str) -> object:
        """Lazily construct and cache the Rich Console on first ``.console`` access."""
        if name == "console":
            console = get_console(
                self.stream,
                env=self.env,
                force_color=self.force_color,
            )
            self.console = console
            return console

        msg = f"{type(self).__name__!r} object has no attribute {name!r}"
        raise AttributeError(msg)
