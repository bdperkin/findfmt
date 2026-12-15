"""Security regression tests for bounded ignore reads and linear-time NFA matching (#925)."""

from __future__ import annotations

import os
import stat
import time
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from findfmt.models import SortKey, TraversalConfig
from findfmt.traversal._bounded_read import read_regular_file_bounded
from findfmt.traversal._dockerignore import compile_dockerignore_lines
from findfmt.traversal._gitignore_nfa import LinearGitignoreSpec, compile_gitignore_rule
from findfmt.traversal._gitignore_nfa_eval import _OP_MATCH, _GiInst, eval_gi_nfa
from findfmt.traversal._glob_nfa import _compile_segment_exact, _eval_nfa
from findfmt.traversal._glob_rules import compile_cleaned_glob_rule
from findfmt.traversal.patterns import compile_pattern_spec
from findfmt.traversal.sorting import _SortChunk, natural_sort_key
from tests.test_parity_assertions import assert_traversal_parity

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_bounded_read_rejects_oversized_growing_fifo_and_oserror(
    tmp_path: Path,
) -> None:
    """Verify read_regular_file_bounded handles size cap, concurrent growth, FIFOs, and OSError."""
    sample = tmp_path / "ignore.txt"
    sample.write_bytes(b"abcdefgh")
    assert read_regular_file_bounded(sample, max_bytes=16) == b"abcdefgh"
    assert read_regular_file_bounded(sample, max_bytes=4) is None
    # Simulate file growing concurrently past max_bytes after initial fstat check
    small_stat = os.stat_result((stat.S_IFREG | 0o644, 0, 0, 1, 0, 0, 2, 0, 0, 0))
    with (
        patch("os.fstat", return_value=small_stat),
        patch("os.read", return_value=b"0123456789"),
    ):
        assert read_regular_file_bounded(sample, max_bytes=4) is None
    # Simulate OSError during fstat/read after successful os.open
    with patch("os.fstat", side_effect=OSError("fstat boom")):
        assert read_regular_file_bounded(sample, max_bytes=16) is None

    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "ignore.fifo"
        os.mkfifo(fifo)
        assert read_regular_file_bounded(fifo, max_bytes=16) is None


def test_fifo_ignore_and_git_pointer_files_never_block_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FIFO .gitignore, .dockerignore, package.json, and .git never hang either backend."""
    if not hasattr(os, "mkfifo"):
        return

    isolated_home = tmp_path / "empty_home"
    isolated_home.mkdir()
    monkeypatch.setenv("HOME", str(isolated_home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(isolated_home / ".config"))
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    os.mkfifo(tmp_path / ".gitignore")
    os.mkfifo(tmp_path / ".dockerignore")
    os.mkfifo(tmp_path / "package.json")
    os.mkfifo(tmp_path / ".git")
    (tmp_path / "safe.py").write_text("x = 1\n", encoding="utf-8")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=True,
        ignore_types=("docker", "npm"),
    )
    items = assert_traversal_parity(cfg, monkeypatch)
    assert [it.relative_path.as_posix() for it in items] == ["safe.py"]


def test_sparse_nfa_handles_long_patterns_linearly_and_rejects_huge_segments() -> None:
    """Verify >256-step patterns switch to sparse O(M) NFA and >4096-char segments are rejected."""
    # >256 steps triggers _CompiledNfa.sparse_prog and eval_sparse_nfa
    long_literal = "a" * 280
    nfa_lit = _compile_segment_exact(long_literal)
    assert nfa_lit is not None
    assert nfa_lit.sparse_prog
    assert _eval_nfa(nfa_lit, long_literal)
    assert not _eval_nfa(nfa_lit, "a" * 279)
    assert not _eval_nfa(nfa_lit, "b" + "a" * 279)
    # Test prefix_only, match_prefix_slash, and overlapping splits (cur in seen) on sparse NFA
    long_rule = compile_cleaned_glob_rule(f"{'*a' * 150}/leaf", negated=False)
    assert long_rule is not None
    start = time.monotonic()
    assert long_rule.matches_path_or_parent((f"{'a' * 160}/leaf",))
    assert long_rule.matches_path_or_parent((f"{'a' * 160}/leaf/child",))
    assert not long_rule.matches_path_or_parent((f"{'a' * 160}z/leaf",))
    assert long_rule.can_match_descendant(("a" * 160,))
    assert time.monotonic() - start < 1.0
    # Sparse NFA with prefix_only hitting early match and match_prefix_slash hitting slash
    prefix_nfa = _compile_segment_exact("a" * 260)
    assert prefix_nfa is not None
    assert _eval_nfa(prefix_nfa, "a" * 260 + "/nested", match_prefix_slash=True)
    assert _eval_nfa(prefix_nfa, "a" * 260 + "tail", prefix_only=True)
    # Oversized segment (>4096 chars) is rejected cleanly
    assert _compile_segment_exact("x" * 4097) is None
    assert compile_dockerignore_lines(["x" * 4097]) is None


def test_linear_gitignore_nfa_redos_proof_and_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify LinearGitignoreSpec prevents catastrophic ReDoS and covers bracket/comment edges."""
    evil_pattern = "*a" * 25 + "b"
    evil_target = "a" * 80
    spec = LinearGitignoreSpec.from_gitignore_lines(
        ["", "# comment", evil_pattern, "[]a]", "[unclosed"],
    )
    start = time.monotonic()
    assert not spec.match_file(evil_target)
    assert spec.match_file("a" * 25 + "b")
    assert time.monotonic() - start < 0.5
    # Bracket edge cases: leading `]` inside class, unclosed `[`, ignore_case class, trailing escape
    assert spec.match_file("]")
    assert spec.match_file("a")
    assert spec.match_file("[unclosed")
    assert compile_gitignore_rule("   ") is None
    assert compile_gitignore_rule("# comment") is None
    icase_spec = LinearGitignoreSpec.from_gitignore_lines(
        ["[a-c].txt", "foo**bar", "**/*"],
        ignore_case=True,
    )
    assert icase_spec.match_file("B.TXT")
    assert icase_spec.match_file("fooxxxbar")
    assert icase_spec.match_file("any/file.txt")
    with pytest.raises(ValueError, match="foo"):
        compile_gitignore_rule("foo\\")
    # Epsilon-visited dedup & direct empty-match branch in eval_gi_nfa
    assert eval_gi_nfa((_GiInst(_OP_MATCH),), "")
    overlap_spec = LinearGitignoreSpec.from_gitignore_lines(["**/a/**/a/**"])
    assert overlap_spec.match_file("a/a/x")
    # Pattern -P / -I ReDoS parity across Rust and Python
    (tmp_path / ("a" * 60)).write_text("data\n", encoding="utf-8")
    (tmp_path / ("a" * 25 + "b")).write_text("hit\n", encoding="utf-8")
    pat_spec = compile_pattern_spec([evil_pattern])
    assert pat_spec is not None
    assert not pat_spec.match_file(evil_target)
    cfg = TraversalConfig(root_paths=(tmp_path,), include_patterns=(evil_pattern,))
    items = assert_traversal_parity(cfg, monkeypatch)
    assert [it.relative_path.as_posix() for it in items] == ["a" * 25 + "b"]


def test_version_sort_handles_5000_digit_and_unicode_decimal_filenames(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SortKey.VERSION handles 5000+ digit runs without ValueError and matches Rust."""
    huge_a = "9" * 5000
    huge_b = "1" + "0" * 5000
    huge_a_padded = "000" + huge_a
    assert _SortChunk(huge_a) == _SortChunk(huge_a_padded)
    assert _SortChunk(huge_a) < _SortChunk(huge_b)
    assert _SortChunk("\u0661\u0660") == _SortChunk("10")
    assert natural_sort_key(f"f_{huge_a}") < natural_sort_key(f"f_{huge_b}")
    # Cross-backend parity with long digit filenames on disk (within 255-byte POSIX name limit)
    (tmp_path / ("f_" + "9" * 200)).write_text("a\n", encoding="utf-8")
    (tmp_path / ("f_" + "1" + "0" * 200)).write_text("b\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,), sort_by=SortKey.VERSION)
    items = assert_traversal_parity(cfg, monkeypatch)
    assert [it.path.name for it in items] == ["f_" + "9" * 200, "f_" + "1" + "0" * 200]
