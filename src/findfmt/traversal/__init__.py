"""Filesystem traversal, filtering, and ignore engine package for findfmt."""

from __future__ import annotations

from findfmt.exceptions import InvalidSortCriteriaError, TraversalError, UnsupportedIgnoreSourceError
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
