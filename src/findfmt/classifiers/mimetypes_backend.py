"""Zero-dependency pure-Python ``mimetypes`` extension and virtual classifier backend (#112)."""

from __future__ import annotations

import mimetypes
import os
from typing import TYPE_CHECKING

import identify.identify as identify_engine

from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    CustomClassifier,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.registry import get_custom_classifier, normalize_classifier_chain

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

mimetypes.init()

__all__ = ["classify_virtual_entry", "classify_with_mimetypes"]


def _empty_header(_max_bytes: int = 2048) -> bytes:
    """No-op header reader used for virtual/offline path classification."""
    return b""


def _offline_nt_executable(path: Path) -> bool:
    """Return True on Windows when ``path.name`` matches ``PATHEXT``."""
    if os.name != "nt":
        return False

    pathext = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC").split(";")
    return any(
        path.name.upper().endswith(
            ext.strip().upper() if ext.strip().startswith(".") else f".{ext.strip().upper()}",
        )
        for ext in pathext
        if ext.strip()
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


def _merge_virtual_custom(
    base_tags: set[str],
    outcome: ClassificationOutcome,
) -> ClassificationOutcome:
    """Merge baseline virtual structural and MIME tags into a Tier 4 custom outcome."""
    merged = base_tags | set(outcome.tags) | mime_tags_for_type(outcome.mime_type)
    return ClassificationOutcome(
        matched=outcome.matched,
        tags=frozenset(merged),
        mime_type=outcome.mime_type,
        shebang=outcome.shebang,
    )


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
        return ClassificationOutcome(matched=matched, tags=frozenset(tags), mime_type=mime_type)

    if stage == ClassifierBackend.MIMETYPES.value:
        return classify_with_mimetypes(ctx)

    hook = get_custom_classifier(stage)
    raw = hook(ctx) if hook is not None else None
    return _merge_virtual_custom(base_tags, raw) if raw is not None else ClassificationOutcome(matched=False)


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
            fin = _merge_virtual_custom(base_tags, custom_res)
            if fin.matched:
                return fin.tags, fin.mime_type, fin.shebang, is_executable

            unmatched_tags.update(fin.tags)

    for stage in chain:
        outcome = _eval_virtual_stage(stage, ctx, base_tags)
        if outcome.matched:
            return outcome.tags, outcome.mime_type, outcome.shebang, is_executable

        unmatched_tags.update(outcome.tags)

    return frozenset(unmatched_tags), None, None, is_executable
