"""Native Rust bridge field-order, git-config include fallback, and GC traversal parity tests."""

from __future__ import annotations

import dataclasses
import gc
import importlib
from pathlib import Path

import pytest

from findfmt import _fallback, core
from findfmt.models import FileInfo, TraversalConfig
from tests.test_parity_assertions import activate_rust_backend


def test_file_info_positional_field_order_matches_rust_bridge() -> None:
    """Guard FileInfo dataclass field order against positional PyTuple construction in py_bridge.rs."""
    expected_fields = (
        "path",
        "relative_path",
        "tags",
        "shebang",
        "mime_type",
        "is_executable",
        "is_symlink",
        "symlink_target",
        "size_bytes",
        "permissions_str",
        "owner_user",
        "owner_group",
        "inode",
        "device",
        "accumulated_size",
        "mtime",
        "ctime",
        "indicator",
    )
    actual_fields = tuple(f.name for f in dataclasses.fields(FileInfo))
    assert actual_fields == expected_fields


def test_native_git_config_include_fallback_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify native git-config parser falls back on global [include] and ignores repo .git/config."""
    repo = tmp_path / "inc_repo"
    (repo / ".git" / "objects").mkdir(parents=True)
    (repo / ".git" / "refs").mkdir(parents=True)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    excl = tmp_path / "included_excludes.ign"
    excl.write_text("secret.log\n", encoding="utf-8")
    inc_cfg = tmp_path / "extra.gitconfig"
    inc_cfg.write_text(
        f'[core]\n\texcludesFile = "{excl.as_posix()}"\n',
        encoding="utf-8",
    )
    global_cfg = tmp_path / "global.gitconfig"
    global_cfg.write_text(
        f'[include]\n\tpath = "{inc_cfg.as_posix()}"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_cfg))
    (repo / ".git" / "config").write_text(
        '[core]\n\texcludesFile = "nonexistent_repo.ign"\n',
        encoding="utf-8",
    )
    (repo / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "secret.log").write_text("hidden\n", encoding="utf-8")
    activate_rust_backend(monkeypatch)
    cfg = TraversalConfig(root_paths=(repo,), respect_gitignore=True)
    rs_names = [f.relative_path.name for f in core.find_files(cfg)]
    py_names = [f.relative_path.name for f in _fallback.find_files(cfg)]
    assert rs_names == py_names
    assert "keep.py" in rs_names
    assert "secret.log" not in rs_names


def test_rust_iterator_gc_traverse_with_cached_root_and_prefix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise RustFileIterator.__traverse__ with cached root_path and prefix_path populated."""
    activate_rust_backend(monkeypatch)
    rust_ext = importlib.import_module("findfmt._rust_ext")
    sub_root = tmp_path / "gc_prefix_dir"
    sub_root.mkdir()
    (sub_root / "a.py").write_text("a = 1\n", encoding="utf-8")
    (sub_root / "b.py").write_text("b = 2\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    gc_it = rust_ext.find_files_rs(
        TraversalConfig(root_paths=(Path("gc_prefix_dir"),), relative_prefix=True),
    )
    first_item = next(gc_it)
    assert first_item.path.name == "a.py"
    gc.collect()
    assert [f.path.name for f in gc_it] == ["b.py"]
