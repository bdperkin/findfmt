"""Pluggable classifier protocol, context, and structural tag helpers (#112)."""

from __future__ import annotations

import functools
import os
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = [
    "BUILTIN_CLASSIFIERS",
    "DEFAULT_CLASSIFIERS",
    "NATIVE_CLASSIFIERS",
    "ClassificationOutcome",
    "ClassifierBackend",
    "ClassifierContext",
    "CustomClassifier",
    "adjust_nt_tags",
    "finalize_custom_outcome",
    "mime_tags_for_type",
    "structural_file_tags",
]


class ClassifierBackend(StrEnum):
    """Built-in file classification engine identifiers."""

    FILETYPE = "filetype"
    FILE_FORMAT = "file_format"
    IDENTIFY = "identify"
    INFER = "infer"
    MAGIKA = "magika"
    MIMETYPES = "mimetypes"
    MIMETYPE_DETECTOR = "mimetype_detector"
    MIME_GUESS = "mime_guess"
    PUREMAGIC = "puremagic"
    TREE_MAGIC = "tree_magic"


BUILTIN_CLASSIFIERS: frozenset[str] = frozenset(member.value for member in ClassifierBackend)
NATIVE_CLASSIFIERS: frozenset[str] = frozenset(
    {
        ClassifierBackend.FILE_FORMAT.value,
        ClassifierBackend.IDENTIFY.value,
        ClassifierBackend.INFER.value,
        ClassifierBackend.MAGIKA.value,
        ClassifierBackend.MIMETYPES.value,
        ClassifierBackend.MIMETYPE_DETECTOR.value,
        ClassifierBackend.MIME_GUESS.value,
        ClassifierBackend.TREE_MAGIC.value,
    },
)
DEFAULT_CLASSIFIERS: tuple[str, ...] = (ClassifierBackend.IDENTIFY.value,)


@dataclass(frozen=True, slots=True)
class ClassifierContext:
    """Immutable metadata and lazy content handle passed to classifier backends.

    Attributes:
        path: Target filesystem path under inspection.
        str_path: String representation of ``path`` for extension and MIME matching.
        exists: Whether the path (or dereferenced symlink target) exists.
        is_file: Whether the effective entry is a regular file.
        is_dir: Whether the effective entry is a directory.
        is_symlink: Whether the entry itself is a symbolic link.
        is_executable: Whether executable permissions or ``PATHEXT`` apply.
        follow_symlinks: Whether symbolic links are being dereferenced.
        symlink_target: Destination string if ``is_symlink`` is True, else None.
        stat_result: Effective ``os.stat_result`` metadata when available.
        read_header: Lazy non-blocking header reader ``(max_bytes) -> bytes``.
    """

    path: Path
    str_path: str
    exists: bool
    is_file: bool
    is_dir: bool
    is_symlink: bool
    is_executable: bool
    follow_symlinks: bool
    symlink_target: str | None
    stat_result: os.stat_result | None
    read_header: Callable[[int], bytes]


@dataclass(frozen=True, slots=True)
class ClassificationOutcome:
    """Result returned by a single stage in the classifier priority chain.

    Attributes:
        matched: True when this backend resolved the file and short-circuits the chain.
        tags: Format, structural, and MIME tags contributed by this stage.
        mime_type: Detected MIME type (``type/subtype``) when resolved, else None.
        shebang: Extracted ``#!`` interpreter line when inspected, else None.
    """

    matched: bool = True
    tags: frozenset[str] = field(default_factory=frozenset)
    mime_type: str | None = None
    shebang: str | None = None


class CustomClassifier(Protocol):
    """Callable protocol for Tier 4 custom Python file classifiers (#112)."""

    def __call__(self, ctx: ClassifierContext, /) -> ClassificationOutcome | None:
        """Inspect ``ctx`` and return a ``ClassificationOutcome`` (or ``None`` to pass)."""


def adjust_nt_tags(tags: set[str], *, is_executable: bool) -> None:
    """Synchronize ``executable`` / ``non-executable`` tags on Windows platforms."""
    if os.name != "nt":
        return

    add_tag, discard_tag = (
        ("executable", "non-executable") if is_executable else ("non-executable", "executable")
    )
    tags.discard(discard_tag)
    tags.add(add_tag)


@functools.lru_cache(maxsize=512)
def _mime_tags_cached(mime_type: str) -> frozenset[str]:
    """Return cached lowercase MIME tags for a non-empty MIME string."""
    lowered = mime_type.strip().lower()
    if not lowered:
        return frozenset()

    return frozenset((f"mime:{lowered}", lowered.split("/", 1)[0]))


def mime_tags_for_type(mime_type: str | None) -> set[str]:
    """Return lowercase ``{'mime:<type>', '<media_type>'}`` for a MIME string, or an empty set."""
    if mime_type is None:
        return set()

    return set(_mime_tags_cached(mime_type))


def finalize_custom_outcome(
    base_tags: set[str],
    outcome: ClassificationOutcome,
) -> ClassificationOutcome:
    """Merge baseline structural and lowercase MIME tags into a Tier 4 custom outcome."""
    merged = base_tags | set(outcome.tags) | mime_tags_for_type(outcome.mime_type)
    return ClassificationOutcome(
        matched=outcome.matched,
        tags=frozenset(merged),
        mime_type=outcome.mime_type,
        shebang=outcome.shebang,
    )


def structural_file_tags(
    *,
    exists: bool,
    is_file: bool,
    is_symlink: bool,
    is_executable: bool,
) -> set[str]:
    """Compute baseline structural tags (``file``, ``executable``, ``symlink``) without content IO."""
    tags: set[str] = set()
    if exists and is_file:
        tags.add("file")
        tags.add("executable" if is_executable else "non-executable")

    if is_symlink:
        tags.add("symlink")

    adjust_nt_tags(tags, is_executable=is_executable)
    return tags
