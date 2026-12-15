"""Sparse linear-time NFA evaluator for long glob patterns (>256 steps, #925)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from findfmt.traversal._glob_nfa import _NfaInst, _StepSpec

__all__: list[str] = []
_OP_SPLIT = 0
_OP_MATCH = 2


def _sparse_closure(
    prog: tuple[_NfaInst, ...],
    starts: list[int],
) -> tuple[list[int], bool]:
    """Compute reachable Step PCs and Match reachability in O(|prog|) memory."""
    out: list[int] = []
    matched = False
    seen: set[int] = set()
    stack = list(starts)
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue

        seen.add(cur)
        inst = prog[cur]
        if inst.op == _OP_MATCH:
            matched = True
        elif inst.op == _OP_SPLIT:
            stack.append(inst.arg2)
            stack.append(inst.arg1)
        else:
            out.append(cur)

    return out, matched


def eval_sparse_nfa(
    prog: tuple[_NfaInst, ...],
    text: str,
    eval_step_fn: Callable[[_StepSpec, int], bool],
    *,
    prefix_only: bool,
    match_prefix_slash: bool,
) -> bool:
    """Evaluate a sparse Thompson NFA in O(|prog| * |text|) time and O(|prog|) memory."""
    active, matched = _sparse_closure(prog, [0])
    for ch in text:
        if match_prefix_slash and matched and ch == "/":
            return True

        if not active:
            return False

        cp = ord(ch)
        nxt = [pc + 1 for pc in active if eval_step_fn(prog[pc].step, cp)]
        active, matched = _sparse_closure(prog, nxt)
        if prefix_only and matched:
            return True

    return matched
