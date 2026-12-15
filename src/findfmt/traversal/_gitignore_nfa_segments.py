"""Per-segment Thompson NFA compiler helpers for gitignore globs (#925)."""

from __future__ import annotations

import re

from findfmt.traversal._gitignore_nfa_eval import (
    _OP_CHAR,
    _OP_CLASS,
    _OP_NON_SLASH,
    _OP_SPLIT,
    _GiInst,
)

__all__: list[str] = []
_INST_NON_SLASH = _GiInst(_OP_NON_SLASH)


def _compile_icase_char(ch: str) -> re.Pattern[str]:
    """Compile an O(1) single-character case-insensitive matcher matching Python ``re.IGNORECASE``."""
    return re.compile(re.escape(ch), re.IGNORECASE)


def _compile_icase_class(body: str, *, negated: bool) -> re.Pattern[str]:
    """Compile an O(1) single-character bracket class matcher matching Python ``re.IGNORECASE``."""
    escaped = "".join(f"\\{c}" if c in "\\[]^" else c for c in body)
    prefix = "^" if negated else ""
    return re.compile(f"[{prefix}{escaped}]", re.IGNORECASE)


def _parse_bracket_ranges(body: str, seg: str) -> tuple[tuple[int, int], ...]:
    """Parse codepoint ranges inside ``[...]``, raising ``ValueError`` on reversed ranges."""
    k = 0
    ranges: list[tuple[int, int]] = []
    while k < len(body):
        lo_cp = ord(body[k])
        k += 1
        if k + 1 < len(body) and body[k] == "-":
            hi_cp = ord(body[k + 1])
            k += 2
            if lo_cp > hi_cp:
                raise ValueError(seg)

            ranges.append((lo_cp, hi_cp))
        else:
            ranges.append((lo_cp, lo_cp))

    return tuple(ranges)


def _try_parse_bracket(
    seg: str,
    start: int,
    next_rbracket: list[int | None],
    *,
    ignore_case: bool,
) -> tuple[_GiInst, int] | None:
    """Parse gitignore ``[...]`` character class, raising ``ValueError`` on reversed ranges."""
    j = start + 1
    negated = j < len(seg) and seg[j] in ("!", "^")
    if negated:
        j += 1

    body_start = j
    if j < len(seg) and seg[j] == "]":
        j += 1

    close_idx = next_rbracket[j] if j < len(next_rbracket) else None
    if close_idx is None:
        return None

    body = seg[body_start:close_idx]
    ranges = _parse_bracket_ranges(body, seg)
    icase_re = _compile_icase_class(body, negated=negated) if ignore_case else None
    return (
        _GiInst(_OP_CLASS, negated=negated, ranges=ranges, icase_re=icase_re),
        close_idx + 1,
    )


def _build_next_rbracket(seg: str) -> list[int | None]:
    """Precompute the next closing ``]`` index at or after each position in ``seg``."""
    n = len(seg)
    next_rbracket: list[int | None] = [None] * (n + 1)
    last_rb: int | None = None
    for idx in range(n - 1, -1, -1):
        if seg[idx] == "]":
            last_rb = idx

        next_rbracket[idx] = last_rb

    return next_rbracket


def _emit_gi_star(prog: list[_GiInst]) -> None:
    """Emit zero-or-more non-slash repetition instructions."""
    pc_split = len(prog)
    prog.append(_GiInst(_OP_SPLIT))
    pc_ns = len(prog)
    prog.append(_INST_NON_SLASH)
    pc_after = pc_ns + 2
    prog.append(_GiInst(_OP_SPLIT, pc_ns, pc_after))
    prog[pc_split] = _GiInst(_OP_SPLIT, pc_ns, pc_after)


def _emit_gi_char(prog: list[_GiInst], ch: str, *, ignore_case: bool) -> None:
    """Emit a literal character match instruction with optional case-insensitivity."""
    prog.append(
        _GiInst(
            _OP_CHAR,
            arg1=ord(ch),
            icase_re=_compile_icase_char(ch) if ignore_case else None,
        ),
    )


def emit_segment_glob(prog: list[_GiInst], seg: str, *, ignore_case: bool) -> None:
    """Emit Thompson NFA instructions for one gitignore path segment."""
    n = len(seg)
    next_rbracket = _build_next_rbracket(seg)
    k = 0
    while k < n:
        ch = seg[k]
        if ch == "\\":
            k += 1
            if k >= n:
                raise ValueError(seg)

            _emit_gi_char(prog, seg[k], ignore_case=ignore_case)
            k += 1
        elif ch == "*":
            while k + 1 < n and seg[k + 1] == "*":
                k += 1

            _emit_gi_star(prog)
            k += 1
        elif ch == "?":
            prog.append(_INST_NON_SLASH)
            k += 1
        elif ch == "[":
            parsed = _try_parse_bracket(seg, k, next_rbracket, ignore_case=ignore_case)
            if parsed is not None:
                inst, k = parsed
                prog.append(inst)
            else:
                prog.append(_GiInst(_OP_CHAR, arg1=ord("[")))
                k += 1
        else:
            _emit_gi_char(prog, ch, ignore_case=ignore_case)
            k += 1
