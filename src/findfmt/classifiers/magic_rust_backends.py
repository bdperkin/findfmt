"""Optional Rust ``file-format`` and ``mimetype-detector`` magic backends (#812)."""

from __future__ import annotations

from contextvars import ContextVar
from typing import TYPE_CHECKING, Literal

from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.puremagic_backend import (
    classify_state_with_puremagic,
    classify_with_puremagic,
    ensure_puremagic_available,
)
from findfmt.exceptions import (
    MissingClassifierDependencyError,
    UnsupportedClassifierRuntimeError,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from findfmt.classifiers.identify_backend import InspectionState

__all__ = [
    "ACTIVE_RUST_FILE_FORMAT_BUFFER",
    "ACTIVE_RUST_FILE_FORMAT_PATH",
    "ACTIVE_RUST_MIMETYPE_DETECTOR",
    "MIMETYPE_DETECTOR_HEADER_BYTES",
    "RustFeatureStatusCode",
    "classify_state_with_file_format",
    "classify_state_with_mimetype_detector",
    "classify_with_file_format",
    "classify_with_mimetype_detector",
    "is_puremagic_installed",
]
RustFeatureStatusCode = Literal["active", "not_compiled", "disabled"]
MIMETYPE_DETECTOR_HEADER_BYTES: int = 3072
_SYNTHETIC_BUFFER_BYTES: int = 36870
ACTIVE_RUST_FILE_FORMAT_BUFFER: ContextVar[Callable[[bytes], tuple[str, str] | None] | None] = ContextVar(
    "ACTIVE_RUST_FILE_FORMAT_BUFFER",
    default=None,
)
ACTIVE_RUST_FILE_FORMAT_PATH: ContextVar[Callable[[Path | str], tuple[str, str] | None] | None] = ContextVar(
    "ACTIVE_RUST_FILE_FORMAT_PATH",
    default=None,
)
ACTIVE_RUST_MIMETYPE_DETECTOR: ContextVar[Callable[[bytes], tuple[str, str, list[str]] | None] | None] = (
    ContextVar(
        "ACTIVE_RUST_MIMETYPE_DETECTOR",
        default=None,
    )
)


def is_puremagic_installed() -> bool:
    """Return True when ``puremagic`` is importable on a supported Python runtime (>=3.12)."""
    try:
        ensure_puremagic_available()
    except (MissingClassifierDependencyError, UnsupportedClassifierRuntimeError):
        return False

    return True


def _add_extension_tags(tags: set[str], raw_ext: str) -> None:
    """Normalize ``raw_ext`` and insert both full and trailing dot-segment extension tags."""
    clean_ext = raw_ext.strip().lstrip(".").lower()
    if clean_ext:
        tags.add(clean_ext)
        if "." in clean_ext:
            tags.add(clean_ext.rsplit(".", 1)[-1])


def _build_file_format_outcome(
    tags: set[str],
    matched_sig: tuple[str, str] | None,
) -> ClassificationOutcome:
    """Convert an optional ``(mime_type, extension)`` match into a ``ClassificationOutcome``."""
    if matched_sig is None:
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    mime_type, ext = matched_sig
    lowered_mime = mime_type.strip().lower()
    tags.add("text" if lowered_mime.startswith("text/") else "binary")
    _add_extension_tags(tags, ext)
    tags.update(mime_tags_for_type(mime_type))
    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_type,
        shebang=None,
    )


def _match_file_format_context(
    ctx: ClassifierContext,
    path_hook: Callable[[Path | str], tuple[str, str] | None] | None,
    buf_hook: Callable[[bytes], tuple[str, str] | None] | None,
) -> tuple[str, str] | None:
    """Evaluate active native ``file-format`` path or synthetic-buffer hooks against ``ctx``."""
    if ctx.stat_result is not None and path_hook is not None:
        return path_hook(ctx.path)

    if buf_hook is not None:
        buf = ctx.read_header(_SYNTHETIC_BUFFER_BYTES)
        return buf_hook(buf) if buf else None

    return None


def classify_with_file_format(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``file-format``, optional ``puremagic``, or pass unmatched (#812)."""
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    if not (ctx.exists and ctx.is_file):
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    path_hook = ACTIVE_RUST_FILE_FORMAT_PATH.get()
    buf_hook = ACTIVE_RUST_FILE_FORMAT_BUFFER.get()
    if path_hook is None and buf_hook is None:
        return (
            classify_with_puremagic(ctx)
            if is_puremagic_installed()
            else ClassificationOutcome(matched=False, tags=frozenset(tags))
        )

    return _build_file_format_outcome(
        tags,
        _match_file_format_context(ctx, path_hook, buf_hook),
    )


def classify_state_with_file_format(state: InspectionState) -> ClassificationOutcome:
    """Classify mutable ``InspectionState`` via native ``file-format`` or ``puremagic`` fallback (#812)."""
    tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    if not (state.exists and state.is_file and state.follow_target):
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    path_hook = ACTIVE_RUST_FILE_FORMAT_PATH.get()
    if path_hook is None:
        return (
            classify_state_with_puremagic(state)
            if is_puremagic_installed()
            else ClassificationOutcome(matched=False, tags=frozenset(tags))
        )

    return _build_file_format_outcome(tags, path_hook(state.path))


def _build_mimetype_detector_outcome(
    tags: set[str],
    matched_sig: tuple[str, str, list[str]] | None,
) -> ClassificationOutcome:
    """Convert an optional ``(mime_type, ext, ancestors)`` match into a ``ClassificationOutcome``."""
    if matched_sig is None:
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    mime_type, ext, ancestors = matched_sig
    lowered_mime = mime_type.strip().lower()
    has_text_lineage = lowered_mime.startswith("text/") or any(
        ancestor.strip().lower().startswith("text/") for ancestor in ancestors
    )
    tags.add("text" if has_text_lineage else "binary")
    _add_extension_tags(tags, ext)
    tags.update(mime_tags_for_type(mime_type))
    for ancestor in ancestors:
        tags.update(mime_tags_for_type(ancestor))

    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_type,
        shebang=None,
    )


def classify_with_mimetype_detector(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``mimetype-detector``, optional ``puremagic``, or pass (#812)."""
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    if not (ctx.exists and ctx.is_file):
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    rust_hook = ACTIVE_RUST_MIMETYPE_DETECTOR.get()
    if rust_hook is None:
        return (
            classify_with_puremagic(ctx)
            if is_puremagic_installed()
            else ClassificationOutcome(matched=False, tags=frozenset(tags))
        )

    buffer = ctx.read_header(MIMETYPE_DETECTOR_HEADER_BYTES)
    matched_sig = rust_hook(buffer) if buffer else None
    return _build_mimetype_detector_outcome(tags, matched_sig)


def classify_state_with_mimetype_detector(
    state: InspectionState,
) -> ClassificationOutcome:
    """Classify mutable ``InspectionState`` via native ``mimetype-detector`` or ``puremagic`` (#812)."""
    tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    if not (state.exists and state.is_file and state.follow_target):
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    rust_hook = ACTIVE_RUST_MIMETYPE_DETECTOR.get()
    if rust_hook is None:
        return (
            classify_state_with_puremagic(state)
            if is_puremagic_installed()
            else ClassificationOutcome(matched=False, tags=frozenset(tags))
        )

    buffer = state.ensure_header(MIMETYPE_DETECTOR_HEADER_BYTES)
    fresh_tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    matched_sig = rust_hook(buffer) if buffer else None
    return _build_mimetype_detector_outcome(fresh_tags, matched_sig)
