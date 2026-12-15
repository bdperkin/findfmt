"""Linear-time bitmask Thompson NFA primitives and segment emitter for POSIX/Docker globs (#446, #903)."""

from __future__ import annotations

from dataclasses import dataclass

from findfmt.traversal._glob_nfa_sparse import eval_sparse_nfa

__all__: list[str] = []
_STEP_ANY = 0
_STEP_NON_SLASH = 1
_STEP_CHAR = 2
_STEP_CLASS = 3
_OP_SPLIT = 0
_OP_STEP = 1
_OP_MATCH = 2
_BITMASK_STEP_LIMIT = 256
_MAX_GLOB_SEGMENT_CHARS = 4096


@dataclass(frozen=True, slots=True)
class _StepSpec:
    """Single character-consuming transition in a Thompson NFA."""

    kind: int
    codepoint: int = 0
    negated: bool = False
    ranges: tuple[tuple[int, int], ...] = ()


_DEFAULT_STEP = _StepSpec(_STEP_ANY)


@dataclass(frozen=True, slots=True)
class _NfaInst:
    """Single instruction in a compiled linear-time Thompson NFA."""

    op: int
    arg1: int = 0
    arg2: int = 0
    step: _StepSpec = _DEFAULT_STEP


@dataclass(frozen=True, slots=True)
class _CompiledNfa:
    """Linear-time Thompson NFA using bitmask closures for small patterns and sparse sets for large."""

    start_mask: int
    start_match: bool
    steps: tuple[_StepSpec, ...]
    next_masks: tuple[int, ...]
    next_matches: tuple[bool, ...]
    sparse_prog: tuple[_NfaInst, ...] = ()


_STEP_ANY_INST = _NfaInst(_OP_STEP, step=_DEFAULT_STEP)
_STEP_NON_SLASH_INST = _NfaInst(_OP_STEP, step=_StepSpec(_STEP_NON_SLASH))
_SLASH_CP = ord("/")
_STEP_SLASH_INST = _NfaInst(_OP_STEP, step=_StepSpec(_STEP_CHAR, codepoint=_SLASH_CP))
_MATCH_INST = _NfaInst(_OP_MATCH)


def _epsilon_closure(
    prog: list[_NfaInst],
    start_pc: int,
    step_index: dict[int, int],
) -> tuple[int, bool]:
    """Compute bitmask of reachable Step indices and Match reachability from ``start_pc``."""
    mask = 0
    matched = False
    seen: set[int] = set()
    stack = [start_pc]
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
            mask |= 1 << step_index[cur]

    return mask, matched


def _compile_nfa_table(prog: list[_NfaInst]) -> _CompiledNfa:
    """Compile an instruction list into a bitmask NFA (<=256 steps) or O(M) sparse NFA."""
    step_index: dict[int, int] = {}
    steps: list[_StepSpec] = []
    for pc, inst in enumerate(prog):
        if inst.op == _OP_STEP:
            step_index[pc] = len(steps)
            steps.append(inst.step)

    if len(steps) > _BITMASK_STEP_LIMIT:
        return _CompiledNfa(
            start_mask=0,
            start_match=False,
            steps=(),
            next_masks=(),
            next_matches=(),
            sparse_prog=tuple(prog),
        )

    start_mask, start_match = _epsilon_closure(prog, 0, step_index)
    next_masks: list[int] = []
    next_matches: list[bool] = []
    for pc in step_index:
        nm, nmatch = _epsilon_closure(prog, pc + 1, step_index)
        next_masks.append(nm)
        next_matches.append(nmatch)

    return _CompiledNfa(
        start_mask=start_mask,
        start_match=start_match,
        steps=tuple(steps),
        next_masks=tuple(next_masks),
        next_matches=tuple(next_matches),
    )


def _eval_step(step: _StepSpec, cp: int) -> bool:
    """Evaluate a single character transition against Unicode codepoint ``cp``."""
    kind = step.kind
    if kind == _STEP_ANY:
        return True

    if kind == _STEP_NON_SLASH:
        return cp != _SLASH_CP

    if kind == _STEP_CHAR:
        return cp == step.codepoint

    return cp != _SLASH_CP and (any(lo <= cp <= hi for lo, hi in step.ranges) != step.negated)


def _advance_state(nfa: _CompiledNfa, state: int, cp: int) -> tuple[int, bool]:
    """Advance active bitmask ``state`` by one Unicode codepoint ``cp``."""
    steps = nfa.steps
    next_masks = nfa.next_masks
    next_matches = nfa.next_matches
    next_state = 0
    matched = False
    bits = state
    while bits:
        lsb = bits & -bits
        bits ^= lsb
        idx = lsb.bit_length() - 1
        if _eval_step(steps[idx], cp):
            next_state |= next_masks[idx]
            matched = matched or next_matches[idx]

    return next_state, matched


def _eval_nfa(
    nfa: _CompiledNfa,
    text: str,
    *,
    prefix_only: bool = False,
    match_prefix_slash: bool = False,
) -> bool:
    """Evaluate a compiled linear-time Thompson NFA over ``text``."""
    if nfa.sparse_prog:
        return eval_sparse_nfa(
            nfa.sparse_prog,
            text,
            _eval_step,
            prefix_only=prefix_only,
            match_prefix_slash=match_prefix_slash,
        )

    state = nfa.start_mask
    matched = nfa.start_match
    for ch in text:
        if match_prefix_slash and matched and ch == "/":
            return True

        if not state:
            return False

        state, matched = _advance_state(nfa, state, ord(ch))
        if prefix_only and matched:
            return True

    return matched


def _emit_repeat(prog: list[_NfaInst], step_inst: _NfaInst) -> None:
    """Emit zero-or-more repetition of ``step_inst``."""
    pc_split = len(prog)
    prog.append(_NfaInst(_OP_SPLIT))
    pc_atom = len(prog)
    prog.append(step_inst)
    pc_after = pc_atom + 2
    prog.append(_NfaInst(_OP_SPLIT, pc_atom, pc_after))
    prog[pc_split] = _NfaInst(_OP_SPLIT, pc_atom, pc_after)


def _emit_optional_prefix_slash(prog: list[_NfaInst]) -> None:
    """Emit optional ``(?:.*/)?`` prefix matching zero or more directory prefixes."""
    pc_split = len(prog)
    prog.append(_NfaInst(_OP_SPLIT))
    pc_body = len(prog)
    _emit_repeat(prog, _STEP_ANY_INST)
    prog.append(_STEP_SLASH_INST)
    pc_after = len(prog)
    prog[pc_split] = _NfaInst(_OP_SPLIT, pc_body, pc_after)


def _emit_middle_doublestar(prog: list[_NfaInst]) -> None:
    """Emit ``(?:/.*)?/`` bridging two path segments across zero or more directories."""
    pc_split = len(prog)
    prog.append(_NfaInst(_OP_SPLIT))
    pc_body = len(prog)
    prog.append(_STEP_SLASH_INST)
    _emit_repeat(prog, _STEP_ANY_INST)
    pc_after = len(prog)
    prog[pc_split] = _NfaInst(_OP_SPLIT, pc_body, pc_after)
    prog.append(_STEP_SLASH_INST)


def _read_class_char(segment: str, idx: int) -> tuple[int, int] | None:
    """Read a single (optionally backslash-escaped) codepoint inside ``[...]``."""
    if idx >= len(segment) or segment[idx] == "]":
        return None

    if segment[idx] == "\\":
        if idx + 1 >= len(segment):
            return None

        return ord(segment[idx + 1]), idx + 2

    return ord(segment[idx]), idx + 1


def _read_class_range(segment: str, idx: int) -> tuple[tuple[int, int], int] | None:
    """Read one character or ``lo-hi`` codepoint range inside ``[...]``."""
    first = _read_class_char(segment, idx)
    if first is None:
        return None

    lo, next_idx = first
    if next_idx < len(segment) and segment[next_idx] == "-":
        second = _read_class_char(segment, next_idx + 1)
        if second is None or second[0] < lo:
            return None

        hi, end_idx = second
        return (lo, hi), end_idx

    return (lo, lo), next_idx


def _parse_char_class(segment: str, start: int) -> tuple[_StepSpec, int] | None:
    """Parse a Go ``filepath.Match`` character class starting at ``segment[start] == '['``."""
    idx = start + 1
    negated = idx < len(segment) and segment[idx] == "^"
    if negated:
        idx += 1

    ranges: list[tuple[int, int]] = []
    while idx < len(segment) and segment[idx] != "]":
        item = _read_class_range(segment, idx)
        if item is None:
            return None

        rng, idx = item
        ranges.append(rng)

    if idx >= len(segment) or not ranges:
        return None

    return _StepSpec(_STEP_CLASS, negated=negated, ranges=tuple(ranges)), idx + 1


def _emit_star_run(prog: list[_NfaInst], segment: str, idx: int) -> int:
    """Emit ``*`` or collapsed ``**+`` wildcard run and return the next segment index."""
    length = len(segment)
    if idx + 1 < length and segment[idx + 1] == "*":
        while idx < length and segment[idx] == "*":
            idx += 1

        _emit_repeat(prog, _STEP_ANY_INST)
        return idx

    _emit_repeat(prog, _STEP_NON_SLASH_INST)
    return idx + 1


def _emit_segment_nfa(prog: list[_NfaInst], segment: str) -> bool:
    """Append Thompson NFA instructions for a single path segment; return False if invalid."""
    length = len(segment)
    if length > _MAX_GLOB_SEGMENT_CHARS:
        return False

    idx = 0
    while idx < length:
        ch = segment[idx]
        if ch == "*":
            idx = _emit_star_run(prog, segment, idx)
        elif ch == "?":
            prog.append(_STEP_NON_SLASH_INST)
            idx += 1
        elif ch == "\\":
            if idx + 1 >= length:
                return False

            prog.append(
                _NfaInst(
                    _OP_STEP,
                    step=_StepSpec(_STEP_CHAR, codepoint=ord(segment[idx + 1])),
                ),
            )
            idx += 2
        elif ch == "[":
            parsed = _parse_char_class(segment, idx)
            if parsed is None:
                return False

            spec, idx = parsed
            prog.append(_NfaInst(_OP_STEP, step=spec))
        else:
            prog.append(
                _NfaInst(_OP_STEP, step=_StepSpec(_STEP_CHAR, codepoint=ord(ch))),
            )
            idx += 1

    return True


def _compile_segment_exact(segment: str) -> _CompiledNfa | None:
    """Compile a single segment into a standalone bitmask NFA or ``None`` if invalid."""
    prog: list[_NfaInst] = []
    if not _emit_segment_nfa(prog, segment):
        return None

    prog.append(_MATCH_INST)
    return _compile_nfa_table(prog)
