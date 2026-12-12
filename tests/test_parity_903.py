"""Cross-backend parity regression tests for traversal, prune, glob, ignore, and sorting (#903)."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from findfmt import _fallback, core
from findfmt.exceptions import TraversalError
from findfmt.models import FileInfo, SortKey, TraversalConfig
from findfmt.traversal._glob_nfa import _MATCH_INST, _OP_SPLIT, _compile_nfa_table, _NfaInst
from findfmt.traversal._npm_files import load_package_json_files_spec
from tests.test_parity_assertions import assert_traversal_parity_with_ext

if TYPE_CHECKING:
    import types


def _maybe_rust_ext(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType | None:
    """Return compiled ``findfmt._rust_ext`` (activating it on ``core``) or ``None``."""
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ModuleNotFoundError:
        return None

    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    monkeypatch.setattr(core, "_RUST_EXT", rust_ext)
    return rust_ext


def _run_parity(config: TraversalConfig, monkeypatch: pytest.MonkeyPatch) -> list[FileInfo]:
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
    (dock_root / "a" / "other" / "a" / "b" / "file.txt").write_text("hit\n", encoding="utf-8")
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
    (npm_root / "a" / "other" / "a" / "b" / "file.txt").write_text("hit\n", encoding="utf-8")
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
    diamond = _compile_nfa_table([_NfaInst(_OP_SPLIT, 1, 2), _NfaInst(_OP_SPLIT, 2, 2), _MATCH_INST])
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


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks required for symlink-cycle prune test")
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


@pytest.mark.skipif(os.name == "nt", reason="POSIX filenames with embedded newline not valid on Windows")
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
            TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False, include_patterns=(bad_pattern,)),
            TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False, exclude_patterns=(bad_pattern,)),
        )
        for cfg in configs:
            with pytest.raises(TraversalError, match="Invalid glob pattern") as py_exc:
                list(_fallback.find_files(cfg))

            assert isinstance(py_exc.value, ValueError)

            if rust_ext is not None:
                with pytest.raises(TraversalError, match="Invalid glob pattern") as rs_exc:
                    list(core.find_files(cfg))

                assert isinstance(rs_exc.value, ValueError)


def test_n3_relative_prefix_outside_cwd_anchored_patterns_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N3] Anchored -P/-I patterns match identically when relative_prefix=True outside CWD."""
    cwd_dir = tmp_path / "cwd"
    target_dir = tmp_path / "outside"
    cwd_dir.mkdir()
    target_dir.mkdir()
    (target_dir / "keep.py").write_text("print(1)\n", encoding="utf-8")
    (target_dir / "drop.py").write_text("print(2)\n", encoding="utf-8")
    monkeypatch.chdir(cwd_dir)

    abs_keep = (target_dir / "keep.py").resolve().as_posix()
    abs_drop = (target_dir / "drop.py").resolve().as_posix()
    anchored_inc = f"/{abs_keep.lstrip('/')}"
    anchored_exc = f"/{abs_drop.lstrip('/')}"

    inc_cfg = TraversalConfig(
        root_paths=(target_dir,),
        respect_gitignore=False,
        relative_prefix=True,
        include_patterns=(anchored_inc,),
    )
    assert [fi.path.name for fi in _run_parity(inc_cfg, monkeypatch)] == ["keep.py"]

    exc_cfg = TraversalConfig(
        root_paths=(target_dir,),
        respect_gitignore=False,
        relative_prefix=True,
        include_patterns=("*.py",),
        exclude_patterns=(anchored_exc,),
    )
    assert [fi.path.name for fi in _run_parity(exc_cfg, monkeypatch)] == ["keep.py"]


def test_n4_package_json_strict_json_and_duplicate_bin_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N4] package.json matches Rust on duplicate bin overwrite, NaN/Infinity, and depth 64."""

    def _npm_rels(root: Path) -> list[str]:
        cfg = TraversalConfig(root_paths=(root,), respect_gitignore=False, ignore_types=("npm",))
        return sorted(fi.relative_path.as_posix() for fi in _run_parity(cfg, monkeypatch))

    dup_root = tmp_path / "dup_bin"
    (dup_root / "bin").mkdir(parents=True)
    (dup_root / "bin" / "old.js").write_text("old\n", encoding="utf-8")
    (dup_root / "bin" / "new.js").write_text("new\n", encoding="utf-8")
    (dup_root / "bin" / "dropped.js").write_text("drop\n", encoding="utf-8")
    (dup_root / "package.json").write_text(
        '{"files": [], "bin": {"cli": "bin/old.js", "cli": "bin/new.js", "d": "bin/dropped.js", "d": 1}}\n',
        encoding="utf-8",
    )
    assert _npm_rels(dup_root) == ["bin/new.js", "package.json"]

    # Non-standard JSON constant (NaN) rejected identically in both backends
    nan_root = tmp_path / "nan_pkg"
    nan_root.mkdir()
    (nan_root / "secret.txt").write_text("s\n", encoding="utf-8")
    (nan_root / "package.json").write_text('{"files": [], "bad": NaN}\n', encoding="utf-8")
    assert load_package_json_files_spec(nan_root) is None
    assert _npm_rels(nan_root) == ["package.json", "secret.txt"]

    # Nesting depth 64 + oversized integer accepted vs duplicate-key depth 65 rejected identically
    ok_root = tmp_path / "depth64"
    ok_root.mkdir()
    (ok_root / "secret.txt").write_text("s\n", encoding="utf-8")
    big_int = "9" * 4500
    (ok_root / "package.json").write_text(
        f'{{"files": [], "big": {big_int}, "nested": {"[" * 64}{"]" * 64}}}\n',
        encoding="utf-8",
    )
    assert load_package_json_files_spec(ok_root) is not None
    assert _npm_rels(ok_root) == ["package.json"]

    deep_root = tmp_path / "depth65"
    deep_root.mkdir()
    (deep_root / "secret.txt").write_text("s\n", encoding="utf-8")
    (deep_root / "package.json").write_text(
        f'{{"files": [], "nested": {"[" * 64}0{"]" * 64}, "nested": null}}\n',
        encoding="utf-8",
    )
    assert load_package_json_files_spec(deep_root) is None
    assert _npm_rels(deep_root) == ["package.json", "secret.txt"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks required for symlink sort/du tests")
def test_n5_and_n8_symlink_sort_and_deterministic_du_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N5]/[N8] Symlink size sorting and aliased-directory --du accounting match across backends."""
    sort_root = tmp_path / "sort_links"
    sort_root.mkdir()
    big = tmp_path / "big_target.txt"
    big.write_text("x" * 200, encoding="utf-8")
    (sort_root / "small.txt").write_text("x" * 10, encoding="utf-8")
    (sort_root / "link_to_big.txt").symlink_to(big)
    (sort_root / "broken.txt").symlink_to(tmp_path / "missing_target.txt")

    sort_cfg = TraversalConfig(
        root_paths=(sort_root,),
        respect_gitignore=False,
        follow_symlinks=True,
        sort_by=SortKey.SIZE,
    )
    sort_items = _run_parity(sort_cfg, monkeypatch)
    assert [fi.relative_path.as_posix() for fi in sort_items] == ["link_to_big.txt", "small.txt"]

    du_root = tmp_path / "du_alias"
    shared = tmp_path / "shared_dir"
    du_root.mkdir()
    shared.mkdir()
    (shared / "payload.bin").write_bytes(b"a" * 128)
    (du_root / "a_link").symlink_to(shared)
    (du_root / "b_link").symlink_to(shared)

    du_cfg = TraversalConfig(
        root_paths=(du_root,),
        respect_gitignore=False,
        follow_symlinks=True,
        dirs_only=True,
        accumulate_size=True,
    )
    du_items = _run_parity(du_cfg, monkeypatch)
    by_rel = {fi.relative_path.as_posix(): fi.accumulated_size for fi in du_items}
    assert by_rel == {"a_link": 128, "b_link": None}


def test_n9_relative_prefix_root_probe_error_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N9] OSError/RuntimeError during relative_prefix root probe yields empty on both backends."""
    (tmp_path / "file.txt").write_text("hi\n", encoding="utf-8")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=False,
        relative_prefix=True,
    )
    rust_ext = _maybe_rust_ext(monkeypatch)

    for exc_type in (PermissionError, RuntimeError):
        monkeypatch.setattr(Path, "is_file", lambda _self, _e=exc_type: (_ for _ in ()).throw(_e("boom")))
        assert list(_fallback.find_files(cfg)) == []
        if rust_ext is not None:
            assert list(core.find_files(cfg)) == []
            assert list(rust_ext.find_files_rs(cfg)) == []

    monkeypatch.setattr(Path, "is_file", lambda _self: (_ for _ in ()).throw(ValueError("unexpected")))
    with pytest.raises(ValueError, match="unexpected"):
        list(_fallback.find_files(cfg))

    if rust_ext is not None:
        with pytest.raises(ValueError, match="unexpected"):
            list(rust_ext.find_files_rs(cfg))
