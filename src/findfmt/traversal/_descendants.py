"""Iterative descendant-pruning search engine for --prune directory evaluation."""

from __future__ import annotations

import stat
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from findfmt.classifier import _resolve_relative
from findfmt.classifiers.registry import has_python_only_classifiers
from findfmt.traversal._pruning import (
    _can_skip_entry_by_tags,
    _PruneFrame,
    _scan_sorted_entries,
    check_depth_limit,
    is_candidate_file_entry,
    is_valid_descent_dir,
    should_skip_dir,
)
from findfmt.traversal.filters import matches_filter
from findfmt.traversal.ignore import load_child_specs

if TYPE_CHECKING:
    import os
    from collections.abc import Callable, MutableMapping, Sequence
    from pathlib import Path

    from findfmt.ignore_sources import IgnoreSource, IgnoreSpecType
    from findfmt.models import FileInfo, TraversalConfig
    from findfmt.traversal.patterns import PatternMatcher

    FilterEntryFn = Callable[..., tuple[Path, bool] | None]
else:
    IgnoreSpecType = Any

__all__ = [
    "DescendantSearchState",
    "PruneStepTarget",
    "inspect_entries_for_match",
    "run_descendant_search",
    "search_matching_descendants",
]


@dataclass(slots=True)
class DescendantSearchState:
    """Mutable traversal state and callbacks for iterative descendant pruning."""

    config: TraversalConfig
    root_dev: int | None
    matcher: PatternMatcher | None
    filter_entry_fn: FilterEntryFn
    classify_fn: Callable[..., FileInfo]
    active_visited: set[tuple[int, int]]
    active_memo: MutableMapping[Any, bool]
    frames: list[_PruneFrame]
    on_error: Callable[[OSError], None] | None
    active_sources: tuple[IgnoreSource, ...] = ()


@dataclass(frozen=True, slots=True)
class PruneStepTarget:
    """Target directory parameters for a single descendant-pruning step."""

    directory: Path
    specs: tuple[tuple[Path, IgnoreSpecType], ...]
    current_depth: int
    inherited_match: bool
    base_root: Path | None


def inspect_entries_for_match(
    entries: Sequence[os.DirEntry[str]],
    specs: tuple[tuple[Path, IgnoreSpecType], ...],
    *,
    inherited_match: bool,
    base_root: Path | None,
    state: DescendantSearchState,
) -> tuple[list[Path], bool]:
    """Inspect directory entries and return discovered subdirs or immediate match flag."""
    subdirs: list[Path] = []
    config = state.config
    for entry in entries:
        filtered = state.filter_entry_fn(
            entry,
            config,
            specs,
            state.root_dev,
            matcher=state.matcher,
            base_root=base_root,
        )
        if filtered is None:
            continue

        entry_path, is_dir = filtered
        if is_dir:
            if not should_skip_dir(entry.name, include_hidden=config.include_hidden):
                subdirs.append(entry_path)
        elif is_candidate_file_entry(entry, follow_symlinks=config.follow_symlinks):
            if _can_skip_entry_by_tags(entry, config, filename=entry.name):
                continue

            info = state.classify_fn(
                entry_path,
                root_path=base_root,
                entry=entry,
                follow_symlinks=config.follow_symlinks,
                classifiers=config.classifiers,
                custom_classifier=config.custom_classifier,
            )
            if matches_filter(
                info,
                config,
                matcher=state.matcher,
                inherited_match=inherited_match,
            ):
                return [], True

    return subdirs, False


def _make_memo_key(
    dir_key: tuple[int, int],
    target: PruneStepTarget,
    state: DescendantSearchState,
) -> tuple[int, int] | tuple[int, int, Path]:
    """Build a root-relative path-scoped memo key when symlink aliases can diverge."""
    config = state.config
    matcher = state.matcher
    has_patterns = matcher is not None and (matcher.has_includes or matcher.has_excludes)
    has_custom = has_python_only_classifiers(
        config.classifiers,
        config.custom_classifier,
    )
    if config.follow_symlinks and (
        has_patterns
        or has_custom
        or bool(target.specs)
        or config.gitignore_file is not None
        or bool(config.ignore_types)
        or bool(config.ignore_files)
    ):
        return (*dir_key, _resolve_relative(target.directory, target.base_root))

    return dir_key


def _mark_parent_incomplete(state: DescendantSearchState) -> None:
    """Flag the active parent prune frame when a child subtree was skipped early."""
    if state.frames:
        state.frames[-1].had_incomplete_child = True


def _push_prune_frame_or_finalize(
    dir_key: tuple[int, int],
    memo_key: tuple[int, int] | tuple[int, int, Path],
    subdirs: list[Path],
    target: PruneStepTarget,
    state: DescendantSearchState,
) -> None:
    """Push a prune frame when descending, or record emptiness/incompleteness."""
    if not subdirs:
        state.active_memo[memo_key] = False
        return

    if not check_depth_limit(target.current_depth, state.config.max_depth):
        _mark_parent_incomplete(state)
        return

    state.active_visited.add(dir_key)
    effective_root = target.base_root if target.base_root is not None else target.directory
    state.frames.append(
        _PruneFrame(
            dir_key=dir_key,
            memo_key=memo_key,
            subdirs=subdirs,
            specs=target.specs,
            depth=target.current_depth,
            inherited_match=target.inherited_match,
            effective_root=effective_root,
        ),
    )


def _resolve_prune_dir_key(
    directory: Path,
    *,
    follow_symlinks: bool,
) -> tuple[tuple[int, int] | None, bool]:
    """Return ``(dir_key, is_incomplete)`` for a prune target, rejecting TOCTOU symlink swaps."""
    try:
        st = directory.stat(follow_symlinks=follow_symlinks)
    except (OSError, RuntimeError):
        return None, True

    if not follow_symlinks and (stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode)):
        return None, False

    return (st.st_dev, st.st_ino), False


def _step_prune_directory(
    target: PruneStepTarget,
    state: DescendantSearchState,
) -> bool:
    """Inspect a single directory for matching files or push its subdirs onto stack."""
    dir_key, stat_failed = _resolve_prune_dir_key(
        target.directory,
        follow_symlinks=state.config.follow_symlinks,
    )
    if dir_key is None:
        if stat_failed:
            _mark_parent_incomplete(state)

        return False

    if dir_key in state.active_visited:
        _mark_parent_incomplete(state)
        return False

    memo_key = _make_memo_key(dir_key, target, state)
    if memo_key in state.active_memo:
        return state.active_memo[memo_key]

    entries = _scan_sorted_entries(
        target.directory,
        state.active_memo,
        memo_key,
        file_limit=state.config.file_limit,
        on_error=state.on_error,
    )
    if entries is None:
        _mark_parent_incomplete(state)
        return False

    subdirs, found = inspect_entries_for_match(
        entries,
        target.specs,
        inherited_match=target.inherited_match,
        base_root=target.base_root,
        state=state,
    )
    if found:
        state.active_memo[memo_key] = True
        return True

    _push_prune_frame_or_finalize(dir_key, memo_key, subdirs, target, state)
    return False


def _step_prune_subdir(top: _PruneFrame, state: DescendantSearchState) -> bool:
    """Advance top prune frame by one subdirectory and return True on immediate match."""
    subdir = top.subdirs[top.idx]
    top.idx += 1
    if not is_valid_descent_dir(subdir, follow_symlinks=state.config.follow_symlinks):
        return False

    active_sources = state.active_sources
    child_specs = load_child_specs(subdir, top.specs, sources=active_sources) if active_sources else top.specs
    child_inherit = bool(
        state.matcher
        and state.matcher.should_inherit_match(
            subdir,
            base_root=top.effective_root,
            parent_inherited=top.inherited_match,
        ),
    )
    return _step_prune_directory(
        PruneStepTarget(
            directory=subdir,
            specs=child_specs,
            current_depth=top.depth + 1,
            inherited_match=child_inherit,
            base_root=top.effective_root,
        ),
        state,
    )


def search_matching_descendants(
    target: PruneStepTarget,
    state: DescendantSearchState,
) -> bool:
    """Execute iterative depth-first descendant search using memoized directory keys."""
    if _step_prune_directory(target, state):
        return True

    try:
        while state.frames:
            top = state.frames[-1]
            if top.idx >= len(top.subdirs):
                state.frames.pop()
                state.active_visited.discard(top.dir_key)
                if top.had_incomplete_child:
                    _mark_parent_incomplete(state)
                elif state.config.max_depth is None:
                    state.active_memo[top.memo_key] = False
            elif _step_prune_subdir(top, state):
                if state.config.max_depth is None:
                    for frame in state.frames:
                        state.active_memo[frame.memo_key] = True

                return True
    finally:
        for frame in state.frames:
            state.active_visited.discard(frame.dir_key)

    return False


def run_descendant_search(  # noqa: PLR0913 - wide CLI/config signature
    directory: Path,
    config: TraversalConfig,
    specs: tuple[tuple[Path, IgnoreSpecType], ...],
    *,
    filter_entry_fn: FilterEntryFn,
    classify_fn: Callable[..., FileInfo],
    active_sources: tuple[IgnoreSource, ...],
    root_dev: int | None = None,
    current_depth: int = 1,
    matcher: PatternMatcher | None = None,
    inherited_match: bool = False,
    base_root: Path | None = None,
    visited: set[tuple[int, int]] | None = None,
    memo: dict[tuple[int, int], bool] | None = None,
    on_error: Callable[[OSError], None] | None = None,
) -> bool:
    """Build search state/target with pre-resolved ignore sources and execute descendant search."""
    state = DescendantSearchState(
        config=config,
        root_dev=root_dev,
        matcher=matcher,
        filter_entry_fn=filter_entry_fn,
        classify_fn=classify_fn,
        active_visited=visited if visited is not None else set(),
        active_memo=cast("MutableMapping[Any, bool]", memo) if memo is not None else {},
        frames=[],
        on_error=on_error,
        active_sources=active_sources,
    )
    target = PruneStepTarget(
        directory=directory,
        specs=specs,
        current_depth=current_depth,
        inherited_match=inherited_match,
        base_root=base_root,
    )
    return search_matching_descendants(target, state)
