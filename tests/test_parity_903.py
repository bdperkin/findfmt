"""Cross-backend parity regression tests for traversal, prune, glob, ignore, and sorting (#903)."""

from __future__ import annotations

import importlib
import os
from typing import TYPE_CHECKING

import pytest

from findfmt import _fallback, core
from findfmt.exceptions import TraversalError
from findfmt.models import FileInfo, TraversalConfig
from findfmt.traversal._glob_nfa import (
    _MATCH_INST,
    _OP_SPLIT,
    _compile_nfa_table,
    _NfaInst,
)
from tests.test_parity_assertions import assert_traversal_parity_with_ext

if TYPE_CHECKING:
    import types
    from pathlib import Path


def _maybe_rust_ext(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType | None:
    """Return compiled ``findfmt._rust_ext`` (activating it on ``core``) or ``None``."""
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ModuleNotFoundError:
        return None

    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    monkeypatch.setattr(core, "_RUST_EXT", rust_ext)
    return rust_ext


def _run_parity(
    config: TraversalConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> list[FileInfo]:
    """Run ``_fallback.find_files`` always, plus full Rust parity whenever ``_rust_ext`` is built."""
    rust_ext = _maybe_rust_ext(monkeypatch)
    if rust_ext is not None:
        return assert_traversal_parity_with_ext(config, rust_ext, monkeypatch)

    return list(_fallback.find_files(config))


def test_k1_dockerignore_and_npm_multistar_backtracking_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K1] Multi-** backtracking matches identically in .dockerignore and package.json files."""
    dock_root = tmp_path / "dock"
    (dock_root / "a" / "other" / "a" / "b").mkdir(parents=True)
    (dock_root / "a" / "other" / "a" / "b" / "file.txt").write_text(
        "hit\n",
        encoding="utf-8",
    )
    (dock_root / "x" / "y").mkdir(parents=True)
    (dock_root / "x" / "y" / "yz").write_text("hit2\n", encoding="utf-8")
    (dock_root / "keep.txt").write_text("keep\n", encoding="utf-8")
    (dock_root / ".dockerignore").write_text("**/a/b/**\nx**y*z\n", encoding="utf-8")
    dock_cfg = TraversalConfig(
        root_paths=(dock_root,),
        respect_gitignore=False,
        ignore_types=("docker",),
        include_hidden=False,
    )
    dock_items = _run_parity(dock_cfg, monkeypatch)
    assert [fi.relative_path.as_posix() for fi in dock_items] == ["keep.txt"]
    npm_root = tmp_path / "npm"
    (npm_root / "a" / "other" / "a" / "b").mkdir(parents=True)
    (npm_root / "a" / "other" / "a" / "b" / "file.txt").write_text(
        "hit\n",
        encoding="utf-8",
    )
    (npm_root / "x" / "y").mkdir(parents=True)
    (npm_root / "x" / "y" / "yz").write_text("hit2\n", encoding="utf-8")
    (npm_root / "skip.txt").write_text("skip\n", encoding="utf-8")
    (npm_root / "package.json").write_text(
        '{"name": "demo", "files": ["**/a/b/**", "x**y*z"]}\n',
        encoding="utf-8",
    )
    npm_cfg = TraversalConfig(
        root_paths=(npm_root,),
        respect_gitignore=False,
        ignore_types=("npm",),
    )
    npm_items = _run_parity(npm_cfg, monkeypatch)
    assert sorted(fi.relative_path.as_posix() for fi in npm_items) == [
        "a/other/a/b/file.txt",
        "package.json",
        "x/y/yz",
    ]
    diamond = _compile_nfa_table(
        [_NfaInst(_OP_SPLIT, 1, 2), _NfaInst(_OP_SPLIT, 2, 2), _MATCH_INST],
    )
    assert diamond.start_match is True


def test_k2_dirs_only_prune_match_dirs_inheritance_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K2] --dirs-only --prune --match-dirs -P 'a/*' inherits directory match into descendants."""
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "file.txt").write_text("content\n", encoding="utf-8")
    (tmp_path / "empty_dir").mkdir()
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=False,
        dirs_only=True,
        prune_empty=True,
        match_dirs=True,
        include_patterns=("a/*",),
    )
    items = _run_parity(cfg, monkeypatch)
    assert [fi.relative_path.as_posix() for fi in items] == ["a/b"]


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX symlinks required for symlink-cycle prune test",
)
def test_k3_symlink_cycle_prune_does_not_poison_memo_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K3] Symlink cycles during --prune do not poison memoized False for aliased directories."""
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "z_match").mkdir(parents=True)
    (tmp_path / "a" / "z_match" / "hit.py").write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "a" / "b" / "link_to_a").symlink_to(tmp_path / "a")
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "link_to_b").symlink_to(tmp_path / "a" / "b")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=False,
        follow_symlinks=True,
        dirs_only=True,
        prune_empty=True,
        include_tags=frozenset({"python"}),
    )
    items = _run_parity(cfg, monkeypatch)
    rels = [fi.relative_path.as_posix() for fi in items]
    assert "c" in rels
    assert "c/link_to_b" in rels
    # Depth-cutoff non-empty subdirs also mark parent incomplete without poisoning memo
    cfg_depth = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=False,
        follow_symlinks=True,
        dirs_only=True,
        prune_empty=True,
        max_depth=2,
        include_tags=frozenset({"python"}),
    )
    depth_items = _run_parity(cfg_depth, monkeypatch)
    assert [fi.relative_path.as_posix() for fi in depth_items] == []


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX filenames with embedded newline not valid on Windows",
)
def test_n1_gitignore_star_embedded_newline_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N1] .gitignore '*' and '**/*' match pathspec on filenames containing embedded newlines."""
    (tmp_path / "a\n").mkdir()
    (tmp_path / "a\n" / "b.txt").write_text("nl-dir\n", encoding="utf-8")
    (tmp_path / "\n").write_text("only-nl\n", encoding="utf-8")
    (tmp_path / "plain.txt").write_text("plain\n", encoding="utf-8")
    for pattern in ("*\n", "**/*\n"):
        (tmp_path / ".gitignore").write_text(pattern, encoding="utf-8")
        cfg = TraversalConfig(root_paths=(tmp_path,), respect_gitignore=True)
        items = _run_parity(cfg, monkeypatch)
        assert [fi.relative_path.as_posix() for fi in items] == ["\n"]


def test_n2_invalid_bracket_range_raises_invalid_pattern_error_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N2] Reversed bracket ranges like [z-a] raise InvalidPatternError on both backends."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    rust_ext = _maybe_rust_ext(monkeypatch)
    for bad_pattern in ("[z-a]", "*.py|[z-a]", "[z-a]|*.py"):
        configs = (
            TraversalConfig(
                root_paths=(tmp_path,),
                respect_gitignore=False,
                include_patterns=(bad_pattern,),
            ),
            TraversalConfig(
                root_paths=(tmp_path,),
                respect_gitignore=False,
                exclude_patterns=(bad_pattern,),
            ),
        )
        for cfg in configs:
            with pytest.raises(TraversalError, match="Invalid glob pattern") as py_exc:
                list(_fallback.find_files(cfg))

            assert isinstance(py_exc.value, ValueError)
            if rust_ext is not None:
                with pytest.raises(
                    TraversalError,
                    match="Invalid glob pattern",
                ) as rs_exc:
                    list(core.find_files(cfg))

                assert isinstance(rs_exc.value, ValueError)
