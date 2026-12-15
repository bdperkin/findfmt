"""Zero-dependency pure-Python ``mimetypes`` extension and virtual classifier backend (#112)."""

from __future__ import annotations

import mimetypes
import os
from contextvars import ContextVar
from typing import TYPE_CHECKING

import identify.identify as identify_engine

from findfmt.classifiers.filetype_backend import classify_with_filetype
from findfmt.classifiers.infer_backend import (
    classify_with_infer,
    resolve_effective_chain,
)
from findfmt.classifiers.magic_rust_backends import (
    classify_with_file_format,
    classify_with_mimetype_detector,
)
from findfmt.classifiers.magika_backend import classify_with_magika
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    CustomClassifier,
    finalize_custom_outcome,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.puremagic_backend import classify_with_puremagic
from findfmt.classifiers.registry import (
    ensure_classifier_chain_available,
    get_custom_classifier,
    normalize_classifier_chain,
)
from findfmt.classifiers.tree_magic_backend import classify_with_tree_magic

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

__all__ = [
    "ACTIVE_RUST_MIME_GUESS",
    "classify_virtual_entry",
    "classify_with_mime_guess",
    "classify_with_mimetypes",
]
ACTIVE_RUST_MIME_GUESS: ContextVar[Callable[[str], str | None] | None] = ContextVar(
    "ACTIVE_RUST_MIME_GUESS",
    default=None,
)


def _empty_header(_max_bytes: int = 2048) -> bytes:
    """No-op header reader used for virtual/offline path classification."""
    return b""


def _offline_nt_executable(path: Path) -> bool:
    """Return True on Windows when ``path.name`` matches ``PATHEXT``."""
    if os.name != "nt":
        return False

    pathext = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC").split(
        ";",
    )
    return any(
        path.name.upper().endswith(
            (ext.strip().upper() if ext.strip().startswith(".") else f".{ext.strip().upper()}"),
        )
        for ext in pathext
        if ext.strip()
    )


def _build_mime_outcome(tags: set[str], mime_type: str | None) -> ClassificationOutcome:
    """Construct a matched or unmatched ``ClassificationOutcome`` from ``mime_type``."""
    if mime_type is not None:
        tags.update(mime_tags_for_type(mime_type))
        return ClassificationOutcome(
            matched=True,
            tags=frozenset(tags),
            mime_type=mime_type,
            shebang=None,
        )

    return ClassificationOutcome(
        matched=False,
        tags=frozenset(tags),
        mime_type=None,
        shebang=None,
    )


def classify_with_mimetypes(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` strictly from path extension via Python's stdlib ``mimetypes`` module.

    Performs zero file-content disk reads (never invoking ``ctx.read_header``). When
    ``mimetypes.guess_type`` resolves a MIME type, returns ``matched=True`` to short-circuit
    downstream priority-chain tiers; when ``None`` is returned (extensionless or unknown
    extensions), returns ``matched=False`` with baseline structural tags so subsequent
    tiers can inspect the file.
    """
    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    mime_type, _ = mimetypes.guess_type(ctx.str_path)
    return _build_mime_outcome(tags, mime_type)


def classify_with_mime_guess(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``mime_guess`` when active, falling back to ``mimetypes`` (#810)."""
    rust_hook = ACTIVE_RUST_MIME_GUESS.get()
    if rust_hook is None:
        return classify_with_mimetypes(ctx)

    tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    return _build_mime_outcome(tags, rust_hook(ctx.str_path))


_VIRTUAL_CTX_HANDLERS = {
    ClassifierBackend.MIMETYPES.value: classify_with_mimetypes,
    ClassifierBackend.MIME_GUESS.value: classify_with_mime_guess,
    ClassifierBackend.INFER.value: classify_with_infer,
    ClassifierBackend.FILE_FORMAT.value: classify_with_file_format,
    ClassifierBackend.MAGIKA.value: classify_with_magika,
    ClassifierBackend.MIMETYPE_DETECTOR.value: classify_with_mimetype_detector,
    ClassifierBackend.TREE_MAGIC.value: classify_with_tree_magic,
    ClassifierBackend.FILETYPE.value: classify_with_filetype,
    ClassifierBackend.PUREMAGIC.value: classify_with_puremagic,
}


def _eval_virtual_stage(
    stage: str,
    ctx: ClassifierContext,
    base_tags: set[str],
) -> ClassificationOutcome:
    """Evaluate a single priority-chain stage on a virtual/offline path context."""
    if stage == ClassifierBackend.IDENTIFY.value:
        mime_type, _ = mimetypes.guess_type(ctx.str_path)
        filename_tags = identify_engine.tags_from_filename(ctx.path.name)
        matched = bool(filename_tags or mime_type is not None)
        tags = set(filename_tags) | base_tags | mime_tags_for_type(mime_type)
        return ClassificationOutcome(
            matched=matched,
            tags=frozenset(tags),
            mime_type=mime_type,
        )

    ctx_handler = _VIRTUAL_CTX_HANDLERS.get(stage)
    if ctx_handler is not None:
        return ctx_handler(ctx)

    hook = get_custom_classifier(stage)
    raw = hook(ctx) if hook is not None else None
    return (
        finalize_custom_outcome(base_tags, raw) if raw is not None else ClassificationOutcome(matched=False)
    )


def classify_virtual_entry(
    path: Path,
    *,
    is_symlink: bool = False,
    symlink_target: str | None = None,
    classifiers: Sequence[str] | str | None = None,
    custom_classifier: CustomClassifier | None = None,
) -> tuple[frozenset[str], str | None, str | None, bool]:
    """Classify a virtual/offline path without filesystem I/O across the configured chain."""
    if custom_classifier is not None and not callable(custom_classifier):
        msg = "custom_classifier must be callable or None"
        raise TypeError(msg)

    chain = normalize_classifier_chain(classifiers)
    ensure_classifier_chain_available(chain)
    is_executable = _offline_nt_executable(path)
    base_tags = structural_file_tags(
        exists=False,
        is_file=False,
        is_symlink=is_symlink,
        is_executable=is_executable,
    )
    ctx = ClassifierContext(
        path=path,
        str_path=str(path),
        exists=False,
        is_file=False,
        is_dir=False,
        is_symlink=is_symlink,
        is_executable=is_executable,
        follow_symlinks=False,
        symlink_target=symlink_target,
        stat_result=None,
        read_header=_empty_header,
    )
    unmatched_tags = set(base_tags)
    if custom_classifier is not None:
        custom_res = custom_classifier(ctx)
        if custom_res is not None:
            fin = finalize_custom_outcome(base_tags, custom_res)
            if fin.matched:
                return fin.tags, fin.mime_type, fin.shebang, is_executable

            unmatched_tags.update(fin.tags)

    for stage in resolve_effective_chain(chain, offline=True):
        outcome = _eval_virtual_stage(stage, ctx, base_tags)
        if outcome.matched:
            return outcome.tags, outcome.mime_type, outcome.shebang, is_executable

        unmatched_tags.update(outcome.tags)

    return frozenset(unmatched_tags), None, None, is_executable
