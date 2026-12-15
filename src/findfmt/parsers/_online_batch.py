"""Batched online classification and fused path-resolution helpers for --from-file."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from findfmt.classifiers.mimetypes_backend import classify_virtual_entry
from findfmt.models import FileInfo

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from findfmt.models import TraversalConfig
    from findfmt.parsers.flat_parser import ParsedEntry

__all__ = [
    "ONLINE_BATCH_SIZE",
    "OnlineBatchContext",
    "classify_online_chunk",
    "finalize_online_info",
    "prepare_entry_target",
]
ONLINE_BATCH_SIZE = 256


@dataclass(frozen=True, slots=True)
class OnlineBatchContext:
    """Shared root-confinement and classification context for one --from-file ingestion."""

    root: Path
    abspath_root: Path
    resolved_root: Path
    config: TraversalConfig
    active_classify: Callable[..., FileInfo]
    allow_rust_batch: bool


def _safe_exists(path: Path) -> bool:
    """Return True if path exists, treating OS or path-value errors as non-existent."""
    try:
        return path.exists()
    except (OSError, ValueError):
        return False


def _lexical_candidate(
    normalized: str,
    raw_path: Path,
    abspath_root: Path,
    resolved_root: Path,
) -> Path | None:
    """Return candidate path if lexically within root, or None if it escapes."""
    if "\0" in normalized:
        return None

    if raw_path.is_absolute() or normalized.startswith("/"):
        lexical = Path(os.path.normpath(raw_path.absolute()))
        if not (lexical.is_relative_to(resolved_root) or lexical.is_relative_to(abspath_root)):
            return None

        return lexical

    candidate = Path(os.path.normpath(resolved_root / raw_path))
    return candidate if candidate.is_relative_to(resolved_root) else None


def _check_confinement(
    normalized: str,
    raw_path: Path,
    ctx: OnlineBatchContext,
    *,
    is_abs: bool,
) -> tuple[bool, Path | None]:
    """Check whether entry stays within root, returning `(within_root, resolved_original)`."""
    candidate = _lexical_candidate(
        normalized,
        raw_path,
        ctx.abspath_root,
        ctx.resolved_root,
    )
    if candidate is None:
        return False, None

    if ctx.config.offline:
        return True, None

    original_target = raw_path if is_abs else (ctx.root / raw_path)
    try:
        resolved_orig = original_target.resolve()
    except (OSError, RuntimeError, ValueError):
        return False, None

    if not resolved_orig.is_relative_to(ctx.resolved_root):
        return False, None

    return True, resolved_orig


def _resolve_relative_target(
    rel_target: Path,
    pre_resolved: Path | None,
    *,
    offline: bool,
) -> tuple[Path, bool]:
    """Compute target path and existence flag for a relative listing entry."""
    if offline or not _safe_exists(rel_target):
        return rel_target, False

    if pre_resolved is not None:
        return pre_resolved, True

    try:
        return rel_target.resolve(), True
    except (OSError, RuntimeError):
        return rel_target, True


def _is_direct_symlink(path: Path) -> bool:
    """Return True when ``path`` itself is a symbolic link (without following it)."""
    try:
        return path.is_symlink()
    except (OSError, ValueError):
        return False


def _select_online_abs_target(
    raw_path: Path,
    pre_resolved: Path | None,
    *,
    offline: bool,
    follow_symlinks: bool,
) -> Path:
    """Preserve in-root symlink identity when not following symlinks; use canonical path otherwise."""
    if offline or pre_resolved is None:
        return raw_path

    if not follow_symlinks and _is_direct_symlink(raw_path):
        return raw_path

    return pre_resolved


def prepare_entry_target(
    entry: ParsedEntry,
    ctx: OnlineBatchContext,
    *,
    allow_outside_root: bool | None = None,
) -> tuple[bool, Path, Path, bool]:
    """Validate root confinement and compute `(within_root, target_path, rel_path, exists)`."""
    effective_allow_outside = (
        ctx.config.allow_outside_root if allow_outside_root is None else allow_outside_root
    )
    offline = ctx.config.offline
    normalized = entry.path_str.replace("\\", "/")
    raw_path = Path(normalized)
    is_abs = raw_path.is_absolute() or normalized.startswith("/")
    pre_resolved: Path | None = None
    if not effective_allow_outside:
        within_root, pre_resolved = _check_confinement(
            normalized,
            raw_path,
            ctx,
            is_abs=is_abs,
        )
        if not within_root:
            return False, raw_path, raw_path, False

    if is_abs:
        rel_path = raw_path.relative_to(ctx.root) if raw_path.is_relative_to(ctx.root) else raw_path
        target = _select_online_abs_target(
            raw_path,
            pre_resolved,
            offline=offline,
            follow_symlinks=ctx.config.follow_symlinks,
        )
        exists = False if offline else _safe_exists(target)
        return True, target, rel_path, exists

    target_path, exists = _resolve_relative_target(
        ctx.root / raw_path,
        pre_resolved,
        offline=offline,
    )
    return True, target_path, raw_path, exists


def finalize_online_info(
    info: FileInfo,
    entry: ParsedEntry,
    rel_path: Path,
    effective_root: Path,
) -> FileInfo:
    """Normalize relative_path and merge parsed symlink metadata onto an online FileInfo."""
    if not info.path.is_relative_to(effective_root):
        info = replace(info, relative_path=rel_path)

    if entry.is_symlink or entry.symlink_target is not None:
        return replace(
            info,
            is_symlink=True,
            symlink_target=entry.symlink_target,
            tags=info.tags | frozenset({"symlink"}),
        )

    return info


def classify_offline_prepared(
    entry: ParsedEntry,
    target_path: Path,
    rel_path: Path,
    config: TraversalConfig,
) -> FileInfo:
    """Classify an offline or missing prepared entry without filesystem I/O."""
    tags, mime_type, shebang, is_executable = classify_virtual_entry(
        target_path,
        is_symlink=entry.is_symlink,
        symlink_target=entry.symlink_target,
        classifiers=config.classifiers,
        custom_classifier=config.custom_classifier,
    )
    indicator = "@" if entry.is_symlink else ("*" if is_executable else None)
    return FileInfo(
        path=target_path,
        relative_path=rel_path,
        tags=tags,
        shebang=shebang,
        mime_type=mime_type,
        is_executable=is_executable,
        is_symlink=entry.is_symlink,
        symlink_target=entry.symlink_target,
        size_bytes=0,
        indicator=indicator,
    )


def _run_rust_online_batch(
    online_paths: list[Path],
    root: Path,
    config: TraversalConfig,
    *,
    allow_rust_batch: bool,
) -> list[FileInfo] | None:
    """Invoke native Rust batch path classification when active and paths are present."""
    if not allow_rust_batch or not online_paths:
        return None

    core_mod = importlib.import_module("findfmt.core")
    batch_fn = cast(
        "Callable[..., list[FileInfo] | None]",
        core_mod.classify_paths_batch,
    )
    return batch_fn(
        online_paths,
        root_path=root,
        classifiers=config.classifiers,
        custom_classifier=config.custom_classifier,
    )


def classify_online_chunk(
    chunk: Sequence[tuple[ParsedEntry, Path, Path, bool]],
    ctx: OnlineBatchContext,
) -> list[FileInfo]:
    """Classify a prepared chunk, batching existing entries via Rust when active."""
    online_slots = [(idx, target_path) for idx, (_e, target_path, _r, exists) in enumerate(chunk) if exists]
    batched_infos = _run_rust_online_batch(
        [path for _idx, path in online_slots],
        ctx.root,
        ctx.config,
        allow_rust_batch=ctx.allow_rust_batch,
    )
    results: dict[int, FileInfo] = {}
    if batched_infos is not None and len(batched_infos) == len(online_slots):
        for (slot, _path), raw_info in zip(online_slots, batched_infos, strict=True):
            entry, _target, rel_path, _exists = chunk[slot]
            results[slot] = finalize_online_info(
                raw_info,
                entry,
                rel_path,
                ctx.resolved_root,
            )

    ordered: list[FileInfo] = []
    for idx, (entry, target_path, rel_path, exists) in enumerate(chunk):
        batched = results.get(idx)
        if batched is not None:
            ordered.append(batched)
        elif not exists:
            ordered.append(
                classify_offline_prepared(entry, target_path, rel_path, ctx.config),
            )
        else:
            raw_info = ctx.active_classify(
                target_path,
                root_path=ctx.root,
                classifiers=ctx.config.classifiers,
                custom_classifier=ctx.config.custom_classifier,
            )
            ordered.append(
                finalize_online_info(raw_info, entry, rel_path, ctx.resolved_root),
            )

    return ordered
