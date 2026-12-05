"""Optional pure-Python ``filetype`` magic-number signature classifier backend (#113)."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Protocol, cast

from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.exceptions import MissingClassifierDependencyError

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "FILETYPE_HEADER_BYTES",
    "classify_with_filetype",
    "ensure_filetype_available",
]

FILETYPE_HEADER_BYTES = 8192


class _FiletypeMatch(Protocol):
    """Structural protocol for a matched ``filetype.Type`` signature record."""

    @property
    def extension(self) -> str:
        """Canonical file extension without a leading dot (e.g. ``'png'``)."""

    @property
    def mime(self) -> str:
        """Canonical MIME type string (``type/subtype``)."""


class _FiletypeModule(Protocol):
    """Structural protocol for the optional ``filetype`` Python package."""

    @property
    def guess(self) -> Callable[[bytes], _FiletypeMatch | None]:
        """Callable matching leading magic-number bytes or returning ``None``."""


def ensure_filetype_available() -> _FiletypeModule:
    """Import and return the optional ``filetype`` module, raising if missing.

    Returns:
        Loaded ``filetype`` module satisfying ``_FiletypeModule``.

    Raises:
        MissingClassifierDependencyError: When ``filetype`` is not installed or invalid.
    """
    try:
        module = importlib.import_module("filetype")
    except ImportError as exc:
        raise MissingClassifierDependencyError(
            ClassifierBackend.FILETYPE.value,
            package="filetype",
            extra="filetype",
        ) from exc

    if not callable(getattr(module, "guess", None)):
        raise MissingClassifierDependencyError(
            ClassifierBackend.FILETYPE.value,
            package="filetype",
            extra="filetype",
        )

    return cast("_FiletypeModule", module)


def classify_with_filetype(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via magic-number signatures from the non-blocking header buffer.

    Reads at most ``FILETYPE_HEADER_BYTES`` (8 KiB) through ``ctx.read_header`` when the
    entry is an existing regular file, avoiding redundant file opens and never blocking on
    FIFOs or named pipes. When ``filetype.guess(buffer)`` resolves a signature, returns
    ``matched=True`` with baseline structural tags, ``'binary'``, ``kind.extension``, and
    normalized ``mime:<type>`` / ``<media_type>`` tags; otherwise returns ``matched=False``
    so downstream priority-chain tiers can inspect the file.
    """
    filetype_mod = ensure_filetype_available()
    buffer = ctx.read_header(FILETYPE_HEADER_BYTES) if (ctx.exists and ctx.is_file) else b""
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    kind = filetype_mod.guess(buffer) if buffer else None
    if kind is not None:
        tags.add("binary")
        ext = kind.extension.strip().lower()
        if ext:
            tags.add(ext)

        tags.update(mime_tags_for_type(kind.mime))
        return ClassificationOutcome(
            matched=True,
            tags=frozenset(tags),
            mime_type=kind.mime,
            shebang=None,
        )

    return ClassificationOutcome(
        matched=False,
        tags=frozenset(tags),
        mime_type=None,
        shebang=None,
    )
