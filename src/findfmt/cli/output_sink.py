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

from findfmt.i18n import _

if TYPE_CHECKING:
    from types import TracebackType

__all__ = ["OutputSink", "open_output_sink", "reconfigure_surrogateescape"]

_PROC_STATUS_PATH = Path("/proc/self/status")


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
            try:
                os.replace(self.temp_path, self.target_path)  # noqa: PTH105 - atomic file replace
            except OSError as e:
                self._cleanup_temp()
                typer.echo(
                    _("Error opening output file '{path}': {error}").format(
                        path=self.target_path,
                        error=e,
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


def _resolve_output_target(target_path: Path) -> tuple[Path, bool]:
    """Resolve symlinks and detect directories or non-regular special files."""
    resolved = target_path.resolve() if target_path.is_symlink() else target_path
    try:
        st = resolved.stat()
    except FileNotFoundError:
        return resolved, False

    if stat.S_ISDIR(st.st_mode):
        raise IsADirectoryError(
            errno.EISDIR,
            os.strerror(errno.EISDIR),
            str(target_path),
        )

    is_special = stat.S_ISCHR(st.st_mode) or stat.S_ISFIFO(st.st_mode) or stat.S_ISBLK(st.st_mode)
    return resolved, is_special


def _create_staging_file(target_path: Path) -> tuple[TextIO, Path]:
    """Create a temporary staging file in the target directory with matching permissions."""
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

    try:
        if target_path.exists():
            with contextlib.suppress(OSError):
                temp_path.chmod(target_path.stat().st_mode)
        else:
            umask = _read_process_umask()
            if umask is not None:
                with contextlib.suppress(OSError):
                    temp_path.chmod(0o666 & ~umask)
    except OSError:
        with contextlib.suppress(OSError):
            temp_file.close()

        with contextlib.suppress(OSError):
            temp_path.unlink(missing_ok=True)

        raise

    return temp_file, temp_path


def open_output_sink(
    output: Path | str | None,
    fallback: TextIO | None = None,
) -> OutputSink:
    """Open destination output file atomically or return fallback text stream.

    Existing character devices (such as ``/dev/null``), FIFOs, and block devices
    are opened directly without staging or rename. Existing symlinks are resolved
    to their target path before staging so atomic replacement preserves the link.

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
        resolved_target, is_special = _resolve_output_target(target_path)
        if is_special:
            direct_stream = resolved_target.open(
                "w",
                encoding="utf-8",
                errors="surrogateescape",
            )
            return OutputSink(stream=direct_stream, target_path=resolved_target)

        temp_file, temp_path = _create_staging_file(resolved_target)
    except (OSError, RuntimeError) as e:
        typer.echo(
            _("Error opening output file '{path}': {error}").format(
                path=target_path,
                error=e,
            ),
            err=True,
        )
        raise typer.Exit(code=2) from e

    return OutputSink(
        stream=temp_file,
        temp_path=temp_path,
        target_path=resolved_target,
    )
