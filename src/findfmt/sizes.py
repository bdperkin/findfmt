"""File size calculation, formatting, and disk usage accumulation utilities."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from findfmt.i18n import _, format_number, get_locale_generation
from findfmt.traversal.devices import check_device_boundary

__all__ = [
    "BINARY_UNITS",
    "SI_UNITS",
    "calculate_accumulated_sizes",
    "format_size",
    "format_size_binary",
    "format_size_bytes",
    "format_size_si",
]

BINARY_UNITS: tuple[str, ...] = ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB")
SI_UNITS: tuple[str, ...] = ("B", "kB", "MB", "GB", "TB", "PB", "EB")

_IEC_BASE = 1024
_SI_BASE = 1000

_KIB, _MIB, _GIB = 1024, 1024 * 1024, 1024 * 1024 * 1024


_TRANSLATABLE_UNITS: tuple[str, ...] = (
    _("B"),
    _("KiB"),
    _("MiB"),
    _("GiB"),
    _("TiB"),
    _("PiB"),
    _("EiB"),
    _("kB"),
    _("MB"),
    _("GB"),
    _("TB"),
    _("PB"),
    _("EB"),
)


_UNIT_CACHE: list[tuple[tuple[int, object], tuple[tuple[str, ...], tuple[str, ...]]]] = []


def _get_localized_units() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return cached translated `(BINARY_UNITS, SI_UNITS)` for the active locale."""
    cache_key = (get_locale_generation(), _)
    cached = _UNIT_CACHE[0] if _UNIT_CACHE else None
    if cached is not None and cached[0] == cache_key:
        return cached[1]

    binary_localized = tuple(_(u) for u in BINARY_UNITS)
    si_localized = tuple(_(u) for u in SI_UNITS)
    pair = (binary_localized, si_localized)
    _UNIT_CACHE[:] = [(cache_key, pair)]
    return pair


def format_size_bytes(size_bytes: int) -> str:
    """Format byte count into exact byte representation with unit suffix.

    Args:
        size_bytes: Size in integer bytes.

    Returns:
        Exact byte count string (e.g., '1024 B').
    """
    binary_units, _si_units = _get_localized_units()
    return f"{size_bytes} {binary_units[0]}"


def format_size_binary(size_bytes: int) -> str:
    """Format byte count using IEC binary units (powers of 1024: KiB, MiB, GiB, TiB, PiB, EiB).

    Args:
        size_bytes: Size in integer bytes.

    Returns:
        Formatted binary size string (e.g., '1.0 KiB', '2.5 MiB').
    """
    binary_units, _si_units = _get_localized_units()
    if size_bytes < _IEC_BASE:
        return f"{size_bytes} {binary_units[0]}"

    value = float(size_bytes)
    for unit in binary_units[1:-1]:
        value /= _IEC_BASE
        if value < _IEC_BASE:
            return f"{format_number(value, 1)} {unit}"

    return f"{format_number(value / _IEC_BASE, 1)} {binary_units[-1]}"


def format_size_si(size_bytes: int) -> str:
    """Format byte count using SI decimal metric units (powers of 1000: kB, MB, GB, TB, PB, EB).

    Args:
        size_bytes: Size in integer bytes.

    Returns:
        Formatted SI decimal size string (e.g., '1.0 kB', '2.5 MB').
    """
    _binary_units, si_units = _get_localized_units()
    if size_bytes < _SI_BASE:
        return f"{size_bytes} {si_units[0]}"

    value = float(size_bytes)
    for unit in si_units[1:-1]:
        value /= _SI_BASE
        if value < _SI_BASE:
            return f"{format_number(value, 1)} {unit}"

    return f"{format_number(value / _SI_BASE, 1)} {si_units[-1]}"


def format_size(
    size_bytes: int,
    *,
    human_readable: bool = False,
    si: bool = False,
    exact: bool = False,
) -> str:
    """Format byte count into human-readable representation according to active flags.

    Args:
        size_bytes: File size in integer bytes.
        human_readable: Whether to format using binary units (powers of 1024: KiB, MiB, GiB).
        si: Whether to format using SI decimal units (powers of 1000: kB, MB, GB).
        exact: Whether to format using exact bytes.

    Returns:
        Formatted size representation string.
    """
    if si:
        return format_size_si(size_bytes)

    if human_readable:
        return format_size_binary(size_bytes)

    if exact or size_bytes < _KIB:
        return format_size_bytes(size_bytes)

    return format_size_binary(size_bytes)


def _get_root_file_size(root: Path, *, follow_symlinks: bool) -> int:
    """Return size of non-directory root path, or 0 on error."""
    try:
        st = root.stat(follow_symlinks=follow_symlinks)
    except OSError:
        return 0
    else:
        return st.st_size


def _classify_size_entry(
    entry: os.DirEntry[str],
    *,
    follow_symlinks: bool,
    include_hidden: bool,
    root_dev: int | None,
) -> tuple[int, Path | None]:
    """Return ``(file_bytes, subdir_or_none)`` for one directory entry."""
    if not include_hidden and entry.name.startswith("."):
        return 0, None

    entry_path = Path(entry.path)
    if root_dev is not None and not check_device_boundary(
        entry_path,
        root_dev,
        entry=entry,
        follow_symlinks=follow_symlinks,
    ):
        return 0, None

    if entry.is_dir(follow_symlinks=follow_symlinks):
        return 0, entry_path

    if entry.is_file(follow_symlinks=follow_symlinks):
        return entry.stat(follow_symlinks=follow_symlinks).st_size, None

    return 0, None


def _scan_dir_entries(
    root: Path,
    *,
    follow_symlinks: bool,
    include_hidden: bool,
    root_dev: int | None = None,
    file_limit: int | None = None,
) -> tuple[int, list[Path]]:
    """Scan immediate child entries, returning total file size and subdirectory paths."""
    files_size = 0
    subdirs: list[Path] = []
    entry_count = 0
    try:
        with os.scandir(root) as it:
            for entry in it:
                entry_count += 1
                if file_limit is not None and entry_count > file_limit:
                    return 0, []

                try:
                    added_size, subdir = _classify_size_entry(
                        entry,
                        follow_symlinks=follow_symlinks,
                        include_hidden=include_hidden,
                        root_dev=root_dev,
                    )
                except OSError:
                    continue

                files_size += added_size
                if subdir is not None:
                    subdirs.append(subdir)
    except OSError:
        pass

    subdirs.sort(key=lambda p: p.name)
    return files_size, subdirs


def _resolve_size_node(
    curr_path: Path,
    pre_resolved: Path | None,
    *,
    follow_symlinks: bool,
) -> tuple[Path, bool]:
    """Resolve node path and determine whether it is a directory."""
    if pre_resolved is not None:
        if not follow_symlinks:
            st = curr_path.stat(follow_symlinks=False)
            is_real_dir = not stat.S_ISLNK(st.st_mode) and stat.S_ISDIR(st.st_mode)
            return pre_resolved, is_real_dir

        resolved = curr_path.resolve() if curr_path.is_symlink() else pre_resolved
        return resolved, True

    return curr_path.resolve(), curr_path.is_dir()


def _calculate_accumulated_sizes(  # noqa: PLR0913 - internal bounded accumulation helper
    root: Path,
    *,
    follow_symlinks: bool = False,
    include_hidden: bool = True,
    visited: set[Path] | None = None,
    root_dev: int | None = None,
    file_limit: int | None = None,
) -> dict[Path, int]:
    """Calculate accumulated directory sizes honoring ``-x`` and ``--filelimit``."""
    active_visited = visited if visited is not None else set()
    sizes: dict[Path, int] = {}
    work_stack: list[tuple[Path, Path | None, bool, int, list[Path]]] = [
        (root, None, False, 0, []),
    ]

    while work_stack:
        curr_path, pre_resolved, expanded, files_size, subdirs = work_stack.pop()
        if expanded:
            sizes[curr_path] = files_size + sum(sizes.get(s, 0) for s in subdirs)
            continue

        try:
            resolved, is_directory = _resolve_size_node(
                curr_path,
                pre_resolved,
                follow_symlinks=follow_symlinks,
            )
        except OSError:
            sizes[curr_path] = 0
            continue

        if resolved in active_visited:
            continue

        active_visited.add(resolved)
        if not is_directory:
            sizes[curr_path] = (
                0
                if pre_resolved is not None
                else _get_root_file_size(curr_path, follow_symlinks=follow_symlinks)
            )
            continue

        curr_files_size, curr_subdirs = _scan_dir_entries(
            curr_path,
            follow_symlinks=follow_symlinks,
            include_hidden=include_hidden,
            root_dev=root_dev,
            file_limit=file_limit,
        )
        work_stack.append((curr_path, None, True, curr_files_size, curr_subdirs))
        work_stack.extend((subdir, resolved / subdir.name, False, 0, []) for subdir in reversed(curr_subdirs))

    return sizes


def calculate_accumulated_sizes(
    root: Path,
    *,
    follow_symlinks: bool = False,
    include_hidden: bool = True,
    visited: set[Path] | None = None,
) -> dict[Path, int]:
    """Calculate accumulated directory sizes iteratively using post-order traversal.

    Args:
        root: Target directory path to accumulate.
        follow_symlinks: Whether to traverse directory symlinks.
        include_hidden: Whether to include hidden files and directories.
        visited: Set of visited resolved paths to detect and break symlink cycles.

    Returns:
        Dictionary mapping each directory path to its accumulated size in bytes.
    """
    return _calculate_accumulated_sizes(
        root,
        follow_symlinks=follow_symlinks,
        include_hidden=include_hidden,
        visited=visited,
    )
