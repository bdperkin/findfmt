"""Low-level ignore specification file parsing and source-aware matcher compilation (#444)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pathspec

from findfmt.ignore_sources import (
    GITIGNORE_SOURCE,
    IgnoreDialect,
    IgnoreMatcher,
    IgnoreSource,
    PathSpecMatcher,
    PathSpecType,
    wrap_source_matcher,
)
from findfmt.traversal._dockerignore import load_dockerignore_file

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "load_ignore_file_spec",
    "load_source_spec",
    "load_spec_file",
]


def _trim_gitignore_line(raw_line: str) -> str:
    r"""Trim gitignore pattern line preserving significant leading and escaped trailing spaces."""
    line = raw_line.rstrip("\r\n")
    while line.endswith(" "):
        num_slashes = 0
        idx = len(line) - 2
        while idx >= 0 and line[idx] == "\\":
            num_slashes += 1
            idx -= 1

        if num_slashes % 2 == 1:
            break

        line = line[:-1]

    return line


def load_spec_file(
    spec_file: Path,
    *,
    dialect: str = IgnoreDialect.GITIGNORE.value,
) -> PathSpecType | None:
    """Load and compile pathspec patterns from a specification file using ``dialect``."""
    try:
        if not spec_file.is_file():
            return None

        use_gitignore_trim = dialect == IgnoreDialect.GITIGNORE.value
        with spec_file.open("r", encoding="utf-8", errors="replace") as f:
            lines: list[str] = []
            for raw_line in f:
                line = _trim_gitignore_line(raw_line) if use_gitignore_trim else raw_line.rstrip("\r\n")
                if line.strip() and not line.startswith("#"):
                    lines.append(line)

            return pathspec.PathSpec.from_lines(dialect, lines) if lines else None
    except (OSError, ValueError, KeyError, re.error):
        return None


def load_ignore_file_spec(
    spec_file: Path,
    *,
    source: IgnoreSource = GITIGNORE_SOURCE,
) -> IgnoreMatcher | None:
    """Load and compile an ignore file using ``source``'s custom loader or pattern dialect."""
    if source.loader is not None:
        try:
            if not spec_file.is_file():
                return None
        except OSError:
            return None

        matcher = source.loader(spec_file)
        return wrap_source_matcher(matcher, source.name) if matcher is not None else None

    if source.dialect == IgnoreDialect.DOCKERIGNORE.value:
        return load_dockerignore_file(spec_file, source_name=source.name)

    compiled = load_spec_file(spec_file, dialect=source.dialect)
    return PathSpecMatcher(spec=compiled, source_name=source.name) if compiled is not None else None


def load_source_spec(source: IgnoreSource, directory: Path) -> IgnoreMatcher | None:
    """Load an ignore matcher for ``source`` from ``directory`` if its file exists."""
    return load_ignore_file_spec(directory / source.filename, source=source)
