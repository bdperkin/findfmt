"""Pluggable IgnoreSource registry and configuration normalization (#444)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from findfmt.exceptions import ConfigurationError, UnsupportedIgnoreSourceError
from findfmt.ignore_sources import (
    CFIGNORE_SOURCE,
    DOCKERIGNORE_SOURCE,
    ESLINTIGNORE_SOURCE,
    GITIGNORE_SOURCE,
    HELMIGNORE_SOURCE,
    NPMIGNORE_SOURCE,
    PRETTIERIGNORE_SOURCE,
    STYLELINTIGNORE_SOURCE,
    TERRAFORMIGNORE_SOURCE,
    IgnoreSource,
    _normalize_source_name,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

__all__ = [
    "BUILTIN_IGNORE_SOURCES",
    "NATIVE_IGNORE_SOURCES",
    "clear_ignore_sources",
    "get_available_ignore_source_names",
    "get_ignore_source",
    "get_registered_ignore_sources",
    "has_python_only_ignore_sources",
    "normalize_ignore_files",
    "normalize_ignore_types",
    "register_ignore_source",
    "resolve_configured_ignore_sources",
    "unregister_ignore_source",
]
BUILTIN_IGNORE_SOURCES: dict[str, IgnoreSource] = {
    GITIGNORE_SOURCE.name: GITIGNORE_SOURCE,
    DOCKERIGNORE_SOURCE.name: DOCKERIGNORE_SOURCE,
    ESLINTIGNORE_SOURCE.name: ESLINTIGNORE_SOURCE,
    PRETTIERIGNORE_SOURCE.name: PRETTIERIGNORE_SOURCE,
    NPMIGNORE_SOURCE.name: NPMIGNORE_SOURCE,
    STYLELINTIGNORE_SOURCE.name: STYLELINTIGNORE_SOURCE,
    HELMIGNORE_SOURCE.name: HELMIGNORE_SOURCE,
    TERRAFORMIGNORE_SOURCE.name: TERRAFORMIGNORE_SOURCE,
    CFIGNORE_SOURCE.name: CFIGNORE_SOURCE,
}
NATIVE_IGNORE_SOURCES: frozenset[str] = frozenset(BUILTIN_IGNORE_SOURCES)
_CUSTOM_IGNORE_SOURCES: dict[str, IgnoreSource] = {}


def register_ignore_source(
    source: IgnoreSource,
    *,
    replace: bool = False,
) -> str:
    """Register a custom ``IgnoreSource`` by its normalized name.

    Args:
        source: Declarative ``IgnoreSource`` specification to register.
        replace: Whether to overwrite an existing custom source with the same name.

    Returns:
        Normalized lowercase ignore source name.

    Raises:
        TypeError: If ``source`` is not an ``IgnoreSource`` instance.
        ConfigurationError: If ``source.name`` collides with a built-in source or is already
            registered without ``replace=True``.
    """
    if not isinstance(source, IgnoreSource):
        msg = "source must be an IgnoreSource instance"
        raise TypeError(msg)

    if source.name in BUILTIN_IGNORE_SOURCES:
        msg = f"Cannot override built-in ignore source: {source.name!r}"
        raise ConfigurationError(msg)

    if source.name in _CUSTOM_IGNORE_SOURCES and not replace:
        msg = f"Ignore source {source.name!r} is already registered; pass replace=True to overwrite"
        raise ConfigurationError(msg)

    _CUSTOM_IGNORE_SOURCES[source.name] = source
    return source.name


def unregister_ignore_source(name: str) -> bool:
    """Remove a previously registered custom ``IgnoreSource`` by name.

    Built-in sources cannot be unregistered and return ``False``.

    Returns:
        ``True`` if a custom source was removed, ``False`` otherwise.
    """
    return _CUSTOM_IGNORE_SOURCES.pop(_normalize_source_name(name), None) is not None


def clear_ignore_sources() -> None:
    """Remove all registered custom ``IgnoreSource`` entries while preserving built-ins."""
    _CUSTOM_IGNORE_SOURCES.clear()


def get_ignore_source(name: str) -> IgnoreSource | None:
    """Look up a built-in or custom ``IgnoreSource`` by name, or return ``None``."""
    normalized = _normalize_source_name(name)
    if normalized in BUILTIN_IGNORE_SOURCES:
        return BUILTIN_IGNORE_SOURCES[normalized]

    return _CUSTOM_IGNORE_SOURCES.get(normalized)


def get_registered_ignore_sources() -> dict[str, IgnoreSource]:
    """Return a shallow copy of all built-in and custom registered ``IgnoreSource`` entries."""
    return {**BUILTIN_IGNORE_SOURCES, **_CUSTOM_IGNORE_SOURCES}


def get_available_ignore_source_names() -> tuple[str, ...]:
    """Return sorted identifiers of all built-in and registered custom ignore sources."""
    return tuple(sorted(set(BUILTIN_IGNORE_SOURCES) | set(_CUSTOM_IGNORE_SOURCES)))


def _iter_raw_source_tokens(
    ignore_types: Iterable[str] | str,
) -> tuple[list[str], bool]:
    """Expand a string or iterable of comma-separated ignore source names into tokens."""
    if isinstance(ignore_types, str):
        raw_items = [ignore_types]
        had_input = True
    else:
        raw_items = list(ignore_types)
        had_input = bool(raw_items)

    tokens: list[str] = []
    for item in raw_items:
        tokens.extend(_normalize_source_name(part) for part in str(item).split(",") if part.strip())

    return tokens, had_input


def normalize_ignore_types(
    ignore_types: Iterable[str] | str | None,
) -> tuple[str, ...]:
    """Validate, normalize, and deduplicate configured ignore source identifiers.

    Args:
        ignore_types: Optional source name, comma-separated string, or iterable of names.

    Returns:
        Ordered tuple of unique lowercase ignore source names (empty tuple when unset).

    Raises:
        UnsupportedIgnoreSourceError: When an empty string or unknown source name is supplied.
    """
    if ignore_types is None:
        return ()

    tokens, had_input = _iter_raw_source_tokens(ignore_types)
    if not had_input:
        return ()

    valid_names = get_available_ignore_source_names()
    valid_display = ", ".join(valid_names)
    if not tokens:
        raw_desc = ignore_types if isinstance(ignore_types, str) else ",".join(str(x) for x in ignore_types)
        raise UnsupportedIgnoreSourceError(raw_desc, valid_display)

    allowed = set(valid_names)
    deduped: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token not in allowed:
            raise UnsupportedIgnoreSourceError(token, valid_display)

        if token not in seen:
            seen.add(token)
            deduped.append(token)

    return tuple(deduped)


def normalize_ignore_files(
    ignore_files: Iterable[Path | str] | Path | str | None,
) -> tuple[Path, ...]:
    """Normalize configured external ignore file paths into a tuple of ``Path`` objects."""
    if ignore_files is None:
        return ()

    if isinstance(ignore_files, (Path, str)):
        return (Path(ignore_files),)

    return tuple(Path(item) for item in ignore_files)


def resolve_configured_ignore_sources(
    *,
    respect_gitignore: bool,
    ignore_types: Sequence[str] = (),
) -> tuple[IgnoreSource, ...]:
    """Resolve the ordered tuple of unique active ``IgnoreSource`` definitions for traversal."""
    sources: list[IgnoreSource] = []
    seen: set[str] = set()
    if respect_gitignore:
        sources.append(GITIGNORE_SOURCE)
        seen.add(GITIGNORE_SOURCE.name)

    for raw_name in ignore_types:
        normalized = _normalize_source_name(raw_name)
        if normalized in seen:
            continue

        source = get_ignore_source(normalized)
        if source is None:
            valid_display = ", ".join(get_available_ignore_source_names())
            raise UnsupportedIgnoreSourceError(raw_name, valid_display)

        sources.append(source)
        seen.add(normalized)

    return tuple(sources)


def has_python_only_ignore_sources(
    ignore_types: Sequence[str],
    ignore_files: Sequence[Path] = (),
    *,
    respect_gitignore: bool = True,
) -> bool:
    """Return True when active ignore configuration requires pure-Python fallback traversal.

    All built-in presets (``NATIVE_IGNORE_SOURCES``), explicit ``ignore_files``, and
    ``--no-ignore --ignore-type gitignore`` combinations execute natively in ``findfmt_rs``;
    only custom Python-registered ``IgnoreSource`` entries delegate to ``_fallback.py``.
    """
    _ = (ignore_files, respect_gitignore)
    return any(name not in NATIVE_IGNORE_SOURCES for name in ignore_types)
