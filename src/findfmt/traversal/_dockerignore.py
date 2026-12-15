"""Docker ``.dockerignore`` parser and Go ``filepath.Match`` + ``**`` matcher (#446)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from findfmt.ignore_sources import DOCKERIGNORE_SOURCE
from findfmt.traversal._bounded_read import (
    MAX_IGNORE_FILE_BYTES,
    read_regular_file_bounded,
)
from findfmt.traversal._glob_rules import (
    GlobRule,
    clean_posix_pattern,
    compile_cleaned_glob_rule,
    path_prefixes,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

__all__ = [
    "DockerignoreMatcher",
    "compile_dockerignore_lines",
    "load_dockerignore_file",
]


def _parse_dockerignore_line(raw_line: str) -> tuple[bool, str] | None:
    """Parse one ``.dockerignore`` line into ``(negated, cleaned_pattern)`` or ``None``."""
    stripped_eol = raw_line.rstrip("\r\n")
    if stripped_eol.startswith("#"):
        return None

    trimmed = stripped_eol.strip()
    if not trimmed:
        return None

    negated = trimmed.startswith("!")
    body = trimmed[1:].strip() if negated else trimmed
    cleaned = clean_posix_pattern(body)
    if cleaned is None:
        return None

    return negated, cleaned


def _compile_dockerignore_rule(raw_line: str) -> GlobRule | None:
    """Compile one ``.dockerignore`` line into a ``GlobRule`` or ``None``."""
    parsed = _parse_dockerignore_line(raw_line)
    if parsed is None:
        return None

    negated, cleaned = parsed
    return compile_cleaned_glob_rule(cleaned, negated=negated)


@dataclass(frozen=True, slots=True)
class DockerignoreMatcher:
    """``IgnoreMatcher`` implementing Docker's ``moby/patternmatcher`` semantics (#446)."""

    rules: tuple[GlobRule, ...]
    source_name: str = DOCKERIGNORE_SOURCE.name

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        """Evaluate ``rel_path`` against root ``.dockerignore`` rules (last match wins)."""
        cleaned = rel_path.strip("/")
        if not cleaned:
            return None

        prefixes = path_prefixes(cleaned)
        decision: bool | None = None
        last_match_idx = -1
        for idx, rule in enumerate(self.rules):
            if rule.matches_path_or_parent(prefixes):
                decision = not rule.negated
                last_match_idx = idx

        if decision is True and is_dir:
            dir_parts = tuple(cleaned.split("/"))
            for later_rule in self.rules[last_match_idx + 1 :]:
                if later_rule.negated and later_rule.can_match_descendant(dir_parts):
                    return False

        return decision


def compile_dockerignore_lines(
    lines: Iterable[str],
    *,
    source_name: str = DOCKERIGNORE_SOURCE.name,
) -> DockerignoreMatcher | None:
    """Compile an iterable of ``.dockerignore`` lines into a ``DockerignoreMatcher``."""
    compiled: list[GlobRule] = []
    for idx, raw_line in enumerate(lines):
        line = raw_line.removeprefix("\ufeff") if idx == 0 else raw_line
        rule = _compile_dockerignore_rule(line)
        if rule is not None:
            compiled.append(rule)

    return DockerignoreMatcher(rules=tuple(compiled), source_name=source_name) if compiled else None


def load_dockerignore_file(
    spec_file: Path,
    *,
    source_name: str = DOCKERIGNORE_SOURCE.name,
) -> DockerignoreMatcher | None:
    """Load and compile a bounded regular ``.dockerignore`` file into a ``DockerignoreMatcher``."""
    raw_bytes = read_regular_file_bounded(spec_file, max_bytes=MAX_IGNORE_FILE_BYTES)
    if raw_bytes is None:
        return None

    normalized = raw_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n").decode("utf-8", errors="replace")
    return compile_dockerignore_lines(
        normalized.split("\n"),
        source_name=source_name,
    )
