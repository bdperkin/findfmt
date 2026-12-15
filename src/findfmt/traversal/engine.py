"""Core directory traversal routines with .gitignore and boundaries integration."""

from __future__ import annotations

import contextlib
from pathlib import Path  # noqa: TC003 - runtime signature introspection
from typing import TYPE_CHECKING, Any

from findfmt.classifier import compute_relative_prefix
from findfmt.classifiers.registry import ensure_classifier_chain_available
from findfmt.ignore_registry import resolve_configured_ignore_sources
from findfmt.models import SortKey
from findfmt.parsers import ingest_from_file
from findfmt.parsers.engine import _use_online_classifier
from findfmt.sizes import _calculate_accumulated_sizes
from findfmt.traversal._pruning import is_valid_descent_dir
from findfmt.traversal._walk_loop import (
    WalkContext,
    classify_root_kind,
    enter_directory,
    resolve_existing_root,
    should_enter_subdir,
)
from findfmt.traversal.boundaries import (
    check_depth_limit,
    check_file_limit,
    classify_file,
    filter_directory_entry,
    init_visited_dirs,
    is_candidate_file_entry,
    matches_filter,
    should_skip_dir,
)
from findfmt.traversal.devices import _resolve_device_strict
from findfmt.traversal.ignore import (
    load_child_specs,
    load_custom_gitignore_spec,
    load_git_exclude_spec,
    load_gitignore_spec,
    load_global_gitignore_spec,
    resolve_specs_for_config,
)
from findfmt.traversal.patterns import create_pattern_matcher
from findfmt.traversal.sorting import collect_directory_entries

if TYPE_CHECKING:
    import os
    from collections.abc import Callable, Iterator

    from findfmt.ignore_sources import IgnoreSource, IgnoreSpecType
    from findfmt.models import FileInfo, TraversalConfig
    from findfmt.traversal._pruning import _TraversalFrame
    from findfmt.traversal.patterns import PatternMatcher
else:
    IgnoreSpecType = Any

__all__ = [
    "find_files",
    "load_custom_gitignore_spec",
    "load_git_exclude_spec",
    "load_gitignore_spec",
    "load_global_gitignore_spec",
    "matches_filter",
    "should_skip_dir",
    "traverse_directory",
]


def _scan_directory_entries(  # noqa: PLR0913 - wide CLI/config signature
    root: Path,
    config: TraversalConfig,
    specs: tuple[tuple[Path, IgnoreSpecType], ...],
    *,
    root_dev: int | None = None,
    matcher: PatternMatcher | None = None,
    base_root: Path | None = None,
    on_error: Callable[[OSError], None] | None = None,
) -> tuple[list[Path], list[tuple[Path, os.DirEntry[str]]]]:
    """Scan and partition directory entries into subdirectories and files."""
    entries = collect_directory_entries(root, config, on_error=on_error)
    if entries is None:
        return [], []

    subdirs: list[Path] = []
    files: list[tuple[Path, os.DirEntry[str]]] = []
    for entry in entries:
        filtered = filter_directory_entry(
            entry,
            config,
            specs,
            root_dev,
            matcher=matcher,
            base_root=base_root,
        )
        if filtered is None:
            continue

        entry_path, is_dir = filtered
        if is_dir:
            if not should_skip_dir(entry.name, include_hidden=config.include_hidden):
                subdirs.append(entry_path)
        elif is_candidate_file_entry(entry, follow_symlinks=config.follow_symlinks):
            files.append((entry_path, entry))

    return subdirs, files


def _drain_traversal_frames(
    ctx: WalkContext,
    active_sources: tuple[IgnoreSource, ...],
) -> Iterator[FileInfo]:
    """Iteratively descend queued traversal frames and yield post-order deferred items."""
    config = ctx.config
    frames = ctx.frames
    while frames:
        top = frames[-1]
        if top.idx >= len(top.subdirs):
            frames.pop()
            if top.deferred_items is not None:
                yield from top.deferred_items

            continue

        subdir = top.subdirs[top.idx]
        top.idx += 1
        if not is_valid_descent_dir(subdir, follow_symlinks=config.follow_symlinks):
            continue

        child_specs = (
            load_child_specs(subdir, top.specs, sources=active_sources) if active_sources else top.specs
        )
        child_inherit = ctx.matcher.should_inherit_match(
            subdir,
            base_root=ctx.base_root,
            parent_inherited=top.inherited_match,
        )
        if not should_enter_subdir(
            subdir,
            child_specs,
            ctx,
            child_depth=top.depth + 1,
            child_inherit=child_inherit,
        ):
            continue

        yield from enter_directory(
            subdir,
            child_specs,
            ctx,
            current_depth=top.depth + 1,
            inherited_match=child_inherit,
        )


def traverse_directory(  # noqa: PLR0913 - wide CLI/config signature
    root: Path,
    config: TraversalConfig,
    active_specs: tuple[tuple[Path, IgnoreSpecType], ...] | None = None,
    *,
    base_root: Path | None = None,
    visited_dirs: set[Path] | None = None,
    prefix: Path | None = None,
    root_dev: int | None = None,
    current_depth: int = 1,
    matcher: PatternMatcher | None = None,
    inherited_match: bool = False,
    accumulated_sizes: dict[Path, int] | None = None,
    prune_memo: dict[tuple[int, int], bool] | None = None,
    on_error: Callable[[OSError], None] | None = None,
) -> Iterator[FileInfo]:
    """Iteratively traverse a directory hierarchy honoring .gitignore, filters, and boundaries."""
    check_depth_limit(0, config.max_depth)
    check_file_limit(0, config.file_limit)
    if base_root is None:
        with contextlib.suppress(OSError, RuntimeError):
            root = root.resolve()

    effective_base = base_root if base_root is not None else root
    active_matcher = matcher if matcher is not None else create_pattern_matcher(config)
    effective_dev, dev_ok = _resolve_device_strict(
        root,
        one_file_system=config.one_file_system,
        root_dev=root_dev,
        on_error=on_error,
    )
    if not dev_ok:
        return

    frames: list[_TraversalFrame] = []

    def _scan_dir(
        curr_dir: Path,
        active_dir_specs: tuple[tuple[Path, IgnoreSpecType], ...],
    ) -> tuple[list[Path], list[tuple[Path, os.DirEntry[str]]]]:
        """Bind walk context to `_scan_directory_entries` for the active root."""
        return _scan_directory_entries(
            curr_dir,
            config,
            active_dir_specs,
            root_dev=effective_dev,
            matcher=active_matcher,
            base_root=effective_base,
            on_error=on_error,
        )

    ctx = WalkContext(
        config=config,
        base_root=effective_base,
        visited=init_visited_dirs(
            root,
            follow_symlinks=config.follow_symlinks,
            visited=visited_dirs,
        ),
        prefix=prefix,
        root_dev=effective_dev,
        matcher=active_matcher,
        accumulated_sizes=accumulated_sizes,
        prune_memo=prune_memo if prune_memo is not None else {},
        on_error=on_error,
        frames=frames,
        scan_entries=_scan_dir,
    )
    active_sources = resolve_configured_ignore_sources(
        respect_gitignore=config.respect_gitignore,
        ignore_types=config.ignore_types,
    )
    specs = resolve_specs_for_config(root, config, active_specs)
    yield from enter_directory(
        root,
        specs,
        ctx,
        current_depth=current_depth,
        inherited_match=inherited_match,
    )
    yield from _drain_traversal_frames(ctx, active_sources)


def _traverse_single_root(
    root: Path,
    resolved_root: Path,
    config: TraversalConfig,
    matcher: PatternMatcher,
    *,
    on_error: Callable[[OSError], None] | None = None,
) -> Iterator[FileInfo]:
    """Yield matching items from a single root path (file or directory)."""
    is_file, is_dir = classify_root_kind(
        resolved_root,
        follow_symlinks=config.follow_symlinks,
    )
    if is_file:
        if not config.dirs_only:
            prefix = compute_relative_prefix(root.parent) if config.relative_prefix else None
            info = classify_file(
                resolved_root,
                root_path=resolved_root.parent,
                prefix=prefix,
                follow_symlinks=config.follow_symlinks,
                classifiers=config.classifiers,
                custom_classifier=config.custom_classifier,
            )
            if matches_filter(info, config, matcher=matcher):
                yield info

        return

    if not is_dir:
        return

    effective_dev, dev_ok = _resolve_device_strict(
        resolved_root,
        one_file_system=config.one_file_system,
        root_dev=None,
        on_error=on_error,
    )
    if not dev_ok:
        return

    accumulated_sizes = (
        _calculate_accumulated_sizes(
            resolved_root,
            follow_symlinks=config.follow_symlinks,
            include_hidden=config.include_hidden,
            root_dev=effective_dev,
            file_limit=config.file_limit,
        )
        if config.accumulate_size
        else None
    )
    prefix = compute_relative_prefix(root) if config.relative_prefix else None
    yield from traverse_directory(
        resolved_root,
        config,
        base_root=resolved_root,
        prefix=prefix,
        root_dev=effective_dev,
        matcher=matcher,
        accumulated_sizes=accumulated_sizes,
        on_error=on_error,
    )


def _iter_from_file_with_fallback_classifier(
    config: TraversalConfig,
) -> Iterator[FileInfo]:
    """Advance ``ingest_from_file`` step-by-step while scoping the fallback classifier per step."""
    listing_iter = iter(ingest_from_file(config))
    while True:
        with _use_online_classifier(classify_file):
            try:
                item = next(listing_iter)
            except StopIteration:
                return

        yield item


def find_files(
    config: TraversalConfig,
    *,
    on_error: Callable[[OSError], None] | None = None,
) -> Iterator[FileInfo]:
    """Discover and classify files across all configured root paths or external listings."""
    check_depth_limit(0, config.max_depth)
    check_file_limit(0, config.file_limit)
    ensure_classifier_chain_available(config.classifiers)
    if config.from_file is not None:
        yield from _iter_from_file_with_fallback_classifier(config)
        return

    matcher = create_pattern_matcher(config)
    roots = config.root_paths if config.sort_by == SortKey.NONE else sorted(config.root_paths)
    for root in roots:
        resolved_root = resolve_existing_root(
            root,
            on_error,
            follow_symlinks=config.follow_symlinks,
        )
        if resolved_root is not None:
            yield from _traverse_single_root(
                root,
                resolved_root,
                config,
                matcher,
                on_error=on_error,
            )
