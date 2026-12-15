"""Pure-Python _fallback unit tests ensuring 100% coverage when built with HATCH_MATURIN_DISABLE=1 (#596)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from findfmt import _fallback
from findfmt.exceptions import (
    TraversalError,
    make_invalid_pattern_error,
    make_overflow_bound_error,
)
from findfmt.models import TraversalConfig
from findfmt.traversal._batch_dispatch import RUST_BATCH_CHUNK_SIZE
from findfmt.traversal.patterns import compile_pattern_spec

if TYPE_CHECKING:
    from pathlib import Path


def test_pure_python_exception_and_invalid_pattern_diagnostics() -> None:
    """Verify overflow bound and multi-line invalid glob pattern error helpers without _rust_ext."""
    overflow_err = make_overflow_bound_error("max_depth")
    assert isinstance(overflow_err, OverflowError)
    assert "max_depth" in str(overflow_err)
    pat_err = make_invalid_pattern_error("[z-a]")
    assert isinstance(pat_err, TraversalError)
    assert isinstance(pat_err, ValueError)
    assert "[z-a]" in str(pat_err)
    for bad_patterns in (("!", "*.py"), ("*.py", "!")):
        with pytest.raises(TraversalError, match="Invalid glob pattern"):
            compile_pattern_spec(bad_patterns)


def test_pure_python_bounded_chunk_streaming_and_depth_bounded_prune(
    tmp_path: Path,
) -> None:
    """Verify _fallback bounded chunking (>256 files) and depth-bounded --prune without _rust_ext."""
    chunk_dir = tmp_path / "chunked"
    chunk_dir.mkdir()
    total = RUST_BATCH_CHUNK_SIZE + 5
    for idx in range(total):
        (chunk_dir / f"f_{idx:04d}.py").write_text("x = 1\n", encoding="utf-8")

    chunk_items = list(_fallback.find_files(TraversalConfig(root_paths=(chunk_dir,))))
    assert len(chunk_items) == total
    base_prune = tmp_path / "prune_cross"
    (base_prune / "empty_branch" / "leaf").mkdir(parents=True)
    (base_prune / "match_branch" / "sub").mkdir(parents=True)
    (base_prune / "match_branch" / "sub" / "hit.txt").write_text(
        "ok\n",
        encoding="utf-8",
    )
    for depth_lim in (2, 3, None):
        prune_cfg = TraversalConfig(
            root_paths=(base_prune,),
            dirs_only=True,
            prune_empty=True,
            follow_symlinks=True,
            max_depth=depth_lim,
            match_dirs=True,
            include_patterns=("match_branch",),
        )
        found = [item.relative_path.as_posix() for item in _fallback.find_files(prune_cfg)]
        expected = [] if depth_lim == 2 else ["match_branch", "match_branch/sub"]
        assert found == expected
