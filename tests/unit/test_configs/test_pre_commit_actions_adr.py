"""Unit tests for the #750 pre-commit vs. GitHub Actions ADR, zizmor parity, and GHA annotations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tools.quality_steps import QUALITY_STEPS, prepare_step_execution

from tests.unit.conftest import REPO_ROOT, load_repo_yaml

if TYPE_CHECKING:
    from pathlib import Path


def test_zizmor_workflow_version_and_input_parity_with_pre_commit() -> None:
    """Ensure .github/workflows/zizmor.yml matches .pre-commit-config.yaml and quality_steps.py (#750)."""
    pc_data = load_repo_yaml(".pre-commit-config.yaml")
    zizmor_repo = next(
        r
        for r in pc_data.get("repos", [])
        if r.get("repo") == "https://github.com/zizmorcore/zizmor-pre-commit"
    )
    expected_version = str(zizmor_repo["rev"]).lstrip("v")
    wf_data = load_repo_yaml(".github/workflows/zizmor.yml")
    steps = wf_data["jobs"]["zizmor"]["steps"]
    zizmor_step = next(s for s in steps if "zizmorcore/zizmor-action@" in str(s.get("uses", "")))
    with_cfg = zizmor_step.get("with", {})
    assert isinstance(with_cfg, dict)
    assert str(with_cfg.get("version")) == expected_version
    assert with_cfg.get("inputs") == ".github .pre-commit-config.yaml"
    quality_cmd = dict(QUALITY_STEPS)["Zizmor Workflow & Pre-Commit Security"]
    assert f"zizmor=={expected_version}" in quality_cmd
    assert ".github" in quality_cmd
    assert ".pre-commit-config.yaml" in quality_cmd


def test_prepare_step_execution_injects_github_annotation_formats(
    tmp_path: Path,
) -> None:
    """Verify prepare_step_execution sets RUFF_OUTPUT_FORMAT and TY_OUTPUT_FORMAT on GitHub Actions (#750)."""
    gha_env = {"GITHUB_ACTIONS": "true", "PATH": "/usr/bin"}
    ruff_argv, ruff_env = prepare_step_execution(
        ("uv", "run", "ruff", "check"),
        home_dir=tmp_path,
        base_env=gha_env,
    )
    assert ruff_argv == ["uv", "run", "ruff", "check"]
    assert ruff_env == {
        "GITHUB_ACTIONS": "true",
        "PATH": "/usr/bin",
        "RUFF_OUTPUT_FORMAT": "github",
    }
    ty_argv, ty_env = prepare_step_execution(
        ("uv", "run", "ty", "check"),
        home_dir=tmp_path,
        base_env=gha_env,
    )
    assert ty_argv == ["uv", "run", "ty", "check"]
    assert ty_env == {
        "GITHUB_ACTIONS": "true",
        "PATH": "/usr/bin",
        "TY_OUTPUT_FORMAT": "github",
    }
    # Explicit caller format override is preserved via setdefault
    _, custom_env = prepare_step_execution(
        ("uv", "run", "ruff", "check"),
        home_dir=tmp_path,
        base_env={**gha_env, "RUFF_OUTPUT_FORMAT": "concise"},
    )
    assert custom_env is not None
    assert custom_env["RUFF_OUTPUT_FORMAT"] == "concise"
    # Non-annotating commands (e.g. ruff format --check) return None env on GHA
    fmt_argv, fmt_env = prepare_step_execution(
        ("uv", "run", "ruff", "format", "--check"),
        home_dir=tmp_path,
        base_env=gha_env,
    )
    assert fmt_argv == ["uv", "run", "ruff", "format", "--check"]
    assert fmt_env is None


def test_pre_commit_actions_adr_covers_every_configured_repository() -> None:
    """Verify docs/source/quality/pre_commit_actions.md documents all pre-commit repos (#750)."""
    adr_path = REPO_ROOT / "docs" / "source" / "quality" / "pre_commit_actions.md"
    assert adr_path.is_file(), f"Missing ADR file: {adr_path}"
    adr_text = adr_path.read_text(encoding="utf-8")
    pc_data = load_repo_yaml(".pre-commit-config.yaml")
    repos = pc_data.get("repos", [])
    assert isinstance(repos, list)
    assert len(repos) >= 44
    for entry in repos:
        repo_url = str(entry["repo"])
        slug = repo_url.removeprefix("https://github.com/")
        assert f"`{slug}`" in adr_text, f"Pre-commit repository {slug!r} missing from {adr_path.name}"

    quality_index = (REPO_ROOT / "docs" / "source" / "quality" / "index.md").read_text(
        encoding="utf-8",
    )
    assert "pre_commit_actions" in quality_index
