"""File classification and content analysis engine."""

from __future__ import annotations

from typing import TYPE_CHECKING

import identify.identify as identify_engine

from findfmt.classifiers._inspection import (
    _check_executable,
    _extract_timestamps_and_indicator,
    _inspect_metadata,
    _read_symlink_target,
    _resolve_file_location,
    _resolve_relative,
    compute_relative_prefix,
    extract_shebang,
    extract_shebang_from_buffer,
)
from findfmt.classifiers.filetype_backend import classify_with_filetype
from findfmt.classifiers.identify_backend import InspectionState, classify_with_identify
from findfmt.classifiers.infer_backend import (
    classify_with_infer,
    resolve_effective_chain,
)
from findfmt.classifiers.magic_rust_backends import (
    classify_state_with_file_format,
    classify_state_with_mimetype_detector,
)
from findfmt.classifiers.magika_backend import classify_state_with_magika
from findfmt.classifiers.mimetypes_backend import (
    classify_with_mime_guess,
    classify_with_mimetypes,
)
from findfmt.classifiers.protocol import (
    DEFAULT_CLASSIFIERS,
    ClassificationOutcome,
    ClassifierBackend,
    CustomClassifier,
    finalize_custom_outcome,
    structural_file_tags,
)
from findfmt.classifiers.puremagic_backend import classify_state_with_puremagic
from findfmt.classifiers.registry import (
    ensure_classifier_chain_available,
    get_custom_classifier,
    normalize_classifier_chain,
)
from findfmt.classifiers.tree_magic_backend import classify_with_tree_magic
from findfmt.exceptions import make_negative_bound_error
from findfmt.metadata import extract_metadata
from findfmt.models import FileInfo

if TYPE_CHECKING:
    import os
    from collections.abc import Iterable
    from pathlib import Path

__all__ = [
    "classify_file",
    "compute_relative_prefix",
    "extract_shebang",
    "extract_shebang_from_buffer",
    "get_known_tags",
]


def get_known_tags() -> frozenset[str]:
    """Retrieve all known format and type tags recognized by the engine."""
    return frozenset(identify_engine.ALL_TAGS)


def _finalize_state_outcome(
    state: InspectionState,
    outcome: ClassificationOutcome,
) -> ClassificationOutcome:
    """Merge baseline structural and MIME tags into a Tier 4 custom classifier outcome."""
    base = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    return finalize_custom_outcome(base, outcome)


_STRUCTURAL_TAG_NAMES: frozenset[str] = frozenset(
    {"file", "executable", "non-executable", "symlink"},
)


def _refresh_structural_tags(
    state: InspectionState,
    outcome: ClassificationOutcome,
) -> ClassificationOutcome:
    """Synchronize structural tags with ``state`` refreshed during ``read_header``."""
    fresh_structural = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    updated = (set(outcome.tags) - _STRUCTURAL_TAG_NAMES) | fresh_structural
    return ClassificationOutcome(
        matched=outcome.matched,
        tags=frozenset(updated),
        mime_type=outcome.mime_type,
        shebang=outcome.shebang,
    )


def _eval_custom_stage(
    state: InspectionState,
    stage: str,
    unmatched_tags: set[str],
) -> ClassificationOutcome:
    """Evaluate a registered Tier 4 custom classifier stage and accumulate unmatched tags."""
    hook = get_custom_classifier(stage)
    raw = hook(state.to_context()) if hook is not None else None
    outcome = _finalize_state_outcome(state, raw) if raw is not None else ClassificationOutcome(matched=False)
    if not outcome.matched:
        unmatched_tags.update(outcome.tags)

    return outcome


_PURE_CTX_STAGES = {
    ClassifierBackend.MIMETYPES.value: classify_with_mimetypes,
    ClassifierBackend.MIME_GUESS.value: classify_with_mime_guess,
}
_HEADER_CTX_STAGES = {
    ClassifierBackend.INFER.value: classify_with_infer,
    ClassifierBackend.TREE_MAGIC.value: classify_with_tree_magic,
    ClassifierBackend.FILETYPE.value: classify_with_filetype,
}
_STATE_STAGES = {
    ClassifierBackend.IDENTIFY.value: classify_with_identify,
    ClassifierBackend.FILE_FORMAT.value: classify_state_with_file_format,
    ClassifierBackend.MAGIKA.value: classify_state_with_magika,
    ClassifierBackend.MIMETYPE_DETECTOR.value: classify_state_with_mimetype_detector,
    ClassifierBackend.PUREMAGIC.value: classify_state_with_puremagic,
}


def _eval_chain_stage(
    state: InspectionState,
    stage: str,
    unmatched_tags: set[str],
) -> ClassificationOutcome | None:
    """Evaluate a single priority-chain stage, returning a matched outcome or None."""
    if stage in _STATE_STAGES:
        outcome = _STATE_STAGES[stage](state)
    elif stage in _PURE_CTX_STAGES:
        outcome = _PURE_CTX_STAGES[stage](state.to_context())
    elif stage in _HEADER_CTX_STAGES:
        raw = _HEADER_CTX_STAGES[stage](state.to_context())
        outcome = _refresh_structural_tags(state, raw) if raw.matched else raw
    else:
        outcome = _eval_custom_stage(state, stage, unmatched_tags)

    return outcome if outcome.matched else None


def _run_classifier_chain(
    state: InspectionState,
    chain: tuple[str, ...],
    custom_classifier: CustomClassifier | None,
) -> ClassificationOutcome:
    """Evaluate Tier 4 hook and configured priority chain, short-circuiting on first match."""
    unmatched_tags: set[str] = set()
    if custom_classifier is not None:
        custom_res = custom_classifier(state.to_context())
        if custom_res is not None:
            finalized = _finalize_state_outcome(state, custom_res)
            if finalized.matched:
                return finalized

            unmatched_tags.update(finalized.tags)

    for stage in resolve_effective_chain(chain):
        matched = _eval_chain_stage(state, stage, unmatched_tags)
        if matched is not None:
            return matched

    unmatched_tags.update(
        structural_file_tags(
            exists=state.exists,
            is_file=state.is_file,
            is_symlink=state.is_symlink,
            is_executable=state.is_executable,
        ),
    )
    return ClassificationOutcome(matched=False, tags=frozenset(unmatched_tags))


def _validate_classify_inputs(
    accumulated_size: int | None,
    custom_classifier: CustomClassifier | None,
) -> None:
    """Validate optional ``accumulated_size`` and ``custom_classifier`` arguments."""
    if accumulated_size is not None and accumulated_size < 0:
        err = make_negative_bound_error("accumulated_size", accumulated_size)
        raise err

    if custom_classifier is not None and not callable(custom_classifier):
        msg = "custom_classifier must be callable or None"
        raise TypeError(msg)


def classify_file(  # noqa: PLR0913 - wide CLI/config signature
    path: Path,
    root_path: Path | None = None,
    prefix: Path | None = None,
    accumulated_size: int | None = None,
    *,
    entry: os.DirEntry[str] | None = None,
    follow_symlinks: bool = False,
    classifiers: Iterable[str] | str | None = None,
    custom_classifier: CustomClassifier | None = None,
) -> FileInfo:
    """Classify a file path via the configured backend priority chain and optional Tier 4 hook."""
    _validate_classify_inputs(accumulated_size, custom_classifier)

    if classifiers is None or classifiers == DEFAULT_CLASSIFIERS:
        chain = DEFAULT_CLASSIFIERS
    else:
        chain = normalize_classifier_chain(classifiers)
        ensure_classifier_chain_available(chain)

    str_path = str(path)
    is_symlink, exists, is_file, size_bytes, stat_result = _inspect_metadata(
        path,
        entry=entry,
        follow_symlinks=follow_symlinks,
    )
    symlink_target = _read_symlink_target(path, is_symlink=is_symlink)
    follow_target = not is_symlink or follow_symlinks
    initial_exec = _check_executable(
        path,
        exists=exists and follow_target,
        stat_result=stat_result,
    )
    state = InspectionState(
        path=path,
        str_path=str_path,
        exists=exists,
        is_file=is_file,
        is_symlink=is_symlink,
        follow_symlinks=follow_symlinks,
        follow_target=follow_target,
        symlink_target=symlink_target,
        size_bytes=size_bytes,
        stat_result=stat_result,
        is_executable=initial_exec,
    )
    if chain == DEFAULT_CLASSIFIERS and custom_classifier is None:
        outcome = classify_with_identify(state)
    else:
        outcome = _run_classifier_chain(state, chain, custom_classifier)

    permissions_str, owner_user, owner_group, inode, device = extract_metadata(
        state.stat_result,
    )
    relative_path = _resolve_relative(path, root_path, prefix=prefix)
    resolved_path = _resolve_file_location(
        path,
        entry=entry,
        is_symlink=is_symlink,
        exists=exists,
    )
    effective_size = accumulated_size if accumulated_size is not None else state.size_bytes
    mtime, ctime, indicator = _extract_timestamps_and_indicator(
        state.stat_result,
        is_symlink=is_symlink,
        is_executable=state.is_executable,
    )
    return FileInfo(
        path=resolved_path,
        relative_path=relative_path,
        tags=outcome.tags,
        shebang=outcome.shebang,
        mime_type=outcome.mime_type,
        is_executable=state.is_executable,
        is_symlink=is_symlink,
        symlink_target=symlink_target,
        size_bytes=effective_size,
        permissions_str=permissions_str,
        owner_user=owner_user,
        owner_group=owner_group,
        inode=inode,
        device=device,
        accumulated_size=accumulated_size,
        mtime=mtime,
        ctime=ctime,
        indicator=indicator,
    )
