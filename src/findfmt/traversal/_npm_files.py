"""npm ``package.json`` ``files`` allowlist parser and matcher (#111)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from findfmt.ignore_sources import NPMIGNORE_SOURCE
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
    "PackageJsonFilesMatcher",
    "compile_package_json_files",
    "load_package_json_files_spec",
]
_MAX_BRACE_EXPANSIONS = 64
_MAX_JSON_DEPTH = 64


class _JsonObjectPairs:
    """Preserves raw JSON object member pairs so depth checks inspect duplicate keys."""

    __slots__ = ("pairs",)

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        self.pairs = pairs


def _reject_json_constant(token: str) -> None:
    """Reject non-standard JSON constants (NaN, Infinity, -Infinity) for RFC 8259 parity."""
    msg = f"Invalid RFC 8259 JSON constant: {token}"
    raise ValueError(msg)


def _ignore_json_int(_raw: str) -> int:
    """Return a sentinel int without converting arbitrary-length digits (RFC 8259 parity)."""
    return 0


def _exceeds_json_depth(root: object, max_depth: int = _MAX_JSON_DEPTH) -> bool:
    """Return True if any nested JSON container or value exceeds ``max_depth``."""
    stack: list[tuple[object, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        if depth > max_depth:
            return True

        if isinstance(current, _JsonObjectPairs):
            next_depth = depth + 1
            stack.extend((val, next_depth) for _, val in current.pairs)
        elif isinstance(current, list):
            next_depth = depth + 1
            stack.extend((item, next_depth) for item in current)

    return False


def _is_always_included_root_file(filename: str) -> bool:
    """Return True for npm mandatory root files (package.json, README*, LICENSE*/LICENCE*)."""
    lower = filename.lower()
    if lower == "package.json":
        return True

    if lower == "readme" or lower.startswith("readme."):
        return True

    return lower in {"license", "licence"} or lower.startswith(("license.", "licence."))


def _normalize_relative_target(raw: object) -> str | None:
    """Normalize a package-relative ``main`` or ``bin`` path (rejecting parent escapes)."""
    if not isinstance(raw, str):
        return None

    cleaned = clean_posix_pattern(raw.strip())
    if cleaned is None or cleaned == ".." or cleaned.startswith("../"):
        return None

    return cleaned


def _collect_always_included_paths(
    main: object,
    bin_field: object,
) -> tuple[frozenset[str], frozenset[str]]:
    """Collect normalized ``main`` and ``bin`` targets plus their ancestor directories."""
    raw_targets: list[object] = [main]
    if isinstance(bin_field, str):
        raw_targets.append(bin_field)
    elif isinstance(bin_field, dict):
        raw_targets.extend(bin_field.values())

    targets: set[str] = set()
    ancestors: set[str] = set()
    for raw in raw_targets:
        cleaned = _normalize_relative_target(raw)
        if cleaned is None:
            continue

        targets.add(cleaned)
        parts = cleaned.split("/")
        ancestors.update("/".join(parts[:idx]) for idx in range(1, len(parts)))

    return frozenset(targets), frozenset(ancestors)


def _scan_brace_group(pattern: str, open_idx: int) -> tuple[int, list[str]] | None:
    """Scan a single ``{a,b}`` brace group starting at ``open_idx``."""
    length = len(pattern)
    depth = 1
    pos = open_idx + 1
    part_start = pos
    parts: list[str] = []
    while pos < length:
        ch = pattern[pos]
        if ch == "\\":
            pos += 2
            continue

        depth += (ch == "{") - (ch == "}")
        if depth == 0:
            parts.append(pattern[part_start:pos])
            return (pos + 1, parts) if len(parts) > 1 else None

        if ch == "," and depth == 1:
            parts.append(pattern[part_start:pos])
            part_start = pos + 1

        pos += 1

    return None


def _find_brace_group(pattern: str) -> tuple[int, int, list[str]] | None:
    """Find the first valid comma-separated ``{a,b}`` brace group in ``pattern``."""
    idx = 0
    length = len(pattern)
    while idx < length:
        if pattern[idx] == "\\":
            idx += 2
            continue

        if pattern[idx] == "{":
            scanned = _scan_brace_group(pattern, idx)
            if scanned is not None:
                end, parts = scanned
                return idx, end, parts

        idx += 1

    return None


def _expand_braces(pattern: str) -> list[str]:
    """Expand ``{a,b}`` brace groups in ``pattern`` up to ``_MAX_BRACE_EXPANSIONS`` variants."""
    queue = [pattern]
    expanded: list[str] = []
    while queue:
        current = queue.pop(0)
        group = _find_brace_group(current)
        if group is None:
            expanded.append(current)
            continue

        start, end, parts = group
        prefix, suffix = current[:start], current[end:]
        if len(expanded) + len(queue) + len(parts) > _MAX_BRACE_EXPANSIONS:
            return [pattern]

        queue.extend(f"{prefix}{part}{suffix}" for part in parts)

    return expanded


def _compile_files_entry(raw_entry: str) -> list[GlobRule]:
    """Compile one ``package.json`` ``files`` entry (supporting ``!``, ``.``/``./``, and ``{a,b}``)."""
    trimmed = raw_entry.strip()
    if not trimmed:
        return []

    negated = trimmed.startswith("!")
    body = trimmed[1:].strip() if negated else trimmed
    if not body:
        return []

    rules: list[GlobRule] = []
    for variant in _expand_braces(body):
        cleaned = clean_posix_pattern(variant)
        if cleaned is None:
            # Package-root entries like "." or "./" include everything recursively in npm
            cleaned = "**"

        rule = compile_cleaned_glob_rule(cleaned, negated=negated)
        if rule is not None:
            rules.append(rule)

    return rules


@dataclass(frozen=True, slots=True)
class PackageJsonFilesMatcher:
    """``IgnoreMatcher`` enforcing npm ``package.json`` ``files`` allowlist rules (#111)."""

    rules: tuple[GlobRule, ...]
    always_paths: frozenset[str] = frozenset()
    always_ancestors: frozenset[str] = frozenset()
    source_name: str = NPMIGNORE_SOURCE.name

    def _is_mandatory_or_entry(self, cleaned: str, *, is_dir: bool) -> bool:
        """Return True when ``cleaned`` is an always-included root file, ``main``, or ``bin`` path."""
        if "/" not in cleaned and not is_dir and _is_always_included_root_file(cleaned):
            return True

        return cleaned in self.always_paths or (is_dir and cleaned in self.always_ancestors)

    def _can_reach_allowed_descendant(self, cleaned: str, start_idx: int) -> bool:
        """Return True when a later positive rule can match a descendant of ``cleaned``."""
        dir_parts = tuple(cleaned.split("/"))
        return any(
            not later_rule.negated and later_rule.can_match_descendant(dir_parts)
            for later_rule in self.rules[start_idx:]
        )

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        """Return ``False`` when allowed by ``files``/mandatory rules, ``True`` when excluded."""
        cleaned = rel_path.strip("/")
        if not cleaned:
            return None

        if self._is_mandatory_or_entry(cleaned, is_dir=is_dir):
            return False

        prefixes = path_prefixes(cleaned)
        included = False
        last_match_idx = -1
        for idx, rule in enumerate(self.rules):
            if rule.matches_path_or_parent(prefixes):
                included = not rule.negated
                last_match_idx = idx

        return not (included or (is_dir and self._can_reach_allowed_descendant(cleaned, last_match_idx + 1)))


def compile_package_json_files(
    entries: Iterable[object],
    *,
    main: object = None,
    bin_field: object = None,
    source_name: str = NPMIGNORE_SOURCE.name,
) -> PackageJsonFilesMatcher:
    """Compile a ``package.json`` ``files`` array and optional ``main``/``bin`` fields into a matcher."""
    compiled: list[GlobRule] = []
    for item in entries:
        if isinstance(item, str):
            compiled.extend(_compile_files_entry(item))

    always_paths, always_ancestors = _collect_always_included_paths(main, bin_field)
    return PackageJsonFilesMatcher(
        rules=tuple(compiled),
        always_paths=always_paths,
        always_ancestors=always_ancestors,
        source_name=source_name,
    )


def load_package_json_files_spec(
    directory: Path,
    *,
    source_name: str = NPMIGNORE_SOURCE.name,
) -> PackageJsonFilesMatcher | None:
    """Load ``package.json`` from ``directory`` and compile its ``files`` allowlist if present."""
    pkg_file = directory / "package.json"
    raw_bytes = read_regular_file_bounded(pkg_file, max_bytes=MAX_IGNORE_FILE_BYTES)
    if raw_bytes is None:
        return None

    try:
        raw_text = raw_bytes.decode("utf-8")
        data = json.loads(
            raw_text,
            parse_constant=_reject_json_constant,
            parse_int=_ignore_json_int,
            object_pairs_hook=_JsonObjectPairs,
        )
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None

    if not isinstance(data, _JsonObjectPairs) or _exceeds_json_depth(data):
        return None

    root_map = dict(data.pairs)
    files_field = root_map.get("files")
    if not isinstance(files_field, list):
        return None

    bin_raw = root_map.get("bin")
    bin_field: object = dict(bin_raw.pairs) if isinstance(bin_raw, _JsonObjectPairs) else bin_raw
    return compile_package_json_files(
        files_field,
        main=root_map.get("main"),
        bin_field=bin_field,
        source_name=source_name,
    )
