"""Linear-time Thompson NFA gitignore matcher eliminating pathspec ReDoS (#925)."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pathspec

from findfmt.traversal._gitignore_nfa_eval import (
    _KIND_ANY_DOT,
    _KIND_CONTAINS_SLASH,
    _KIND_NFA,
    _OP_ANY_NON_NL,
    _OP_CHAR,
    _OP_END,
    _OP_MATCH,
    _OP_SPLIT,
    _SLASH_CP,
    _GiInst,
    _GiRule,
    check_gi_rules,
)
from findfmt.traversal._gitignore_nfa_segments import _INST_NON_SLASH, emit_segment_glob

if TYPE_CHECKING:
    import os
    from collections.abc import Collection, Iterable, Sequence

__all__: list[str] = []
_INST_ANY_NON_NL = _GiInst(_OP_ANY_NON_NL)
_INST_SLASH = _GiInst(_OP_CHAR, arg1=_SLASH_CP)
_INST_END = _GiInst(_OP_END)
_INST_MATCH = _GiInst(_OP_MATCH)
_DIR_TRAILING_SEGS = 2


def _needs_leading_doublestar(segs: list[str]) -> bool:
    """Return True when a relative unanchored gitignore segment list needs a leading ``**``."""
    return segs[0] != "**" and (len(segs) == 1 or (len(segs) == _DIR_TRAILING_SEGS and segs[1] == ""))


def _normalize_gitignore_segments(
    pattern_str: str,
    raw_line: str,
) -> tuple[list[str], bool]:
    """Normalize slash-separated gitignore segments matching ``findfmt_rs::glob_nfa``."""
    segs = pattern_str.split("/")
    is_dir_pattern = segs[-1] == "" and pattern_str != "/"
    if segs[0] == "":
        segs.pop(0)
    elif _needs_leading_doublestar(segs):
        segs.insert(0, "**")

    if not segs:
        raise ValueError(raw_line)

    if segs[-1] == "":
        segs[-1] = "**"

    deduped = [s for i, s in enumerate(segs) if not (i > 0 and s == "**" and segs[i - 1] == "**")]
    return deduped, is_dir_pattern


def _emit_double_star(prog: list[_GiInst], idx: int, end: int) -> bool:
    """Emit ``**`` wildcard segment, returning updated ``need_slash`` flag."""
    if idx == 0:
        pc_split = len(prog)
        prog.append(_GiInst(_OP_SPLIT))
        pc_dot = len(prog)
        prog.append(_INST_ANY_NON_NL)
        pc_loop = len(prog)
        prog.append(_GiInst(_OP_SPLIT, pc_dot, pc_loop + 1))
        prog.append(_INST_SLASH)
        prog[pc_split] = _GiInst(_OP_SPLIT, pc_dot, len(prog))
        return False

    if idx < end:
        pc_split = len(prog)
        prog.append(_GiInst(_OP_SPLIT))
        pc_slash = len(prog)
        prog.append(_INST_SLASH)
        pc_dot = len(prog)
        prog.append(_INST_ANY_NON_NL)
        pc_loop = len(prog)
        prog.append(_GiInst(_OP_SPLIT, pc_dot, pc_loop + 1))
        prog[pc_split] = _GiInst(_OP_SPLIT, pc_slash, len(prog))
        return True

    prog.append(_INST_SLASH)
    return False


def _emit_terminal_suffix(prog: list[_GiInst], seg: str) -> None:
    """Emit terminal boundary allowing match at string end or directory slash."""
    pc_split = len(prog)
    prog.append(_GiInst(_OP_SPLIT))
    pc_slash = len(prog)
    prog.append(_INST_SLASH)
    if seg == "*":
        pc_end = len(prog)
        prog.append(_INST_END)
        prog[pc_split] = _GiInst(_OP_SPLIT, pc_slash, pc_end)
    else:
        pc_jump = len(prog)
        prog.append(_GiInst(_OP_SPLIT))
        pc_end = len(prog)
        prog.append(_INST_END)
        pc_match = len(prog)
        prog[pc_split] = _GiInst(_OP_SPLIT, pc_slash, pc_end)
        prog[pc_jump] = _GiInst(_OP_SPLIT, pc_match, pc_match)


def _compile_segments_nfa(segs: list[str], *, ignore_case: bool) -> tuple[_GiInst, ...]:
    """Emit full Thompson NFA instruction sequence for normalized gitignore ``segs``."""
    prog: list[_GiInst] = []
    need_slash = False
    end = len(segs) - 1
    for idx, seg in enumerate(segs):
        if seg == "**":
            need_slash = _emit_double_star(prog, idx, end)
            continue

        if need_slash:
            prog.append(_INST_SLASH)

        if seg == "*":
            pc_ns = len(prog)
            prog.append(_INST_NON_SLASH)
            prog.append(_GiInst(_OP_SPLIT, pc_ns, pc_ns + 2))
        else:
            emit_segment_glob(prog, seg, ignore_case=ignore_case)

        if idx == end:
            _emit_terminal_suffix(prog, seg)

        need_slash = True

    prog.append(_INST_MATCH)
    return tuple(prog)


def compile_gitignore_rule(
    raw_line: str,
    *,
    ignore_case: bool = False,
) -> _GiRule | None:
    """Compile a single gitignore line into a linear-time rule, or ``None`` if blank/comment."""
    trimmed = raw_line if raw_line.endswith("\\ ") else raw_line.rstrip()
    if not trimmed or trimmed.startswith("#"):
        return None

    negated = trimmed.startswith("!")
    pattern_str = trimmed[1:] if negated else trimmed
    segs, is_dir_pattern = _normalize_gitignore_segments(pattern_str, raw_line)
    if segs == ["**"]:
        return _GiRule(
            negated=negated,
            kind=_KIND_CONTAINS_SLASH if is_dir_pattern else _KIND_ANY_DOT,
        )

    if segs == ["**", "*"]:
        return _GiRule(negated=negated, kind=_KIND_ANY_DOT)

    if segs == ["**", "*", "**"]:
        return _GiRule(negated=negated, kind=_KIND_CONTAINS_SLASH)

    return _GiRule(
        negated=negated,
        kind=_KIND_NFA,
        prog=_compile_segments_nfa(segs, ignore_case=ignore_case),
    )


if TYPE_CHECKING:
    _PathSpecBase = pathspec.PathSpec[Any]
else:
    _PathSpecBase = pathspec.PathSpec


class LinearGitignoreSpec(_PathSpecBase):
    """ReDoS-proof ``PathSpec`` subclass evaluating gitignore rules via Thompson NFA."""

    def __init__(self, rules: Sequence[_GiRule]) -> None:
        super().__init__([])
        self._rules: tuple[_GiRule, ...] = tuple(rules)

    @classmethod
    def from_gitignore_lines(
        cls,
        lines: Iterable[str],
        *,
        ignore_case: bool = False,
    ) -> LinearGitignoreSpec:
        """Compile gitignore lines into a linear-time ``LinearGitignoreSpec``."""
        compiled: list[_GiRule] = []
        for line in lines:
            rule = compile_gitignore_rule(line, ignore_case=ignore_case)
            if rule is not None:
                compiled.append(rule)

        return cls(compiled)

    @override
    def check_file(
        self,
        file: str | os.PathLike[str],
        separators: Collection[str] | None = None,
    ) -> pathspec.util.CheckResult[Any]:
        """Return ``CheckResult`` with tri-state ``include`` (True/False/None) and matching rule index."""
        return check_gi_rules(self._rules, file, separators=separators)

    @override
    def match_file(
        self,
        file: str | os.PathLike[str],
        separators: Collection[str] | None = None,
    ) -> bool:
        """Return True if normalized ``file`` matches the compiled gitignore rules."""
        return bool(self.check_file(file, separators=separators).include)
