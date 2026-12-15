"""FileInfo sorting helpers for external listing ingestion."""

from __future__ import annotations

from typing import TYPE_CHECKING

from findfmt.models import SortKey
from findfmt.traversal.sorting import is_reverse_sort, natural_sort_key

if TYPE_CHECKING:
    from findfmt.models import FileInfo, TraversalConfig

__all__: list[str] = []


def _file_timestamp(f: FileInfo, sort_by: SortKey | str, *, offline: bool = False) -> float:
    """Return cached or freshly stat'd modification/status-change timestamp for sorting."""
    cached_ts = f.ctime if sort_by == SortKey.CTIME else f.mtime
    if cached_ts is not None:
        return cached_ts

    if offline:
        return 0.0

    try:
        stat_result = f.path.stat()
    except OSError:
        return 0.0
    # CTIME sorts on status-change time; TIME/MTIME sort on modification time.
    # Note: on Windows st_ctime is the creation time, not the status-change time.
    return stat_result.st_ctime if sort_by == SortKey.CTIME else stat_result.st_mtime


def _partition_dirs_and_regular(
    files: list[FileInfo],
    *,
    offline: bool = False,
) -> tuple[list[FileInfo], list[FileInfo]]:
    """Partition FileInfo records into `(directories, regular_files)` in a single O(N) pass."""
    dirs: list[FileInfo] = []
    regular: list[FileInfo] = []
    for f in files:
        if "directory" in f.tags or (not offline and f.path.is_dir()):
            dirs.append(f)
        else:
            regular.append(f)

    return dirs, regular


def _sort_file_infos(files: list[FileInfo], config: TraversalConfig) -> list[FileInfo]:
    """Sort FileInfo objects according to TraversalConfig criteria and grouping."""
    if config.sort_by == SortKey.NONE:
        return files

    sort_reverse = is_reverse_sort(config)

    def _key_fn(f: FileInfo) -> tuple[object, ...]:
        """Compute comparison key for FileInfo instance."""
        name = f.relative_path.name
        if config.sort_by == SortKey.VERSION:
            return (natural_sort_key(name, ignore_case=config.ignore_case),)

        if config.sort_by in (SortKey.TIME, SortKey.MTIME, SortKey.CTIME):
            return (_file_timestamp(f, config.sort_by, offline=config.offline), name)

        if config.sort_by == SortKey.SIZE:
            return (f.size_bytes, name)

        return (name.lower() if config.ignore_case else name,)

    if config.dirs_first or config.files_first:
        dirs, regular = _partition_dirs_and_regular(files, offline=config.offline)
        dirs.sort(key=_key_fn, reverse=sort_reverse)
        regular.sort(key=_key_fn, reverse=sort_reverse)
        return dirs + regular if config.dirs_first else regular + dirs

    sorted_files = list(files)
    sorted_files.sort(key=_key_fn, reverse=sort_reverse)
    return sorted_files
