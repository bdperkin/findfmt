"""Tag evaluation and early skipping utilities for directory traversal."""

from __future__ import annotations

import mimetypes
from typing import TYPE_CHECKING

import identify.identify as identify_engine
from identify.interpreters import INTERPRETERS as _IDENTIFY_INTERPRETERS

from findfmt.classifiers.protocol import DEFAULT_CLASSIFIERS

if TYPE_CHECKING:
    from findfmt.models import TraversalConfig

__all__ = ["GENERIC_TAGS", "INTERPRETER_TAGS", "can_skip_file_by_tags"]

INTERPRETER_TAGS: frozenset[str] = frozenset(tag for tags in _IDENTIFY_INTERPRETERS.values() for tag in tags)

GENERIC_TAGS: frozenset[str] = frozenset(
    {
        "binary",
        "directory",
        "executable",
        "file",
        "non-executable",
        "symlink",
        "text",
    },
)


def _mime_tags_for_filename(filename: str) -> tuple[str, str] | None:
    """Return ``(mime:<type>, <primary>)`` for ``filename``, or ``None`` if unknown."""
    mime_type, _ = mimetypes.guess_type(filename)
    if mime_type is None:
        return None

    return (f"mime:{mime_type}", mime_type.split("/", 1)[0])


def _is_prefilter_eligible(config: TraversalConfig) -> bool:
    """Return True when default identify-only tag prefiltering is safe to apply."""
    has_tags = bool(config.include_tags or config.exclude_tags)
    return has_tags and config.custom_classifier is None and config.classifiers == DEFAULT_CLASSIFIERS


def _can_skip_by_include_tags(
    filename: str,
    name_tags: frozenset[str] | set[str],
    config: TraversalConfig,
) -> bool:
    """Return True when ``config.include_tags`` cannot be satisfied for ``filename``."""
    if config.all_tags:
        missing = config.include_tags - name_tags - INTERPRETER_TAGS
        if not missing:
            return False

        mime_tags = _mime_tags_for_filename(filename)
        return mime_tags is None or not missing.issubset(mime_tags)

    if (config.include_tags & INTERPRETER_TAGS) or (config.include_tags & name_tags):
        return False

    mime_tags = _mime_tags_for_filename(filename)
    return mime_tags is None or not bool(config.include_tags & set(mime_tags))


def can_skip_file_by_tags(
    filename: str,
    config: TraversalConfig,
    *,
    is_executable: bool | None = None,
) -> bool:
    """Determine if a file can be rejected early based on tag criteria.

    Args:
        filename: Candidate basename to inspect.
        config: Active traversal configuration.
        is_executable: Deprecated compatibility hint (ignored because shebang
            interpreter extraction runs on all regular files regardless of `+x`).

    Returns:
        True when the candidate can be safely skipped before full classification.
    """
    del is_executable
    if not _is_prefilter_eligible(config):
        return False

    name_tags = identify_engine.tags_from_filename(filename)
    if config.exclude_tags and bool(name_tags & config.exclude_tags):
        return True

    if not config.include_tags or (config.include_tags & GENERIC_TAGS):
        return False

    return _can_skip_by_include_tags(filename, name_tags, config)
