"""Tests for test-group sufficiency, locked uv sync, ruff alignment, and dependency floors."""

from __future__ import annotations

import gettext
import shutil
import subprocess
import tomllib
from pathlib import Path

import yaml
from tools.sync_pre_commit_deps import sync_deps

import findfmt.i18n
from tests.unit.conftest import REPO_ROOT


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def test_test_group_is_sufficient() -> None:
    """Validate that [dependency-groups].test includes all required test packages (#359)."""
    with (_repo_root() / "pyproject.toml").open("rb") as f:
        data = tomllib.load(f)

    test_deps = data.get("dependency-groups", {}).get("test", [])
    names = {
        str(d).split(";")[0].split(">=")[0].split("==")[0].strip() for d in test_deps if isinstance(d, str)
    }
    assert {"docutils", "hatchling", "pytest", "pytest-cov", "pytest-mock"} <= names


def test_session_fixture_does_not_write_to_src(
    compile_locale_catalogs_for_tests: Path,
) -> None:
    """Validate session locale fixture compiles .mo catalogs to tmp_path, not src/ (#359)."""
    src_locale_dir = _repo_root() / "src" / "findfmt" / "locale"
    assert not compile_locale_catalogs_for_tests.resolve().is_relative_to(
        src_locale_dir.resolve(),
    )
    assert compile_locale_catalogs_for_tests == findfmt.i18n.DEFAULT_LOCALE_DIR
    assert gettext.bindtextdomain(findfmt.i18n.DEFAULT_DOMAIN) == str(
        compile_locale_catalogs_for_tests,
    )
    assert len(list(compile_locale_catalogs_for_tests.glob("*/LC_MESSAGES/findfmt.mo"))) >= 5
    assert list(src_locale_dir.glob("*/LC_MESSAGES/*.mo")) == []
    if shutil.which("git") is not None:
        proc = subprocess.run(
            ["git", "status", "--porcelain", "--ignored", "src/findfmt/locale"],
            cwd=_repo_root(),
            capture_output=True,
            text=True,
            check=False,
        )
        assert ".mo" not in proc.stdout


def test_ruff_versions_aligned() -> None:
    """Validate ruff, ty, and all shared lint tool revs in pre-commit match uv.lock (#360)."""
    repo = _repo_root()
    with (repo / "uv.lock").open("rb") as f:
        lock_data = tomllib.load(f)

    locked = {
        pkg["name"].lower(): pkg["version"]
        for pkg in lock_data.get("package", [])
        if "name" in pkg and "version" in pkg
    }
    pre_commit = yaml.safe_load(
        (repo / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    revs = {str(r.get("repo", "")): str(r.get("rev", "")) for r in pre_commit.get("repos", [])}
    assert revs["https://github.com/astral-sh/ruff-pre-commit"] == f"v{locked['ruff']}"
    assert revs["https://github.com/astral-sh/ty-pre-commit"] == f"v{locked['ty']}"
    assert sync_deps(repo) == 0


def test_ci_uses_locked_sync() -> None:
    """Validate that every uv sync step across all workflow files includes --locked."""
    workflows_dir = _repo_root() / ".github" / "workflows"
    workflow_files = sorted(workflows_dir.glob("*.yml")) + sorted(
        workflows_dir.glob("*.yaml"),
    )
    assert len(workflow_files) > 0, "No workflow files found"
    sync_steps_found = 0
    for wf_path in workflow_files:
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        for job_name, job_data in (data.get("jobs", {}) if isinstance(data, dict) else {}).items():
            steps = job_data.get("steps", []) if isinstance(job_data, dict) else []
            for step in (s for s in steps if isinstance(s, dict)):
                for line in str(step.get("run", "")).splitlines():
                    if "uv sync" in line:
                        sync_steps_found += 1
                        assert "--locked" in line, f"{wf_path.name}:{job_name} missing --locked"

    assert sync_steps_found >= 5, f"Expected at least 5 uv sync steps, found {sync_steps_found}"


def test_dependency_matrix_adr_specification() -> None:
    """Validate dependency resolution matrix ADR and CONTRIBUTING docs (#426, #430)."""
    repo = _repo_root()
    adr_path = repo / "docs" / "source" / "quality" / "dependency_matrix.md"
    index_path = repo / "docs" / "source" / "quality" / "index.md"
    contrib_path = repo / "CONTRIBUTING.md"
    assert adr_path.is_file(), f"Missing ADR document at {adr_path}"
    index_text = index_path.read_text(encoding="utf-8")
    assert "dependency_matrix" in index_text
    adr_text = adr_path.read_text(encoding="utf-8")
    contrib_text = contrib_path.read_text(encoding="utf-8")
    for cell_id in ("**M1**", "**M2**", "**M3**", "**M4**", "**M5**", "**M6**"):
        assert cell_id in adr_text, f"Expected pruned cell {cell_id} in {adr_path}"

    for token in (
        "tools/verify_quality.py",
        "--smoke",
        "--full",
        "--resolution",
        "uv pip tree",
    ):
        assert token in adr_text
        assert token in contrib_text

    assert "dependency_matrix.md" in contrib_text


def test_pyproject_dependency_minimums() -> None:
    """Validate declared dependency minimums match verified working floors."""
    with (_repo_root() / "pyproject.toml").open("rb") as f:
        data = tomllib.load(f)

    dep_dict: dict[str, str] = {}
    for dep in data.get("project", {}).get("dependencies", []):
        name = dep.split(";")[0].strip()
        for op in (">=", "=="):
            if op in name:
                pkg, ver = name.split(op, 1)
                dep_dict[pkg.strip()] = ver.strip()

    assert dep_dict == {
        "identify": "2.6",
        "pathspec": "1.0.1",
        "pyyaml": "6.0.1",
        "rich": "13.8",
        "typer": "0.16",
        "typing-extensions": "4.4",
    }
    build_reqs = data.get("build-system", {}).get("requires", [])
    assert "typing-extensions>=4.4; python_version<'3.12'" in build_reqs
    test_deps = data.get("dependency-groups", {}).get("test", [])
    test_dep_names = {d.split(";")[0].split(">=")[0].split("==")[0].strip() for d in test_deps}
    assert {"docutils", "hatchling"} <= test_dep_names
