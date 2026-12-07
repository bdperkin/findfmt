"""Optional Rust ``tree_magic_mini`` FreeDesktop MIME hierarchy classifier (#813)."""

from __future__ import annotations

from contextvars import ContextVar
from typing import TYPE_CHECKING, Literal

from findfmt.classifiers.filetype_backend import FILETYPE_HEADER_BYTES
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "ACTIVE_RUST_TREE_MAGIC",
    "TREE_MAGIC_HEADER_BYTES",
    "TreeMagicStatusCode",
    "classify_with_tree_magic",
]

TreeMagicStatusCode = Literal["active", "missing_db", "not_compiled", "disabled"]

TREE_MAGIC_HEADER_BYTES: int = FILETYPE_HEADER_BYTES

ACTIVE_RUST_TREE_MAGIC: ContextVar[Callable[[bytes], tuple[str, list[str]] | None] | None] = ContextVar(
    "ACTIVE_RUST_TREE_MAGIC",
    default=None,
)


def classify_with_tree_magic(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``tree_magic_mini`` when active, or pass unmatched (#813).

    When the ``classifier-tree-magic`` Cargo feature is not compiled in, no host
    FreeDesktop ``shared-mime-info`` database is present, or native extensions
    are disabled (``FINDFMT_NO_EXTENSIONS=1``), standalone ``('tree_magic',)``
    chains are substituted with ``('identify',)`` by ``resolve_effective_chain``,
    while multi-stage chains pass unmatched (``matched=False``) with structural tags.
    """
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    rust_hook = ACTIVE_RUST_TREE_MAGIC.get()
    if rust_hook is None:
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    buffer = ctx.read_header(TREE_MAGIC_HEADER_BYTES) if (ctx.exists and ctx.is_file) else b""
    matched_sig = rust_hook(buffer) if buffer else None
    if matched_sig is None:
        return ClassificationOutcome(matched=False, tags=frozenset(tags))

    mime_type, ancestors = matched_sig
    lowered_mime = mime_type.strip().lower()
    has_text_lineage = lowered_mime.startswith("text/") or any(
        ancestor.strip().lower().startswith("text/") for ancestor in ancestors
    )
    tags.add("text" if has_text_lineage else "binary")
    tags.update(mime_tags_for_type(mime_type))
    for ancestor in ancestors:
        tags.update(mime_tags_for_type(ancestor))

    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_type,
        shebang=None,
    )
