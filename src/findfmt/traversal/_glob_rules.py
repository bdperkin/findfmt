"""Shared root-anchored POSIX glob and ``**`` rule compiler for traversal dialects (#446, #111)."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

__all__ = [
    "GlobRule",
    "clean_posix_pattern",
    "compile_cleaned_glob_rule",
    "path_prefixes",
]

_CLASS_META_CHARS = frozenset({"\\", "]", "-", "^", "["})


def _escape_class_char(ch: str) -> str:
    """Escape regex character-class metacharacters."""
    return f"\\{ch}" if ch in _CLASS_META_CHARS else ch


def _read_class_char(segment: str, idx: int) -> tuple[str, int] | None:
    """Read a single (optionally backslash-escaped) character inside ``[...]``."""
    if idx >= len(segment) or segment[idx] == "]":
        return None

    if segment[idx] == "\\":
        if idx + 1 >= len(segment):
            return None

        return segment[idx + 1], idx + 2

    return segment[idx], idx + 1


def _read_class_item(segment: str, idx: int) -> tuple[str, int] | None:
    """Read one character or ``lo-hi`` range item inside ``[...]``."""
    first = _read_class_char(segment, idx)
    if first is None:
        return None

    lo, next_idx = first
    if next_idx < len(segment) and segment[next_idx] == "-":
        second = _read_class_char(segment, next_idx + 1)
        if second is None or ord(second[0]) < ord(lo):
            return None

        hi, end_idx = second
        return f"{_escape_class_char(lo)}-{_escape_class_char(hi)}", end_idx

    return _escape_class_char(lo), next_idx


def _compile_char_class(segment: str, start: int) -> tuple[str, int] | None:
    """Compile a Go ``filepath.Match`` character class starting at ``segment[start] == '['``."""
    idx = start + 1
    negated = idx < len(segment) and segment[idx] == "^"
    if negated:
        idx += 1

    parts: list[str] = []
    while idx < len(segment) and segment[idx] != "]":
        item = _read_class_item(segment, idx)
        if item is None:
            return None

        frag, idx = item
        parts.append(frag)

    if idx >= len(segment) or not parts:
        return None

    prefix = "^" if negated else ""
    return f"(?!/)[{prefix}{''.join(parts)}]", idx + 1


def _tokenize_segment(segment: str) -> list[tuple[str, str]] | None:
    """Tokenize a path segment into ``('star' | 'dstar' | 'atom', regex_fragment)`` items."""
    tokens: list[tuple[str, str]] = []
    idx = 0
    length = len(segment)
    while idx < length:
        ch = segment[idx]
        if ch == "*":
            if idx + 1 < length and segment[idx + 1] == "*":
                tokens.append(("dstar", ".*"))
                idx += 2
            else:
                tokens.append(("star", "[^/]*"))
                idx += 1
        elif ch == "?":
            tokens.append(("atom", "[^/]"))
            idx += 1
        elif ch == "\\":
            if idx + 1 >= length:
                return None

            tokens.append(("atom", re.escape(segment[idx + 1])))
            idx += 2
        elif ch == "[":
            parsed = _compile_char_class(segment, idx)
            if parsed is None:
                return None

            frag, idx = parsed
            tokens.append(("atom", frag))
        else:
            tokens.append(("atom", re.escape(ch)))
            idx += 1

    return tokens


def _group_segment_runs(tokens: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Merge adjacent atoms and collapse redundant consecutive wildcards into runs."""
    runs: list[tuple[str, str]] = []
    for kind, frag in tokens:
        if kind == "atom":
            if runs and runs[-1][0] == "atom":
                runs[-1] = ("atom", runs[-1][1] + frag)
            else:
                runs.append((kind, frag))
        elif runs and runs[-1][0] == "dstar":
            continue
        else:
            runs.append((kind, frag))

    return runs


def _compile_segment_regex(segment: str) -> str | None:
    """Compile a single non-``**`` segment with atomic wildcard groups to prevent backtracking."""
    tokens = _tokenize_segment(segment)
    if tokens is None:
        return None

    runs = _group_segment_runs(tokens)
    wildcard_indices = [i for i, (kind, _) in enumerate(runs) if kind != "atom"]
    last_wildcard = wildcard_indices[-1] if wildcard_indices else -1
    out: list[str] = []
    idx = 0
    while idx < len(runs):
        kind, frag = runs[idx]
        if kind != "atom" and idx < last_wildcard and idx + 1 < len(runs):
            lazy = ".*?" if kind == "dstar" else "[^/]*?"
            out.append(f"(?>{lazy}{runs[idx + 1][1]})")
            idx += 2
        else:
            out.append(frag)
            idx += 1

    return "".join(out)


def _collapse_doublestar_segments(segments: tuple[str, ...]) -> tuple[str, ...]:
    """Collapse adjacent standalone ``**`` path segments."""
    collapsed: list[str] = []
    for seg in segments:
        if seg == "**" and collapsed and collapsed[-1] == "**":
            continue

        collapsed.append(seg)

    return tuple(collapsed)


def _segment_regex_pieces(
    segments: tuple[str, ...],
    fragments: tuple[str, ...],
) -> tuple[list[str], list[bool]]:
    """Build per-segment regex chunks and track which segments represent multi-segment ``**``."""
    last_idx = len(segments) - 1
    pieces: list[str] = []
    is_dstar: list[bool] = []
    prev_consumed_slash = True
    for idx, (seg, frag) in enumerate(zip(segments, fragments, strict=True)):
        if seg == "**":
            if idx == 0:
                pieces.append("(?:.*/)?")
            elif idx == last_idx:
                pieces.append("/.*")
            else:
                pieces.append("(?:/.*)?/")

            is_dstar.append(True)
            prev_consumed_slash = True
            continue

        lead = "" if prev_consumed_slash else "/"
        if idx < last_idx and seg.endswith("**"):
            prefix_frag = _compile_segment_regex(seg[:-2])
            if prefix_frag is not None:
                pieces.append(f"{lead}{prefix_frag}(?:.*/)?")
                is_dstar.append(True)
                prev_consumed_slash = True
                continue

        pieces.append(f"{lead}{frag}")
        is_dstar.append(False)
        prev_consumed_slash = False

    return pieces, is_dstar


def _build_full_pattern_regex(
    segments: tuple[str, ...],
    fragments: tuple[str, ...],
) -> re.Pattern[str]:
    r"""Assemble a strict-anchored linear-time regex (``re.DOTALL`` + ``\Z``)."""
    if segments == ("**",):
        return re.compile("^.*\\Z", re.DOTALL)

    pieces, is_dstar = _segment_regex_pieces(segments, fragments)
    dstar_indices = [i for i, flag in enumerate(is_dstar) if flag]
    last_dstar = dstar_indices[-1] if dstar_indices else -1
    out: list[str] = ["^"]
    idx = 0
    while idx < len(pieces):
        if is_dstar[idx] and idx < last_dstar and idx + 1 < len(pieces):
            lazy_piece = pieces[idx].replace(".*", ".*?").replace(")?", ")??")
            out.append(f"(?>{lazy_piece}{pieces[idx + 1]})")
            idx += 2
        else:
            out.append(pieces[idx])
            idx += 1

    out.append("\\Z")
    return re.compile("".join(out), re.DOTALL)


def _build_segment_descendant_matcher(
    seg: str,
    frag: str,
) -> tuple[re.Pattern[str] | None, bool]:
    """Build ``(regex_or_none, crosses_slash)`` for checking directory descendant reachability."""
    if "**" not in seg:
        return re.compile(f"^{frag}\\Z", re.DOTALL), False

    prefix = seg.split("**", 1)[0]
    prefix_frag = _compile_segment_regex(prefix) if prefix else None
    return (re.compile(f"^{prefix_frag}", re.DOTALL), True) if prefix_frag is not None else (None, True)


@dataclass(frozen=True, slots=True)
class GlobRule:
    """Compiled single root-anchored glob rule with segment matchers for descendant pruning."""

    negated: bool
    regex: re.Pattern[str]
    segment_matchers: tuple[tuple[re.Pattern[str] | None, bool], ...]

    def matches_path_or_parent(self, prefixes: tuple[str, ...]) -> bool:
        """Return True if this rule matches the entry path or any parent directory prefix."""
        return any(self.regex.match(prefix) is not None for prefix in prefixes)

    def can_match_descendant(self, dir_parts: tuple[str, ...]) -> bool:
        """Return True if this rule could match a strict descendant of ``dir_parts``."""
        for part, (seg_matcher, crosses_slash) in zip(dir_parts, self.segment_matchers, strict=False):
            if seg_matcher is not None and seg_matcher.match(part) is None:
                return False

            if crosses_slash:
                return True

        return len(self.segment_matchers) > len(dir_parts)


def clean_posix_pattern(raw_pattern: str) -> str | None:
    """Normalize a pattern via POSIX path cleaning and leading-slash stripping."""
    if not raw_pattern:
        return None

    cleaned = posixpath.normpath(raw_pattern).lstrip("/")
    if not cleaned or cleaned == ".":
        return None

    return cleaned


def compile_cleaned_glob_rule(cleaned: str, *, negated: bool) -> GlobRule | None:
    """Compile a pre-cleaned POSIX pattern into a ``GlobRule`` or ``None``."""
    segments = _collapse_doublestar_segments(tuple(cleaned.split("/")))
    fragments: list[str] = []
    seg_matchers: list[tuple[re.Pattern[str] | None, bool]] = []
    for seg in segments:
        if seg == "**":
            fragments.append("")
            seg_matchers.append((None, True))
            continue

        frag = _compile_segment_regex(seg)
        if frag is None:
            return None

        fragments.append(frag)
        seg_matchers.append(_build_segment_descendant_matcher(seg, frag))

    return GlobRule(
        negated=negated,
        regex=_build_full_pattern_regex(segments, tuple(fragments)),
        segment_matchers=tuple(seg_matchers),
    )


def path_prefixes(rel_path: str) -> tuple[str, ...]:
    """Return all non-empty parent directory prefixes and ``rel_path`` itself."""
    parts = rel_path.split("/")
    return tuple("/".join(parts[:idx]) for idx in range(1, len(parts) + 1))
