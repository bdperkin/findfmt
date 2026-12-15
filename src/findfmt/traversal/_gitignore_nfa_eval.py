"""Evaluation engine and ``PathSpec`` adapter for linear-time gitignore NFAs (#925)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pathspec

if TYPE_CHECKING:
    import os
    import re
    from collections.abc import Collection

__all__: list[str] = []
_OP_SPLIT = 0
_OP_ANY_NON_NL = 1
_OP_NON_SLASH = 2
_OP_CHAR = 3
_OP_CLASS = 4
_OP_END = 5
_OP_MATCH = 6
_KIND_ANY_DOT = 0
_KIND_CONTAINS_SLASH = 1
_KIND_NFA = 2
_NL_CP = ord("\n")
_SLASH_CP = ord("/")


@dataclass(frozen=True, slots=True)
class _GiInst:
    """Single instruction in a linear-time gitignore Thompson NFA."""

    op: int
    arg1: int = 0
    arg2: int = 0
    negated: bool = False
    ranges: tuple[tuple[int, int], ...] = ()
    icase_re: re.Pattern[str] | None = None


@dataclass(frozen=True, slots=True)
class _GiRule:
    """Compiled gitignore rule mirroring ``findfmt_rs::glob_nfa::CompiledRuleU32``."""

    negated: bool
    kind: int
    prog: tuple[_GiInst, ...] = ()


def _add_epsilon(
    prog: tuple[_GiInst, ...],
    start_pc: int,
    *,
    at_end: bool,
    out: list[int],
    visited: set[int],
) -> bool:
    """Expand epsilon transitions from ``start_pc``, returning True if ``_OP_MATCH`` is reached."""
    stack = [start_pc]
    n = len(prog)
    while stack:
        cur = stack.pop()
        if cur >= n or cur in visited:
            continue

        visited.add(cur)
        inst = prog[cur]
        op = inst.op
        if op == _OP_MATCH:
            return True

        if op == _OP_SPLIT:
            stack.append(inst.arg2)
            stack.append(inst.arg1)
        elif op == _OP_END:
            if at_end:
                stack.append(cur + 1)
        else:
            out.append(cur)

    return False


def _match_step(inst: _GiInst, ch: str, cp: int) -> bool:
    """Evaluate a single consuming NFA instruction against character ``ch`` (codepoint ``cp``)."""
    op = inst.op
    if op == _OP_ANY_NON_NL:
        return cp != _NL_CP

    if op == _OP_NON_SLASH:
        return cp != _SLASH_CP

    if inst.icase_re is not None:
        return inst.icase_re.fullmatch(ch) is not None

    if op == _OP_CHAR:
        return cp == inst.arg1

    return any(lo <= cp <= hi for lo, hi in inst.ranges) != inst.negated


def _is_at_end(text: str, pos: int, n: int) -> bool:
    """Return True when ``pos`` is at string end or immediately before a single trailing newline."""
    return pos == n or (pos + 1 == n and text[pos] == "\n")


def eval_gi_nfa(prog: tuple[_GiInst, ...], text: str) -> bool:
    """Evaluate compiled gitignore NFA in strict O(|prog| * |text|) time."""
    n = len(text)
    curr: list[int] = []
    if _add_epsilon(prog, 0, at_end=_is_at_end(text, 0, n), out=curr, visited=set()):
        return True

    for idx, ch in enumerate(text):
        if not curr:
            return False

        cp = ord(ch)
        next_at_end = _is_at_end(text, idx + 1, n)
        nxt: list[int] = []
        visited: set[int] = set()
        for pc in curr:
            if _match_step(prog[pc], ch, cp) and _add_epsilon(
                prog,
                pc + 1,
                at_end=next_at_end,
                out=nxt,
                visited=visited,
            ):
                return True

        curr = nxt

    return False


def check_gi_rules(
    rules: tuple[_GiRule, ...],
    file: str | os.PathLike[str],
    separators: Collection[str] | None = None,
) -> pathspec.util.CheckResult[Any]:
    """Return ``CheckResult`` evaluating ``rules`` in reverse precedence order."""
    norm = pathspec.util.normalize_file(file, separators=separators)
    for idx in range(len(rules) - 1, -1, -1):
        rule = rules[idx]
        kind = rule.kind
        if kind == _KIND_ANY_DOT:
            matched = any(ch != "\n" for ch in norm)
        elif kind == _KIND_CONTAINS_SLASH:
            matched = "/" in norm
        else:
            matched = eval_gi_nfa(rule.prog, norm)

        if matched:
            return pathspec.util.CheckResult(
                file=file,
                include=not rule.negated,
                index=idx,
            )

    return pathspec.util.CheckResult(file=file, include=None, index=None)
