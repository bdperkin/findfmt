"""Tests for Rust Cargo and Taplo TOML hooks in .pre-commit-config.yaml (#591)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from tools.quality_steps import CARGO_MANIFEST, QUALITY_STEPS

from tests.unit.conftest import REPO_ROOT


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def _load_pre_commit_config() -> dict[str, Any]:
    """Load and parse .pre-commit-config.yaml."""
    cfg_path = _repo_root() / ".pre-commit-config.yaml"
    assert cfg_path.is_file()
    with cfg_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict)
    return data


def _find_repo_entry(config: dict[str, Any], repo_url: str) -> dict[str, Any]:
    """Locate a repository block in .pre-commit-config.yaml by URL."""
    repos = config.get("repos")
    assert isinstance(repos, list)
    matches = [r for r in repos if isinstance(r, dict) and r.get("repo") == repo_url]
    assert len(matches) == 1, f"Expected exactly 1 entry for {repo_url}, got {len(matches)}"
    return matches[0]


def test_taplo_hooks_scoped_to_findfmt_rs_and_enabled_in_pre_commit_ci() -> None:
    """Verify taplo-format and offline taplo-lint cover findfmt_rs TOML files without pyproject conflict."""
    config = _load_pre_commit_config()
    ci_skip = set(config["ci"]["skip"])
    taplo_repo = _find_repo_entry(config, "https://github.com/ComPWA/taplo-pre-commit")
    assert taplo_repo.get("rev")
    hooks_by_id = {h["id"]: h for h in taplo_repo["hooks"]}
    assert set(hooks_by_id) == {"taplo-format", "taplo-lint"}
    for hook_id, hook in hooks_by_id.items():
        assert hook.get("files") == r"^(rust-toolchain\.toml|findfmt_rs/.*\.toml)$"
        assert hook_id not in ci_skip

    assert hooks_by_id["taplo-lint"].get("args") == ["--no-schema"]


def test_rust_cargo_hooks_and_ci_skip_parity_with_quality_gate() -> None:
    """Verify doublify/pre-commit-rust hooks, ^findfmt_rs/ scoping, ci.skip, and CI step parity (#591)."""
    config = _load_pre_commit_config()
    ci_skip = set(config["ci"]["skip"])
    assert {"fmt", "cargo-check", "clippy"} <= ci_skip
    rust_repo = _find_repo_entry(config, "https://github.com/doublify/pre-commit-rust")
    assert rust_repo.get("rev")
    hooks = rust_repo["hooks"]
    assert [h["id"] for h in hooks] == [
        "fmt",
        "cargo-check",
        "clippy",
        "clippy",
        "clippy",
    ]
    for hook in hooks:
        assert hook.get("files") == "^findfmt_rs/"
        assert hook.get("types") == ["file"]
        assert hook.get("types_or") == ["rust", "toml"]

    fmt_hook, check_hook, clippy_lib_hook, clippy_all_hook, clippy_features_hook = hooks
    manifest_arg = f"--manifest-path={CARGO_MANIFEST}"
    assert clippy_features_hook.get("alias") == "cargo-clippy-features"
    assert clippy_features_hook.get("args") == [
        manifest_arg,
        "--locked",
        "--no-default-features",
        "--features=classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika",
        "--all-targets",
        "--",
        "-Dwarnings",
    ]
    assert fmt_hook.get("alias") == "cargo-fmt"
    assert fmt_hook.get("pass_filenames") is False
    assert fmt_hook.get("args") == [manifest_arg]
    assert check_hook.get("args") == [manifest_arg, "--locked"]
    assert clippy_lib_hook.get("alias") == "cargo-clippy"
    assert clippy_lib_hook.get("args") == [
        manifest_arg,
        "--locked",
        "--lib",
        "--",
        "-Dwarnings",
    ]
    assert clippy_all_hook.get("alias") == "cargo-clippy-all-targets"
    assert clippy_all_hook.get("args") == [
        manifest_arg,
        "--locked",
        "--no-default-features",
        "--all-targets",
        "--",
        "-Dwarnings",
    ]
    quality_cmds = {cmd for _, cmd in QUALITY_STEPS}
    assert (
        "cargo",
        "fmt",
        "--manifest-path",
        CARGO_MANIFEST,
        "--check",
    ) in quality_cmds
    assert (
        "cargo",
        "check",
        "--manifest-path",
        CARGO_MANIFEST,
        "--locked",
    ) in quality_cmds
    assert (
        "cargo",
        "clippy",
        "--manifest-path",
        CARGO_MANIFEST,
        "--locked",
        "--lib",
        "--",
        "-D",
        "warnings",
    ) in quality_cmds
    assert (
        "cargo",
        "clippy",
        "--manifest-path",
        CARGO_MANIFEST,
        "--locked",
        "--no-default-features",
        "--all-targets",
        "--",
        "-D",
        "warnings",
    ) in quality_cmds
