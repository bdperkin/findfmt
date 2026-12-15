"""Cross-backend Rust vs. Python parity tests for npm package.json files and custom IgnoreSources."""

from __future__ import annotations

from pathlib import Path

import pytest

from findfmt.ignore_registry import register_ignore_source, unregister_ignore_source
from findfmt.ignore_sources import IgnoreSource
from findfmt.models import TraversalConfig
from tests.test_parity_assertions import activate_rust_backend, assert_traversal_parity


def test_parity_npm_package_json_files_and_npmignore(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 100% Rust/Python parity for npm package.json files allowlist, bin, braces, and --prune."""
    pkg = tmp_path / "npm_pkg"
    for rel_dir in ("dist", "lib", "bin", "src/sub", "docs", "priv/secret"):
        (pkg / rel_dir).mkdir(parents=True)

    (pkg / "package.json").write_text(
        '{"name": "demo", "main": "./src/sub/main.js", "bin": {"cli": "./bin/run.js"}, '
        '"files": ["{dist,lib}/", "!dist/*.map", "priv/", "!priv/secret/", "priv/secret/ok.js"]}',
        encoding="utf-8",
    )
    (pkg / ".npmignore").write_text("dist/\nlib/\n", encoding="utf-8")
    (pkg / "dist" / ".npmignore").write_text("*.bak\n", encoding="utf-8")
    (pkg / "lib" / "package.json").write_text('{"files": []}', encoding="utf-8")
    for rel_file in (
        "README.md",
        "LICENSE",
        "dist/index.js",
        "dist/index.js.map",
        "dist/old.bak",
        "lib/mod.js",
        "bin/run.js",
        "src/sub/main.js",
        "src/sub/other.js",
        "docs/guide.md",
        "priv/secret/ok.js",
        "priv/secret/drop.js",
    ):
        (pkg / rel_file).write_text("data\n", encoding="utf-8")

    file_items = assert_traversal_parity(
        TraversalConfig(
            root_paths=(pkg,),
            respect_gitignore=False,
            ignore_types=("npm",),
        ),
        monkeypatch,
    )
    assert {item.relative_path.as_posix() for item in file_items} == {
        "package.json",
        "README.md",
        "LICENSE",
        "dist/index.js",
        "lib/package.json",
        "lib/mod.js",
        "bin/run.js",
        "src/sub/main.js",
        "priv/secret/ok.js",
    }
    dir_items = assert_traversal_parity(
        TraversalConfig(
            root_paths=(pkg,),
            respect_gitignore=False,
            ignore_types=("npm",),
            dirs_only=True,
            prune_empty=True,
        ),
        monkeypatch,
    )
    dir_rels = {item.relative_path.as_posix() for item in dir_items}
    assert {"dist", "lib", "bin", "src", "src/sub", "priv", "priv/secret"} <= dir_rels
    assert "docs" not in dir_rels


def test_parity_custom_python_ignore_source_delegates_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify direct find_files_rs() delegates custom registered IgnoreSource presets cleanly to Python."""
    (tmp_path / ".customignore").write_text("*.skip\n", encoding="utf-8")
    (tmp_path / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "drop.skip").write_text("skip\n", encoding="utf-8")
    custom = IgnoreSource(name="custom_parity", filename=".customignore", nested=False)
    register_ignore_source(custom, replace=True)
    try:
        cfg = TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("custom_parity",),
        )
        rust_ext = activate_rust_backend(monkeypatch)
        items = assert_traversal_parity(cfg, monkeypatch)
        assert [item.relative_path.as_posix() for item in items] == ["keep.py"]
        direct_rs = list(rust_ext.find_files_rs(cfg))
        assert [item.relative_path.as_posix() for item in direct_rs] == ["keep.py"]
    finally:
        unregister_ignore_source("custom_parity")
