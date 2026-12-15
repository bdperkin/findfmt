"""Internal validation and normalization helpers for ``findfmt.models`` (#948)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from findfmt.exceptions import (
    InvalidSortCriteriaError,
    UnsupportedFormatError,
    make_negative_bound_error,
)
from findfmt.formatters.base import OutputFormat

if TYPE_CHECKING:
    from collections.abc import Iterable

    from findfmt.models import SortKey

__all__: list[str] = []


def validate_non_negative(name: str, value: int | None) -> None:
    """Validate that an optional integer setting is non-negative."""
    if value is not None and value < 0:
        raise make_negative_bound_error(name, value)


def resolve_output_format(fmt_val: OutputFormat | str) -> OutputFormat:
    """Validate and resolve output format into an OutputFormat enum member."""
    try:
        return OutputFormat(str(fmt_val).strip().lower())
    except ValueError as err:
        valid = ", ".join(fmt.value for fmt in OutputFormat)
        raise UnsupportedFormatError(str(fmt_val), valid) from err


def resolve_model_sort_key(
    sort_val: SortKey | str,
    sort_key_cls: type[SortKey],
    aliases: dict[str, SortKey],
) -> SortKey:
    """Validate and coerce a ``SortKey`` enum or string criteria to ``SortKey``."""
    if isinstance(sort_val, sort_key_cls):
        return sort_val

    resolved = aliases.get(str(sort_val).strip().lower())
    if resolved is not None:
        return resolved

    raise InvalidSortCriteriaError(str(sort_val))


def normalize_tags(tags: Iterable[str]) -> frozenset[str]:
    """Normalize an iterable of tag strings into a lowercase frozenset."""
    return frozenset(str(tag).strip().lower() for tag in tags)


def normalize_root_paths(
    root_paths: Iterable[Path | str] | Path | str,
) -> tuple[Path, ...]:
    """Normalize root paths into an immutable tuple of ``Path`` objects."""
    if isinstance(root_paths, (Path, str)):
        return (Path(root_paths),)

    return tuple(Path(item) if isinstance(item, str) else item for item in root_paths)


def normalize_patterns(patterns: Iterable[str] | str) -> tuple[str, ...]:
    """Normalize glob patterns into an immutable tuple of strings."""
    if isinstance(patterns, str):
        return (patterns,)

    return tuple(patterns)
