"""Cross-backend Rust vs. Python parity tests for IgnoreSource presets and .dockerignore (#843)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from findfmt.ignore_registry import register_ignore_source, unregister_ignore_source
from findfmt.ignore_sources import IgnoreSource
from findfmt.models import TraversalConfig
from tests.test_parity_assertions import ConfigOverrides, activate_rust_backend, assert_traversal_parity


def _build_multi_source_ignore_tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a repository fixture exercising all 6 built-in presets, nesting, and --ignore-file."""
    repo = tmp_path / "repo"
    sub = repo / "sub"
    deep = sub / "deep"
    empty_ignored = repo / "empty_ignored"
    (repo / ".git").mkdir(parents=True)
    deep.mkdir(parents=True)
    empty_ignored.mkdir(parents=True)

    # Root and nested ignore files across all built-in sources
    (repo / ".gitignore").write_text("*.log\nempty_ignored/\n", encoding="utf-8")
    (sub / ".gitignore").write_text("!sub_keep.log\n", encoding="utf-8")
    (repo / ".eslintignore").write_text("!root_keep.log\n*.eslint\n", encoding="utf-8")
    (sub / ".eslintignore").write_text("*.nested_eslint\n", encoding="utf-8")
    (repo / ".prettierignore").write_text("*.prettier\n", encoding="utf-8")
    (sub / ".prettierignore").write_text("*.nested_prettier\n", encoding="utf-8")
    (repo / ".stylelintignore").write_text("*.stylelint\n", encoding="utf-8")
    (sub / ".stylelintignore").write_text("*.nested_stylelint\n", encoding="utf-8")
    (repo / ".helmignore").write_text("*.helm\n", encoding="utf-8")
    (sub / ".helmignore").write_text("*.nested_helm\n", encoding="utf-8")
    (repo / ".terraformignore").write_text("*.tfstate\n", encoding="utf-8")
    (sub / ".terraformignore").write_text("*.nested_tf\n", encoding="utf-8")
    (repo / ".cfignore").write_text("*.cf_tmp\n", encoding="utf-8")
    (sub / ".cfignore").write_text("*.nested_cf\n", encoding="utf-8")
    (repo / ".npmignore").write_text("*.spec.ts\n", encoding="utf-8")
    (sub / ".npmignore").write_text("!keep.spec.ts\n*.sub_npm\n", encoding="utf-8")

    # Files verifying root-only vs nested rules and per-source logical-OR isolation
    for rel in (
        "app.py",
        "root_keep.log",
        "drop.eslint",
        "drop.prettier",
        "drop.stylelint",
        "drop.helm",
        "drop.tfstate",
        "drop.cf_tmp",
        "drop.spec.ts",
        "extra.tmp",
        "sub/nested.tmp",
        "sub/sub_keep.log",
        "sub/drop.log",
        "sub/keep.nested_eslint",
        "sub/keep.nested_prettier",
        "sub/keep.nested_stylelint",
        "sub/keep.nested_helm",
        "sub/keep.nested_tf",
        "sub/keep.nested_cf",
        "sub/drop.spec.ts",
        "sub/keep.spec.ts",
        "sub/drop.sub_npm",
        "sub/deep/ok.py",
        "empty_ignored/hidden.py",
    ):
        (repo / rel).write_text("content\n", encoding="utf-8")

    extra_ignore = tmp_path / "extra.ignore"
    extra_ignore.write_text("*.tmp\n", encoding="utf-8")
    return repo, sub, extra_ignore


@pytest.mark.parametrize(
    ("scenario", "cfg_kwargs"),
    [
        (
            "all_presets_with_gitignore",
            {"ignore_types": ("eslint", "prettier", "npm", "stylelint", "helm", "terraform", "cf")},
        ),
        ("no_ignore_plus_gitignore_preset", {"respect_gitignore": False, "ignore_types": ("gitignore",)}),
        ("eslint_only", {"respect_gitignore": False, "ignore_types": ("eslint",)}),
        ("prettier_only", {"respect_gitignore": False, "ignore_types": ("prettier",)}),
        ("stylelint_only", {"respect_gitignore": False, "ignore_types": ("stylelint",)}),
        ("helm_only", {"respect_gitignore": False, "ignore_types": ("helm",)}),
        ("terraform_only", {"respect_gitignore": False, "ignore_types": ("terraform",)}),
        ("cf_only", {"respect_gitignore": False, "ignore_types": ("cf",)}),
        ("npm_only_nested", {"respect_gitignore": False, "ignore_types": ("npm",)}),
        ("explicit_ignore_file_only", {"respect_gitignore": False, "ignore_files": (Path("__EXTRA__"),)}),
        (
            "all_presets_plus_explicit_and_prune",
            {
                "ignore_types": ("eslint", "prettier", "npm", "stylelint"),
                "ignore_files": (Path("__EXTRA__"),),
                "dirs_only": True,
                "prune_empty": True,
            },
        ),
    ],
    ids=lambda val: val if isinstance(val, str) else None,
)
def test_parity_builtin_ignore_presets_and_explicit_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    cfg_kwargs: ConfigOverrides,
) -> None:
    """Verify 100% Rust/Python parity across all gitignore-dialect presets, --ignore-file, and --prune."""
    repo, sub, extra_ignore = _build_multi_source_ignore_tree(tmp_path)
    resolved_kwargs: ConfigOverrides = {**cfg_kwargs}
    if resolved_kwargs.get("ignore_files") == (Path("__EXTRA__"),):
        resolved_kwargs["ignore_files"] = (extra_ignore,)

    cfg = TraversalConfig(root_paths=(repo,), **resolved_kwargs)
    items = assert_traversal_parity(cfg, monkeypatch)
    rels = {item.relative_path.as_posix() for item in items}

    if scenario == "all_presets_with_gitignore":
        # .eslintignore !root_keep.log must NOT override .gitignore *.log
        assert "root_keep.log" not in rels
        # Nested .gitignore and .npmignore negations apply inside sub/
        assert "sub/sub_keep.log" in rels
        assert "sub/keep.spec.ts" in rels
        assert "sub/drop.spec.ts" not in rels
        assert "sub/drop.sub_npm" not in rels
        # Root-only child ignore files are ignored
        assert "sub/keep.nested_eslint" in rels
        assert "sub/keep.nested_prettier" in rels
        assert "sub/keep.nested_stylelint" in rels
        assert "sub/keep.nested_helm" in rels
        assert "sub/keep.nested_tf" in rels
        assert "sub/keep.nested_cf" in rels
        assert "drop.helm" not in rels
        assert "drop.tfstate" not in rels
        assert "drop.cf_tmp" not in rels
    elif scenario == "explicit_ignore_file_only":
        assert "extra.tmp" not in rels
        assert "sub/nested.tmp" not in rels
        assert "sub/deep/ok.py" in rels
    elif scenario == "npm_only_nested":
        # Starting traversal inside sub/ still inherits ancestor repo/.npmignore up to .git root
        sub_cfg = TraversalConfig(root_paths=(sub,), respect_gitignore=False, ignore_types=("npm",))
        sub_items = assert_traversal_parity(sub_cfg, monkeypatch)
        sub_rels = {item.relative_path.as_posix() for item in sub_items}
        assert "keep.spec.ts" in sub_rels
        assert "drop.spec.ts" not in sub_rels
        assert "drop.sub_npm" not in sub_rels


def _build_dockerignore_tree(tmp_path: Path) -> Path:
    """Create a Docker build-context fixture covering root anchoring, **, ! re-includes, and subdirs."""
    ctx = tmp_path / "docker_ctx"
    for rel_dir in ("src/pkg", "src/empty_sub", "build/nested", "alpha/deep", "other"):
        (ctx / rel_dir).mkdir(parents=True)

    (ctx / ".dockerignore").write_text(
        "\ufeff# Ignore everything by default\n"
        "*\n"
        "!/src/pkg/app.py\n"
        "!a**/keep.txt\n"
        "!build/**/*.cfg\n"
        "build/nested/drop.cfg\n",
        encoding="utf-8",
    )
    # Child .dockerignore must NOT be evaluated (root-only semantics)
    (ctx / "src" / ".dockerignore").write_text("*.py\n", encoding="utf-8")

    for rel_file in (
        "README.md",
        "src/ignored.py",
        "src/pkg/app.py",
        "src/pkg/other.py",
        "src/empty_sub/dropped.log",
        "build/nested/keep.cfg",
        "build/nested/drop.cfg",
        "alpha/deep/keep.txt",
        "alpha/deep/drop.txt",
        "other/ignored.txt",
    ):
        (ctx / rel_file).write_text("data\n", encoding="utf-8")

    if os.name == "posix":
        # Verify re.DOTALL / embedded newline filename parity under .dockerignore
        (ctx / "src" / "pkg" / "line\nbreak.py").write_text("x = 1\n", encoding="utf-8")

    return ctx


@pytest.mark.parametrize(
    ("scenario", "cfg_kwargs"),
    [
        ("docker_files", {"respect_gitignore": False, "ignore_types": ("docker",)}),
        ("docker_dirs_only", {"respect_gitignore": False, "ignore_types": ("docker",), "dirs_only": True}),
        (
            "docker_dirs_pruned",
            {"respect_gitignore": False, "ignore_types": ("docker",), "dirs_only": True, "prune_empty": True},
        ),
        (
            "docker_dirs_pruned_followed",
            {
                "respect_gitignore": False,
                "ignore_types": ("docker",),
                "dirs_only": True,
                "prune_empty": True,
                "follow_symlinks": True,
            },
        ),
    ],
    ids=lambda val: val if isinstance(val, str) else None,
)
def test_parity_dockerignore_semantics_and_prune(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    cfg_kwargs: ConfigOverrides,
) -> None:
    """Verify 100% Rust/Python parity for root-only .dockerignore, ! re-includes, **, and --prune."""
    ctx = _build_dockerignore_tree(tmp_path)
    cfg = TraversalConfig(root_paths=(ctx,), **cfg_kwargs)
    items = assert_traversal_parity(cfg, monkeypatch)
    rels = {item.relative_path.as_posix() for item in items}

    if scenario == "docker_files":
        assert rels == {"src/pkg/app.py", "build/nested/keep.cfg", "alpha/deep/keep.txt"}
    elif scenario in {"docker_dirs_pruned", "docker_dirs_pruned_followed"}:
        assert "src" in rels
        assert "src/pkg" in rels
        assert "src/empty_sub" not in rels
        assert "other" not in rels


def test_parity_dockerignore_universal_newlines_and_py_strip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r"""Verify Rust/Python parity on standalone CR line endings and Python \x1c whitespace trimming."""
    (tmp_path / ".dockerignore").write_bytes(b"\x1c*.log\r!\x1ckeep.log\r*.tmp\r")
    (tmp_path / "app.log").write_text("drop\n", encoding="utf-8")
    (tmp_path / "keep.log").write_text("keep\n", encoding="utf-8")
    (tmp_path / "cache.tmp").write_text("drop\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")

    cfg = TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False, ignore_types=("docker",))
    items = assert_traversal_parity(cfg, monkeypatch)
    assert {item.relative_path.as_posix() for item in items} == {"keep.log", "main.py"}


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
    # Root .npmignore is overridden by root package.json "files"; nested dist/.npmignore still applies
    (pkg / ".npmignore").write_text("dist/\nlib/\n", encoding="utf-8")
    (pkg / "dist" / ".npmignore").write_text("*.bak\n", encoding="utf-8")
    # Ordinary child package.json inside lib/ must not act as a second files allowlist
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
        TraversalConfig(root_paths=(pkg,), respect_gitignore=False, ignore_types=("npm",)),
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
