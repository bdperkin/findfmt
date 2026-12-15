"""Iterative directory-descent and root-resolution helpers for `findfmt.traversal.engine`."""

from __future__ import annotations

import errno
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from findfmt.traversal._pruning import _TraversalFrame
from findfmt.traversal.boundaries import (
    check_depth_limit,
    has_matching_descendants,
    should_skip_symlink_dir,
    yield_matching_items,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from findfmt.ignore_sources import IgnoreSpecType
    from findfmt.models import FileInfo, TraversalConfig
    from findfmt.traversal.patterns import PatternMatcher
else:
    IgnoreSpecType = Any

__all__ = [
    "WalkContext",
    "classify_root_kind",
    "enter_directory",
    "resolve_existing_root",
    "should_enter_subdir",
]


@dataclass(frozen=True)
class WalkContext:
    """Shared traversal state threaded through iterative directory descent."""

    config: TraversalConfig
    base_root: Path
    visited: set[Path] | None
    prefix: Path | None
    root_dev: int | None
    matcher: PatternMatcher
    accumulated_sizes: dict[Path, int] | None
    prune_memo: dict[tuple[int, int], bool]
    on_error: Callable[[OSError], None] | None
    frames: list[_TraversalFrame]
    scan_entries: Callable[
        [Path, tuple[tuple[Path, IgnoreSpecType], ...]],
        tuple[list[Path], list[tuple[Path, os.DirEntry[str]]]],
    ]


def should_enter_subdir(
    subdir: Path,
    child_specs: tuple[tuple[Path, IgnoreSpecType], ...],
    ctx: WalkContext,
    *,
    child_depth: int,
    child_inherit: bool,
) -> bool:
    """Return True if subdir passes empty-pruning and symlink-loop checks."""
    if (
        ctx.config.dirs_only
        and ctx.config.prune_empty
        and not has_matching_descendants(
            subdir,
            ctx.config,
            child_specs,
            root_dev=ctx.root_dev,
            current_depth=child_depth,
            matcher=ctx.matcher,
            inherited_match=child_inherit,
            base_root=ctx.base_root,
            memo=ctx.prune_memo,
            on_error=ctx.on_error,
        )
    ):
        return False

    return not should_skip_symlink_dir(
        subdir,
        follow_symlinks=ctx.config.follow_symlinks,
        visited=ctx.visited,
    )


def enter_directory(
    curr_dir: Path,
    specs: tuple[tuple[Path, IgnoreSpecType], ...],
    ctx: WalkContext,
    *,
    current_depth: int,
    inherited_match: bool,
) -> Iterator[FileInfo]:
    """Scan a directory, yield immediate items if pre-order, and push descent frame."""
    subdirs, files = ctx.scan_entries(curr_dir, specs)
    targets = subdirs if ctx.config.dirs_only else files
    current_items = yield_matching_items(
        targets,
        ctx.config,
        specs,
        base_root=ctx.base_root,
        prefix=ctx.prefix,
        root_dev=ctx.root_dev,
        current_depth=current_depth,
        matcher=ctx.matcher,
        inherited_match=inherited_match,
        accumulated_sizes=ctx.accumulated_sizes,
        prune_memo=ctx.prune_memo,
        on_error=ctx.on_error,
    )
    can_descend = check_depth_limit(current_depth, ctx.config.max_depth) and bool(
        subdirs,
    )
    if ctx.config.dirs_first and can_descend:
        ctx.frames.append(
            _TraversalFrame(
                subdirs=subdirs,
                specs=specs,
                depth=current_depth,
                inherited_match=inherited_match,
                deferred_items=current_items,
            ),
        )
        return

    yield from current_items
    if can_descend:
        ctx.frames.append(
            _TraversalFrame(
                subdirs=subdirs,
                specs=specs,
                depth=current_depth,
                inherited_match=inherited_match,
            ),
        )


def classify_root_kind(
    resolved_root: Path,
    *,
    follow_symlinks: bool,
) -> tuple[bool, bool]:
    """Return (is_file_or_link, is_dir) for a resolved root path."""
    try:
        is_file = resolved_root.is_file() or (not follow_symlinks and resolved_root.is_symlink())
        return is_file, (False if is_file else resolved_root.is_dir())
    except (OSError, RuntimeError):
        return False, False


def _report_root_error(
    root: Path,
    err: OSError | RuntimeError,
    on_error: Callable[[OSError], None] | None,
) -> None:
    """Invoke on_error callback ensuring err.filename is populated."""
    if isinstance(err, OSError) and on_error is not None:
        if not err.filename:
            err.filename = str(root)

        on_error(err)


def resolve_existing_root(
    root: Path,
    on_error: Callable[[OSError], None] | None,
    *,
    follow_symlinks: bool = False,
) -> Path | None:
    """Resolve a root path if it exists, reporting missing or inaccessible roots via on_error."""
    try:
        is_symlink = root.is_symlink()
        if is_symlink and not follow_symlinks:
            return root.parent.resolve() / root.name

        resolved_root = root.resolve()
        exists = resolved_root.exists()
    except (OSError, RuntimeError) as err:
        _report_root_error(root, err, on_error)
        return None

    if exists:
        return (
            root.parent.resolve() / root.name if is_symlink and not resolved_root.is_dir() else resolved_root
        )

    if not is_symlink:
        _report_root_error(
            root,
            FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(root)),
            on_error,
        )

    return None
