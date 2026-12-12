"""POSIX filesystem metadata extraction and caching utilities."""

from __future__ import annotations

import functools
import stat
from typing import TYPE_CHECKING

from findfmt.sizes import format_size_binary, format_size_bytes, format_size_si
from findfmt.utils.strings import format_timestamp

if TYPE_CHECKING:
    import os
    from typing import Protocol

    from findfmt.models import FileInfo

    class _PwdEntry(Protocol):
        """Minimal structural protocol for `pwd.struct_passwd`."""

        @property
        def pw_name(self) -> str:
            """Return the user's login name."""
            ...

    class _GrpEntry(Protocol):
        """Minimal structural protocol for `grp.struct_group`."""

        @property
        def gr_name(self) -> str:
            """Return the group name."""
            ...

    class _PwdModule(Protocol):
        """Minimal structural protocol for the stdlib `pwd` module."""

        def getpwuid(self, uid: int, /) -> _PwdEntry:
            """Return password database entry for the given numeric UID."""
            ...

    class _GrpModule(Protocol):
        """Minimal structural protocol for the stdlib `grp` module."""

        def getgrgid(self, gid: int, /) -> _GrpEntry:
            """Return group database entry for the given numeric GID."""
            ...


pwd: _PwdModule | None
try:
    import pwd as _pwd_mod

    pwd = _pwd_mod
except ImportError:
    pwd = None

grp: _GrpModule | None
try:
    import grp as _grp_mod

    grp = _grp_mod
except ImportError:
    grp = None

__all__ = [
    "clear_metadata_cache",
    "extract_metadata",
    "format_metadata_parts",
    "format_permissions",
    "resolve_group_name",
    "resolve_user_name",
]


def format_metadata_parts(  # noqa: PLR0913 - wide CLI/config signature
    file_info: FileInfo,
    *,
    show_inodes: bool = False,
    show_device: bool = False,
    show_permissions: bool = False,
    show_user: bool = False,
    show_group: bool = False,
    show_size: bool = False,
    human_readable: bool = False,
    show_si: bool = False,
    show_mtime: bool = False,
    show_ctime: bool = False,
    time_format: str | None = None,
) -> list[str]:
    """Format active POSIX metadata fields into string representations.

    Args:
        file_info: FileInfo instance containing metadata.
        show_inodes: Whether to include inode number.
        show_device: Whether to include device number.
        show_permissions: Whether to include permissions string.
        show_user: Whether to include owner username.
        show_group: Whether to include owner group name.
        show_size: Whether to include exact byte size.
        human_readable: Whether to include binary human-readable size.
        show_si: Whether to include SI metric human-readable size.
        show_mtime: Whether to include file modification date/time.
        show_ctime: Whether to include inode status change date/time.
        time_format: Optional strftime format string for timestamps.

    Returns:
        List of formatted string metadata fields.
    """
    size_str: str | None = None
    if show_si:
        size_str = format_size_si(file_info.size_bytes)
    elif human_readable:
        size_str = format_size_binary(file_info.size_bytes)
    elif show_size:
        size_str = format_size_bytes(file_info.size_bytes)

    time_str: str | None = None
    if show_ctime:
        time_str = format_timestamp(file_info.ctime, time_format)
    elif show_mtime:
        time_str = format_timestamp(file_info.mtime, time_format)

    specs: tuple[tuple[bool, object], ...] = (
        (show_inodes, file_info.inode),
        (show_device, file_info.device),
        (show_permissions, file_info.permissions_str),
        (show_user, file_info.owner_user),
        (show_group, file_info.owner_group),
        (size_str is not None, size_str),
        (time_str is not None, time_str),
    )
    return [str(val) if val is not None else "-" for enabled, val in specs if enabled]


@functools.lru_cache(maxsize=1024)
def resolve_user_name(uid: int) -> str:
    """Resolve file owner username from numeric UID with caching.

    Args:
        uid: Numeric user identifier.

    Returns:
        Resolved username if available; otherwise string representation of UID.
    """
    if pwd is not None:
        try:
            return pwd.getpwuid(uid).pw_name
        except (KeyError, OSError, OverflowError):
            pass

    return str(uid)


@functools.lru_cache(maxsize=1024)
def resolve_group_name(gid: int) -> str:
    """Resolve file owner group name from numeric GID with caching.

    Args:
        gid: Numeric group identifier.

    Returns:
        Resolved group name if available; otherwise string representation of GID.
    """
    if grp is not None:
        try:
            return grp.getgrgid(gid).gr_name
        except (KeyError, OSError, OverflowError):
            pass

    return str(gid)


@functools.lru_cache(maxsize=256)
def format_permissions(mode: int) -> str:
    """Format file mode bits into standard ls -l permissions string.

    Args:
        mode: Integer mode bitmask (e.g., from stat_result.st_mode).

    Returns:
        Standard 10-character permissions string (e.g., '-rw-r--r--').
    """
    return stat.filemode(mode)


def extract_metadata(
    stat_result: os.stat_result | None,
) -> tuple[str | None, str | None, str | None, int | None, int | None]:
    """Extract POSIX permissions, ownership, and filesystem identifiers safely.

    Args:
        stat_result: Standard library stat_result or None if stat failed.

    Returns:
        Tuple of (permissions_str, owner_user, owner_group, inode, device).
    """
    if stat_result is None:
        return None, None, None, None, None

    permissions_str = format_permissions(stat_result.st_mode)
    owner_user = resolve_user_name(stat_result.st_uid) if hasattr(stat_result, "st_uid") else None
    owner_group = resolve_group_name(stat_result.st_gid) if hasattr(stat_result, "st_gid") else None
    inode = stat_result.st_ino if hasattr(stat_result, "st_ino") else None
    device = stat_result.st_dev if hasattr(stat_result, "st_dev") else None

    return permissions_str, owner_user, owner_group, inode, device


def clear_metadata_cache() -> None:
    """Clear in-memory caches for user and group name lookups."""
    resolve_user_name.cache_clear()
    resolve_group_name.cache_clear()
