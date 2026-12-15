"""Shared root-anchored POSIX glob and ``**`` rule compiler for traversal dialects (#446, #111)."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass

from findfmt.traversal._glob_nfa import (
    _MATCH_INST,
    _STEP_ANY_INST,
    _STEP_SLASH_INST,
    _compile_nfa_table,
    _compile_segment_exact,
    _CompiledNfa,
    _emit_middle_doublestar,
    _emit_optional_prefix_slash,
    _emit_repeat,
    _emit_segment_nfa,
    _eval_nfa,
    _NfaInst,
)

__all__ = [
    "GlobRule",
    "clean_posix_pattern",
    "compile_cleaned_glob_rule",
    "path_prefixes",
]


def _collapse_doublestar_segments(segments: tuple[str, ...]) -> tuple[str, ...]:
    """Collapse adjacent standalone ``**`` path segments."""
    collapsed: list[str] = []
    for seg in segments:
        if seg == "**" and collapsed and collapsed[-1] == "**":
            continue

        collapsed.append(seg)

    return tuple(collapsed)


def _build_segment_descendant(seg: str) -> tuple[_CompiledNfa | None, bool] | None:
    """Build ``(nfa_or_none, crosses_slash)`` for checking directory descendant reachability."""
    if seg == "**":
        return None, True

    exact = _compile_segment_exact(seg)
    if exact is None:
        return None

    if "**" not in seg:
        return exact, False

    prefix = seg.split("**", 1)[0]
    if not prefix:
        return None, True

    return _compile_segment_exact(prefix), True


def _emit_non_dstar_segment(
    prog: list[_NfaInst],
    seg: str,
    *,
    is_last: bool,
    prev_consumed_slash: bool,
) -> bool:
    """Emit NFA instructions for a non-standalone-``**`` segment; return ``consumed_slash``."""
    if not prev_consumed_slash:
        prog.append(_STEP_SLASH_INST)

    if not is_last and seg.endswith("**"):
        checkpoint = len(prog)
        if _emit_segment_nfa(prog, seg[:-2]):
            _emit_optional_prefix_slash(prog)
            return True

        del prog[checkpoint:]

    _emit_segment_nfa(prog, seg)
    return False


def _compile_full_nfa(segments: tuple[str, ...]) -> _CompiledNfa:
    """Assemble the full-path linear-time Thompson NFA from pre-validated segments."""
    prog: list[_NfaInst] = []
    if segments == ("**",):
        _emit_repeat(prog, _STEP_ANY_INST)
        prog.append(_MATCH_INST)
        return _compile_nfa_table(prog)

    last_idx = len(segments) - 1
    prev_consumed_slash = True
    for idx, seg in enumerate(segments):
        if seg == "**":
            if idx == 0:
                _emit_optional_prefix_slash(prog)
            elif idx == last_idx:
                prog.append(_STEP_SLASH_INST)
                _emit_repeat(prog, _STEP_ANY_INST)
            else:
                _emit_middle_doublestar(prog)

            prev_consumed_slash = True
        else:
            prev_consumed_slash = _emit_non_dstar_segment(
                prog,
                seg,
                is_last=(idx == last_idx),
                prev_consumed_slash=prev_consumed_slash,
            )

    prog.append(_MATCH_INST)
    return _compile_nfa_table(prog)


@dataclass(frozen=True, slots=True)
class GlobRule:
    """Compiled single root-anchored glob rule with segment matchers for descendant pruning."""

    negated: bool
    program: _CompiledNfa
    segment_matchers: tuple[tuple[_CompiledNfa | None, bool], ...]

    def matches_path_or_parent(self, prefixes: tuple[str, ...]) -> bool:
        """Return True if this rule matches the entry path or any parent directory prefix."""
        return _eval_nfa(self.program, prefixes[-1], match_prefix_slash=True)

    def can_match_descendant(self, dir_parts: tuple[str, ...]) -> bool:
        """Return True if this rule could match a strict descendant of ``dir_parts``."""
        for part, (seg_prog, crosses_slash) in zip(
            dir_parts,
            self.segment_matchers,
            strict=False,
        ):
            if seg_prog is not None and not _eval_nfa(
                seg_prog,
                part,
                prefix_only=crosses_slash,
            ):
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
    seg_matchers: list[tuple[_CompiledNfa | None, bool]] = []
    for seg in segments:
        desc = _build_segment_descendant(seg)
        if desc is None:
            return None

        seg_matchers.append(desc)

    return GlobRule(
        negated=negated,
        program=_compile_full_nfa(segments),
        segment_matchers=tuple(seg_matchers),
    )


def path_prefixes(rel_path: str) -> tuple[str, ...]:
    """Return all non-empty parent directory prefixes and ``rel_path`` itself."""
    parts = rel_path.split("/")
    return tuple("/".join(parts[:idx]) for idx in range(1, len(parts) + 1))
