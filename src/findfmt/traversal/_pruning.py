"""Internal helpers and state frames for iterative directory pruning and boundary checks."""

from __future__ import annotations

import contextlib
import os
import stat
from typing import TYPE_CHECKING, Any, TypedDict

from findfmt._native_hooks import ACTIVE_RUST_BATCH_HOOKS
from findfmt.classifier import _resolve_relative
from findfmt.exceptions import make_negative_bound_error
from findfmt.traversal.tags import can_skip_file_by_tags

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, MutableMapping, Sequence
    from pathlib import Path

    from findfmt.classifiers.protocol import CustomClassifier
    from findfmt.ignore_sources import IgnoreSpecType
    from findfmt.models import FileInfo, TraversalConfig
    from findfmt.traversal.patterns import PatternMatcher

    class ClassifyKwargs(TypedDict, total=False):
        """Keyword arguments accepted by classify_file hooks."""

        entry: os.DirEntry[str] | None
        follow_symlinks: bool
        classifiers: Sequence[str] | str | None
        custom_classifier: CustomClassifier | None
else:
    IgnoreSpecType = Any

_REEXPORTED_BATCH_HOOKS = ACTIVE_RUST_BATCH_HOOKS

__all__ = [
    "check_depth_limit",
    "check_file_limit",
    "is_candidate_file_entry",
    "should_skip_dir",
]


class _TraversalFrame:
    """Active directory frame for iterative depth-first traversal."""

    __slots__ = (
        "deferred_items",
        "depth",
        "idx",
        "inherited_match",
        "specs",
        "subdirs",
    )

    def __init__(
        self,
        *,
        subdirs: list[Path],
        specs: tuple[tuple[Path, IgnoreSpecType], ...],
        depth: int,
        inherited_match: bool,
        deferred_items: Iterator[FileInfo] | None = None,
    ) -> None:
        self.subdirs = subdirs
        self.idx = 0
        self.specs = specs
        self.depth = depth
        self.inherited_match = inherited_match
        self.deferred_items = deferred_items


class _PruneFrame:
    """Active directory frame for iterative descendant pruning search."""

    __slots__ = (
        "depth",
        "dir_key",
        "effective_root",
        "had_incomplete_child",
        "idx",
        "inherited_match",
        "memo_key",
        "specs",
        "subdirs",
    )

    def __init__(  # noqa: PLR0913 - internal frame container
        self,
        *,
        dir_key: tuple[int, int],
        memo_key: tuple[int, int] | tuple[int, int, Path],
        subdirs: list[Path],
        specs: tuple[tuple[Path, IgnoreSpecType], ...],
        depth: int,
        inherited_match: bool,
        effective_root: Path,
    ) -> None:
        self.dir_key = dir_key
        self.memo_key = memo_key
        self.subdirs = subdirs
        self.idx = 0
        self.specs = specs
        self.depth = depth
        self.inherited_match = inherited_match
        self.effective_root = effective_root
        self.had_incomplete_child = False


def check_file_limit(count: int, file_limit: int | None) -> bool:
    """Verify whether directory entry count does not exceed filelimit threshold."""
    if file_limit is not None and file_limit < 0:
        field_name = "file_limit"
        raise make_negative_bound_error(field_name, file_limit)

    return file_limit is None or count <= file_limit


def check_depth_limit(current_depth: int, max_depth: int | None) -> bool:
    """Determine whether traversal can descend further based on maximum depth."""
    if max_depth is not None and max_depth < 0:
        field_name = "max_depth"
        raise make_negative_bound_error(field_name, max_depth)

    return max_depth is None or current_depth < max_depth


def should_skip_dir(dir_name: str, *, include_hidden: bool) -> bool:
    """Determine if a directory should be skipped during descent."""
    return dir_name == ".git" or bool(not include_hidden and dir_name.startswith("."))


def is_candidate_file_entry(entry: os.DirEntry[str], *, follow_symlinks: bool) -> bool:
    """Determine if a directory entry is a candidate file or unfollowed symlink."""
    try:
        return entry.is_file(follow_symlinks=follow_symlinks) or (
            not follow_symlinks and entry.is_symlink() is True
        )
    except (OSError, RuntimeError):
        return False


def _can_skip_entry_by_tags(
    entry: os.DirEntry[str] | None,
    config: TraversalConfig,
    *,
    filename: str,
) -> bool:
    """Determine if a directory entry can be skipped early by filename tags."""
    if entry is not None and config.follow_symlinks:
        with contextlib.suppress(OSError, RuntimeError):
            if entry.is_symlink() is True:
                return False

    return can_skip_file_by_tags(filename, config)


def _can_skip_candidate_file(  # noqa: PLR0913 - wide CLI/config signature
    path: Path,
    entry: os.DirEntry[str] | None,
    config: TraversalConfig,
    *,
    base_root: Path,
    prefix: Path | None,
    matcher: PatternMatcher | None,
    inherited_match: bool,
) -> bool:
    """Check if a candidate file can be skipped before full classification."""
    rel_path = _resolve_relative(path, base_root, prefix=prefix)
    if matcher and not matcher.matches_file(rel_path, inherited_match=inherited_match):
        return True

    return _can_skip_entry_by_tags(entry, config, filename=path.name)


def is_valid_descent_dir(directory: Path, *, follow_symlinks: bool) -> bool:
    """Revalidate a queued directory path before opening or loading child ignore files."""
    if follow_symlinks:
        return True

    try:
        st = directory.stat(follow_symlinks=False)
    except OSError:
        return True

    return not stat.S_ISLNK(st.st_mode) and stat.S_ISDIR(st.st_mode)


def _scan_sorted_entries(
    directory: Path,
    memo: MutableMapping[Any, bool],
    memo_key: tuple[int, int] | tuple[int, int, Path],
    *,
    file_limit: int | None = None,
    on_error: Callable[[OSError], None] | None = None,
) -> list[os.DirEntry[str]] | None:
    """Scan directory entries safely, enforcing ``file_limit`` and tracking memo on error."""
    try:
        entries: list[os.DirEntry[str]] = []
        with os.scandir(directory) as scan_it:
            for entry in scan_it:
                entries.append(entry)
                if file_limit is not None and len(entries) > file_limit:
                    memo[memo_key] = False
                    return None
    except (OSError, RuntimeError) as err:
        memo[memo_key] = False
        if isinstance(err, OSError) and on_error is not None:
            if not err.filename:
                err.filename = str(directory)

            on_error(err)

        return None
    else:
        entries.sort(key=lambda e: e.name)
        return entries
