"""Optional Rust ``infer`` magic-number classifier and pure-Python fallback (#811)."""

from __future__ import annotations

from contextvars import ContextVar
from typing import TYPE_CHECKING

from findfmt.classifiers.filetype_backend import (
    FILETYPE_HEADER_BYTES,
    classify_with_filetype,
    ensure_filetype_available,
)
from findfmt.classifiers.magic_rust_backends import (
    ACTIVE_RUST_FILE_FORMAT_BUFFER,
    ACTIVE_RUST_FILE_FORMAT_PATH,
    ACTIVE_RUST_MIMETYPE_DETECTOR,
    is_puremagic_installed,
)
from findfmt.classifiers.magika_backend import (
    ACTIVE_RUST_MAGIKA_BUFFER,
    ACTIVE_RUST_MAGIKA_PATH,
    is_python_magika_installed,
)
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.tree_magic_backend import ACTIVE_RUST_TREE_MAGIC
from findfmt.exceptions import MissingClassifierDependencyError

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "ACTIVE_RUST_INFER",
    "INFER_HEADER_BYTES",
    "classify_with_infer",
    "is_filetype_installed",
    "resolve_effective_chain",
]

INFER_HEADER_BYTES: int = FILETYPE_HEADER_BYTES

ACTIVE_RUST_INFER: ContextVar[Callable[[bytes], tuple[str, str] | None] | None] = ContextVar(
    "ACTIVE_RUST_INFER",
    default=None,
)


def is_filetype_installed() -> bool:
    """Return True when the optional pure-Python ``filetype`` extra is importable."""
    try:
        ensure_filetype_available()
    except MissingClassifierDependencyError:
        return False

    return True


def _is_file_format_degraded(*, offline: bool) -> bool:
    """Return True when standalone ``file_format`` has neither native hooks nor online ``puremagic``."""
    has_native = ACTIVE_RUST_FILE_FORMAT_PATH.get() is not None or (
        ACTIVE_RUST_FILE_FORMAT_BUFFER.get() is not None
    )
    return not has_native and (offline or not is_puremagic_installed())


def _is_mimetype_detector_degraded(*, offline: bool) -> bool:
    """Return True when standalone ``mimetype_detector`` has neither native hook nor ``puremagic``."""
    return ACTIVE_RUST_MIMETYPE_DETECTOR.get() is None and (offline or not is_puremagic_installed())


def _is_magika_degraded(*, offline: bool) -> bool:
    """Return True when standalone ``magika`` has neither native hooks nor online Python ``magika``."""
    has_native = ACTIVE_RUST_MAGIKA_PATH.get() is not None or ACTIVE_RUST_MAGIKA_BUFFER.get() is not None
    return not has_native and (offline or not is_python_magika_installed())


_STANDALONE_CHECKS: dict[str, Callable[..., bool]] = {
    "file_format": _is_file_format_degraded,
    "magika": _is_magika_degraded,
    "mimetype_detector": _is_mimetype_detector_degraded,
}


def _is_standalone_degraded(stage: str, *, offline: bool) -> bool:
    """Return True when a single-stage optional Rust ``stage`` should fall back to ``identify``."""
    if stage == "infer":
        return ACTIVE_RUST_INFER.get() is None and not is_filetype_installed()

    if stage == "tree_magic":
        return ACTIVE_RUST_TREE_MAGIC.get() is None

    checker = _STANDALONE_CHECKS.get(stage)
    return checker(offline=offline) if checker is not None else False


def resolve_effective_chain(
    chain: tuple[str, ...],
    *,
    offline: bool = False,
) -> tuple[str, ...]:
    """Substitute standalone unavailable optional Rust backends with ``('identify',)``."""
    if len(chain) == 1 and _is_standalone_degraded(chain[0], offline=offline):
        return ("identify",)

    return chain


def classify_with_infer(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``infer`` or ``filetype``, or pass unmatched (#811).

    When neither ``findfmt._rust_ext`` nor ``filetype`` is active, standalone
    ``('infer',)`` chains are substituted with ``('identify',)`` by
    :func:`resolve_effective_chain`, while multi-stage chains pass unmatched
    (``matched=False``) with structural tags.
    """
    rust_hook = ACTIVE_RUST_INFER.get()
    if rust_hook is None:
        if is_filetype_installed():
            return classify_with_filetype(ctx)

        tags = structural_file_tags(
            exists=ctx.exists,
            is_file=ctx.is_file,
            is_symlink=ctx.is_symlink,
            is_executable=ctx.is_executable,
        )
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    buffer = ctx.read_header(INFER_HEADER_BYTES) if (ctx.exists and ctx.is_file) else b""
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    matched_sig = rust_hook(buffer) if buffer else None
    if matched_sig is not None:
        mime_type, ext = matched_sig
        lowered_mime = mime_type.strip().lower()
        tags.add("text" if lowered_mime.startswith("text/") else "binary")
        clean_ext = ext.strip().lower()
        if clean_ext:
            tags.add(clean_ext)

        tags.update(mime_tags_for_type(mime_type))
        return ClassificationOutcome(
            matched=True,
            tags=frozenset(tags),
            mime_type=mime_type,
            shebang=None,
        )

    return ClassificationOutcome(matched=False, tags=frozenset(tags))
