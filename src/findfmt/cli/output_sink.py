"""Output sink management and atomic file delivery for findfmt."""

from __future__ import annotations

import atexit
import contextlib
import errno
import os
import stat
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Self, TextIO, cast

import typer

from findfmt.exceptions import _sanitize_diagnostic_text
from findfmt.i18n import _

if TYPE_CHECKING:
    from types import TracebackType

__all__ = ["OutputSink", "open_output_sink", "reconfigure_surrogateescape"]
_PROC_STATUS_PATH = Path("/proc/self/status")
_PENDING_COMMIT_MODES: dict[Path, int] = {}


def reconfigure_surrogateescape(stream: TextIO) -> None:
    """Ensure text stream uses surrogateescape to avoid UnicodeEncodeError on raw POSIX paths."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(errors="surrogateescape")


class OutputSink:
    """Manages target output stream and provides atomic file commit upon clean completion."""

    def __init__(
        self,
        stream: TextIO,
        *,
        temp_path: Path | None = None,
        target_path: Path | None = None,
    ) -> None:
        """Initialize OutputSink with stream, optional temp staging path and target path."""
        self.stream = stream
        self.temp_path = temp_path
        self.target_path = target_path
        self._committed = False
        self._closed = False
        if self.temp_path is not None:
            atexit.register(self.cleanup_uncommitted)

    @property
    def is_committed(self) -> bool:
        """Return whether output was cleanly committed."""
        return self._committed

    @property
    def is_closed(self) -> bool:
        """Return whether sink stream and files have been closed."""
        return self._closed

    def _close_stream(self) -> None:
        """Flush and close active delivery stream if owned by this sink."""
        if not self.stream.closed:
            with contextlib.suppress(OSError):
                self.stream.flush()

            if self.temp_path is not None or self.target_path is not None:
                self.stream.close()

    def _cleanup_temp(self) -> None:
        """Unlink staging temporary file from destination directory."""
        if self.temp_path is not None:
            _PENDING_COMMIT_MODES.pop(self.temp_path, None)
            with contextlib.suppress(OSError):
                self.temp_path.unlink(missing_ok=True)

    def cleanup_uncommitted(self) -> None:
        """Clean up uncommitted temporary staging file on premature termination."""
        self._close_stream()
        if not self._committed:
            self._cleanup_temp()

    def _unregister_atexit(self) -> None:
        """Unregister atexit cleanup hook if temp file was registered."""
        if self.temp_path is not None:
            atexit.unregister(self.cleanup_uncommitted)

    def commit(self) -> None:
        """Atomically commit temporary output file to the final destination path."""
        if self._committed:
            return

        self._committed = True
        if self.temp_path is not None and self.target_path is not None:
            self._unregister_atexit()
            self._close_stream()
            commit_mode = _PENDING_COMMIT_MODES.pop(self.temp_path, None)
            if commit_mode is not None:
                with contextlib.suppress(OSError):
                    self.temp_path.chmod(commit_mode)

            try:
                os.replace(  # noqa: PTH105 - atomic file replace
                    self.temp_path,
                    self.target_path,
                )
            except OSError as e:
                self._cleanup_temp()
                typer.echo(
                    _("Error: Opening output file '{path}': {error}").format(
                        path=_sanitize_diagnostic_text(str(self.target_path)),
                        error=_sanitize_diagnostic_text(str(e)),
                    ),
                    err=True,
                )
                raise typer.Exit(code=2) from e
        elif self.target_path is not None:
            self._close_stream()

    def close(self) -> None:
        """Close sink and remove uncommitted temporary staging file if needed."""
        if self._closed:
            return

        self._closed = True
        self._unregister_atexit()
        self._close_stream()
        if not self._committed:
            self._cleanup_temp()

    def __enter__(self) -> Self:
        """Enter context manager context."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: TracebackType | None,
    ) -> None:
        """Exit context manager, committing on clean completion and closing."""
        if exc_type is None:
            self.commit()

        self.close()


def _read_process_umask(status_path: Path = _PROC_STATUS_PATH) -> int | None:
    """Read the process umask without mutating global umask state, or None if unavailable."""
    try:
        text = status_path.read_text(encoding="utf-8")
    except OSError:
        return None

    for line in text.splitlines():
        if line.startswith("Umask:"):
            try:
                return int(line.split(":", 1)[1].strip(), 8)
            except ValueError:
                return None

    return None


def _get_effective_uid() -> int | None:
    """Return effective POSIX UID when available, or None on platforms without geteuid."""
    geteuid = getattr(os, "geteuid", None)
    return int(geteuid()) if callable(geteuid) else None


def _validate_symlink_target(
    target_path: Path,
    link_stat: os.stat_result,
) -> tuple[Path, os.stat_result]:
    """Resolve an output symlink, rejecting dangling, cross-directory, or foreign-owned links."""
    try:
        resolved = target_path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise PermissionError(
            errno.EACCES,
            _("Refusing to follow dangling symlink output target"),
            str(target_path),
        ) from exc

    if resolved.parent != target_path.parent.resolve():
        raise PermissionError(
            errno.EACCES,
            _("Refusing to follow symlink output target outside destination directory"),
            str(target_path),
        )

    target_stat = resolved.stat()
    euid = _get_effective_uid()
    if euid is not None and (link_stat.st_uid != euid or target_stat.st_uid != euid):
        raise PermissionError(
            errno.EACCES,
            _("Refusing to follow symlink output target owned by another user"),
            str(target_path),
        )

    return resolved, target_stat


def _resolve_output_target(target_path: Path) -> tuple[Path, bool, int | None]:
    """Validate symlinks and detect directories, special files, and masked permission bits."""
    try:
        lstat_res = target_path.lstat()
    except FileNotFoundError:
        return target_path, False, None

    if stat.S_ISLNK(lstat_res.st_mode):
        resolved, st = _validate_symlink_target(target_path, lstat_res)
    else:
        resolved, st = target_path, lstat_res

    if stat.S_ISDIR(st.st_mode):
        raise IsADirectoryError(
            errno.EISDIR,
            os.strerror(errno.EISDIR),
            str(target_path),
        )

    is_special = stat.S_ISCHR(st.st_mode) or stat.S_ISFIFO(st.st_mode) or stat.S_ISBLK(st.st_mode)
    existing_mode = stat.S_IMODE(st.st_mode) & 0o777
    return resolved, is_special, existing_mode


def _open_special_target(target_path: Path) -> TextIO:
    """Open an existing character/FIFO/block special file without following a swapped symlink."""
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target_path, flags)
    try:
        return os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape")
    except Exception:
        os.close(fd)
        raise


def _create_staging_file(
    target_path: Path,
    existing_mode: int | None,
) -> tuple[TextIO, Path, int | None]:
    """Create a private (0600) staging file and compute final commit permission bits."""
    target_dir = target_path.parent
    # Temporary staging file in the destination directory guarantees atomic replace
    raw_temp = tempfile.NamedTemporaryFile(  # noqa: SIM115 - staging file closed on commit
        mode="w",
        encoding="utf-8",
        errors="surrogateescape",
        dir=target_dir,
        prefix=f".{target_path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp_file = cast("TextIO", raw_temp)
    temp_path = Path(temp_file.name)
    if existing_mode is not None:
        commit_mode: int | None = existing_mode
    else:
        umask = _read_process_umask()
        commit_mode = (0o666 & ~umask) if umask is not None else None

    return temp_file, temp_path, commit_mode


def open_output_sink(
    output: Path | str | None,
    fallback: TextIO | None = None,
) -> OutputSink:
    """Open destination output file atomically or return fallback text stream.

    Existing character devices (such as ``/dev/null``), FIFOs, and block devices
    are opened directly without staging or rename. Existing same-directory,
    same-owner symlinks to regular files are resolved to preserve the link while
    dangling, cross-directory, and foreign-owned symlinks are rejected.

    Args:
        output: Target destination file path, or None for standard output.
        fallback: Optional fallback stream when output is None.

    Returns:
        Configured OutputSink instance managing delivery stream.

    Raises:
        typer.Exit: With exit code 2 if the output file or directory cannot be opened.
    """
    if output is None:
        target = fallback if fallback is not None else cast("TextIO", sys.stdout)
        reconfigure_surrogateescape(target)
        return OutputSink(stream=target)

    target_path = Path(output) if isinstance(output, str) else output
    try:
        resolved_target, is_special, existing_mode = _resolve_output_target(target_path)
        if is_special:
            direct_stream = _open_special_target(resolved_target)
            return OutputSink(stream=direct_stream, target_path=resolved_target)

        temp_file, temp_path, commit_mode = _create_staging_file(
            resolved_target,
            existing_mode,
        )
    except (OSError, RuntimeError) as e:
        typer.echo(
            _("Error: Opening output file '{path}': {error}").format(
                path=_sanitize_diagnostic_text(str(target_path)),
                error=_sanitize_diagnostic_text(str(e)),
            ),
            err=True,
        )
        raise typer.Exit(code=2) from e

    if commit_mode is not None:
        _PENDING_COMMIT_MODES[temp_path] = commit_mode

    return OutputSink(
        stream=temp_file,
        temp_path=temp_path,
        target_path=resolved_target,
    )
