"""Filesystem traversal, filtering, and ignore engine package for findfmt."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from findfmt.exceptions import (
        InvalidSortCriteriaError,
        TraversalError,
        UnsupportedIgnoreSourceError,
    )
    from findfmt.ignore_registry import (
        clear_ignore_sources,
        get_available_ignore_source_names,
        get_ignore_source,
        get_registered_ignore_sources,
        normalize_ignore_types,
        register_ignore_source,
        unregister_ignore_source,
    )
    from findfmt.ignore_sources import (
        GITIGNORE_SOURCE,
        IgnoreDialect,
        IgnoreFileLoader,
        IgnoreMatcher,
        IgnoreSource,
        PathSpecMatcher,
    )
    from findfmt.traversal.boundaries import matches_filter, should_skip_dir
    from findfmt.traversal.engine import find_files, traverse_directory
    from findfmt.traversal.ignore import (
        is_path_ignored,
        load_custom_gitignore_spec,
        load_git_exclude_spec,
        load_gitignore_spec,
        load_global_gitignore_spec,
        load_ignore_file_spec,
        load_source_spec,
    )
    from findfmt.traversal.patterns import PatternMatcher, create_pattern_matcher
    from findfmt.traversal.sorting import (
        natural_sort_key,
        resolve_sort_key,
        sort_directory_entries,
    )

_LAZY_ATTRS: dict[str, str] = {
    "GITIGNORE_SOURCE": "findfmt.ignore_sources",
    "IgnoreDialect": "findfmt.ignore_sources",
    "IgnoreFileLoader": "findfmt.ignore_sources",
    "IgnoreMatcher": "findfmt.ignore_sources",
    "IgnoreSource": "findfmt.ignore_sources",
    "InvalidSortCriteriaError": "findfmt.exceptions",
    "PathSpecMatcher": "findfmt.ignore_sources",
    "PatternMatcher": "findfmt.traversal.patterns",
    "TraversalError": "findfmt.exceptions",
    "UnsupportedIgnoreSourceError": "findfmt.exceptions",
    "clear_ignore_sources": "findfmt.ignore_registry",
    "create_pattern_matcher": "findfmt.traversal.patterns",
    "find_files": "findfmt.traversal.engine",
    "get_available_ignore_source_names": "findfmt.ignore_registry",
    "get_ignore_source": "findfmt.ignore_registry",
    "get_registered_ignore_sources": "findfmt.ignore_registry",
    "is_path_ignored": "findfmt.traversal.ignore",
    "load_custom_gitignore_spec": "findfmt.traversal.ignore",
    "load_git_exclude_spec": "findfmt.traversal.ignore",
    "load_gitignore_spec": "findfmt.traversal.ignore",
    "load_global_gitignore_spec": "findfmt.traversal.ignore",
    "load_ignore_file_spec": "findfmt.traversal.ignore",
    "load_source_spec": "findfmt.traversal.ignore",
    "matches_filter": "findfmt.traversal.boundaries",
    "natural_sort_key": "findfmt.traversal.sorting",
    "normalize_ignore_types": "findfmt.ignore_registry",
    "register_ignore_source": "findfmt.ignore_registry",
    "resolve_sort_key": "findfmt.traversal.sorting",
    "should_skip_dir": "findfmt.traversal.boundaries",
    "sort_directory_entries": "findfmt.traversal.sorting",
    "traverse_directory": "findfmt.traversal.engine",
    "unregister_ignore_source": "findfmt.ignore_registry",
}

__all__ = [
    "GITIGNORE_SOURCE",
    "IgnoreDialect",
    "IgnoreFileLoader",
    "IgnoreMatcher",
    "IgnoreSource",
    "InvalidSortCriteriaError",
    "PathSpecMatcher",
    "PatternMatcher",
    "TraversalError",
    "UnsupportedIgnoreSourceError",
    "clear_ignore_sources",
    "create_pattern_matcher",
    "find_files",
    "get_available_ignore_source_names",
    "get_ignore_source",
    "get_registered_ignore_sources",
    "is_path_ignored",
    "load_custom_gitignore_spec",
    "load_git_exclude_spec",
    "load_gitignore_spec",
    "load_global_gitignore_spec",
    "load_ignore_file_spec",
    "load_source_spec",
    "matches_filter",
    "natural_sort_key",
    "normalize_ignore_types",
    "register_ignore_source",
    "resolve_sort_key",
    "should_skip_dir",
    "sort_directory_entries",
    "traverse_directory",
    "unregister_ignore_source",
]


def __getattr__(name: str) -> object:
    """Lazily resolve public traversal symbols on demand."""
    mod_name = _LAZY_ATTRS.get(name)
    if mod_name is not None:
        value = getattr(importlib.import_module(mod_name), name)
        globals()[name] = value
        return value

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    """Return module attributes including lazily exported traversal symbols."""
    return sorted({*globals(), *__all__})
