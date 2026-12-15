"""Non-blocking header reading, filesystem stat inspection, and path resolution helpers."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from findfmt.utils.strings import get_classification_indicator

__all__ = [
    "compute_relative_prefix",
    "extract_shebang",
    "extract_shebang_from_buffer",
]


def extract_shebang_from_buffer(buffer: bytes) -> str | None:
    """Extract shebang interpreter line from a pre-read file buffer.

    Args:
        buffer: Initial bytes read from the file.

    Returns:
        The raw shebang line string if present and valid, or None.
    """
    if buffer.startswith(b"#!"):
        return buffer.split(b"\n", 1)[0].decode("utf-8", errors="replace").strip()

    return None


def _read_initial_buffer(
    path: Path,
    max_bytes: int = 2048,
    *,
    follow_symlinks: bool = False,
) -> tuple[bytes, os.stat_result | None]:
    """Read initial bytes once for shebang, encoding, and content checks.

    Opens target file non-blocking and verifies regular file status via fstat
    to prevent hanging on unwritten FIFOs or swapped named pipes. Adds
    ``O_NOFOLLOW`` when ``follow_symlinks`` is False to prevent symlink swaps.
    """
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    if not follow_symlinks:
        flags |= getattr(os, "O_NOFOLLOW", 0)

    try:
        fd = os.open(path, flags)
    except OSError:
        return b"", None

    try:
        st = os.fstat(fd)
        return (os.read(fd, max_bytes), st) if stat.S_ISREG(st.st_mode) else (b"", st)
    except OSError:
        return b"", None
    finally:
        os.close(fd)


def extract_shebang(path: Path) -> str | None:
    """Extract the shebang interpreter from the top of an executable file.

    Opens the target path using non-blocking I/O (``O_NONBLOCK``) and verifies
    regular-file status via ``fstat`` so named pipes (FIFOs) never block.

    Args:
        path: Path to the target file.

    Returns:
        The raw shebang line string if present and readable, or None.
    """
    buffer, _ = _read_initial_buffer(path, max_bytes=512, follow_symlinks=True)
    return extract_shebang_from_buffer(buffer)


def compute_relative_prefix(root: Path) -> Path | None:
    """Compute relative prefix from an input root path.

    Args:
        root: Target search root path.

    Returns:
        Relative Path prefix to prepend, or None if no prefix is needed.
    """
    if root.is_absolute():
        try:
            rel = root.resolve().relative_to(Path.cwd().resolve())
            return rel if rel != Path() else None
        except ValueError:
            return root

    return root if root != Path() else None


def _resolve_relative(
    path: Path,
    root_path: Path | None,
    prefix: Path | None = None,
) -> Path:
    """Compute relative path from root_path if provided."""
    if root_path is None:
        return path

    try:
        rel = path.relative_to(root_path)
    except ValueError:
        try:
            rel_str = os.path.relpath(path, root_path)
            if rel_str.startswith(".."):
                return path

            rel = Path(rel_str)
        except (ValueError, OSError):
            return path

    return prefix / rel if prefix is not None and prefix != Path() else rel


def _check_executable(
    path: Path,
    *,
    exists: bool,
    shebang: str | None = None,
    stat_result: os.stat_result | None = None,
) -> bool:
    """Determine whether a file is executable across POSIX and Windows platforms."""
    if not exists:
        return False

    if os.name == "nt":
        pathext = os.environ.get(
            "PATHEXT",
            ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC",
        ).split(";")
        exts = tuple(
            e.strip().upper() if e.strip().startswith(".") else f".{e.strip().upper()}"
            for e in pathext
            if e.strip()
        )
        return path.name.upper().endswith(exts) or bool(shebang)

    return stat_result is not None and bool(stat_result.st_mode & 0o111)


def _read_symlink_target(path: Path, *, is_symlink: bool) -> str | None:
    """Read symlink destination via Path.readlink if path is a symbolic link."""
    if not is_symlink:
        return None

    try:
        return str(path.readlink()).removeprefix("\\\\?\\")
    except OSError:
        return None


def _inspect_entry_metadata(
    entry: os.DirEntry[str],
    *,
    follow_symlinks: bool = False,
) -> tuple[bool, bool, bool, int, os.stat_result | None]:
    """Inspect metadata from an os.DirEntry object."""
    try:
        is_symlink = entry.is_symlink() is True
    except OSError:
        is_symlink = False

    try:
        stat_result = entry.stat(follow_symlinks=follow_symlinks)
        size_bytes = stat_result.st_size
        exists = True
        is_file = stat.S_ISREG(stat_result.st_mode)
    except OSError:
        stat_result, size_bytes, exists, is_file = None, 0, False, False

    return is_symlink, exists, is_file, size_bytes, stat_result


def _inspect_path_metadata(
    path: Path,
    *,
    follow_symlinks: bool = False,
) -> tuple[bool, bool, bool, int, os.stat_result | None]:
    """Inspect filesystem metadata directly from a Path object."""
    is_symlink = False
    try:
        st = path.stat(follow_symlinks=False)
        is_symlink = stat.S_ISLNK(st.st_mode)
        if is_symlink and follow_symlinks:
            st = path.stat()
    except OSError:
        return is_symlink, False, False, 0, None

    return is_symlink, True, stat.S_ISREG(st.st_mode), st.st_size, st


def _inspect_metadata(
    path: Path,
    entry: os.DirEntry[str] | None = None,
    *,
    follow_symlinks: bool = False,
) -> tuple[bool, bool, bool, int, os.stat_result | None]:
    """Inspect filesystem metadata safely, reusing DirEntry when available."""
    if entry is not None:
        return _inspect_entry_metadata(entry, follow_symlinks=follow_symlinks)

    return _inspect_path_metadata(path, follow_symlinks=follow_symlinks)


def _extract_timestamps_and_indicator(
    stat_result: os.stat_result | None,
    *,
    is_symlink: bool,
    is_executable: bool,
) -> tuple[float | None, float | None, str | None]:
    """Extract mtime, ctime, and classification indicator safely."""
    mtime = stat_result.st_mtime if stat_result is not None else None
    ctime = stat_result.st_ctime if stat_result is not None else None
    is_dir = stat.S_ISDIR(stat_result.st_mode) if stat_result is not None else False
    indicator = get_classification_indicator(
        is_dir=is_dir,
        is_symlink=is_symlink,
        is_executable=is_executable and not is_dir,
        stat_result=stat_result,
    )
    return mtime, ctime, indicator


def _resolve_file_location(
    path: Path,
    *,
    entry: os.DirEntry[str] | None,
    is_symlink: bool,
    exists: bool,
) -> Path:
    """Return resolved path for standalone regular files, keeping link and entry locations."""
    return path.resolve() if entry is None and not is_symlink and exists and not path.is_absolute() else path
