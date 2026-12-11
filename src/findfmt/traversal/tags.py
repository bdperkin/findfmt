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


def _collect_possible_tags(
    filename: str,
    name_tags: frozenset[str] | set[str],
    *,
    allow_interpreters: bool,
) -> set[str]:
    """Collect possible tags from filename, MIME type, and interpreters."""
    mime_type, _ = mimetypes.guess_type(filename)
    mime_tags: set[str] = set()
    if mime_type is not None:
        mime_tags.add(f"mime:{mime_type}")
        mime_tags.add(mime_type.split("/", 1)[0])

    possible = set(name_tags) | mime_tags
    if allow_interpreters:
        possible.update(INTERPRETER_TAGS)

    return possible


def _is_prefilter_eligible(config: TraversalConfig) -> bool:
    """Return True when default identify-only tag prefiltering is safe to apply."""
    has_tags = bool(config.include_tags or config.exclude_tags)
    return has_tags and config.custom_classifier is None and config.classifiers == DEFAULT_CLASSIFIERS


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

    allow_interp = bool(config.include_tags & INTERPRETER_TAGS)
    possible_tags = _collect_possible_tags(filename, name_tags, allow_interpreters=allow_interp)

    if config.all_tags:
        return not config.include_tags.issubset(possible_tags)

    return not bool(config.include_tags & possible_tags)
