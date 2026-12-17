"""Tests for CI workflows, Mergify check parity, and Dependabot configuration."""

from __future__ import annotations

import fnmatch
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from tools import verify_quality
from tools.dep_matrix import load_supported_pythons

from tests.unit.conftest import load_ci_suite_jobs


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_yaml_mapping(rel_path: Path) -> dict[str, Any]:
    """Load and parse a repository YAML mapping file."""
    full_path = _repo_root() / rel_path
    assert full_path.is_file(), f"Missing YAML file at {full_path}"
    with full_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict), f"Expected YAML mapping in {full_path}"
    return data


def _load_dependabot_config() -> dict[str, Any]:
    """Load and parse .github/dependabot.yml."""
    return _load_yaml_mapping(Path(".github/dependabot.yml"))


def _load_ci_workflow() -> dict[str, Any]:
    """Load and parse .github/workflows/ci.yml."""
    return _load_yaml_mapping(Path(".github/workflows/ci.yml"))


def _get_gh_actions_groups() -> dict[str, Any]:
    """Return the groups dictionary for the github-actions ecosystem."""
    config = _load_dependabot_config()
    gh_actions = next(
        entry for entry in config["updates"] if entry.get("package-ecosystem") == "github-actions"
    )
    assert gh_actions.get("directory") == "/"
    groups = gh_actions.get("groups")
    assert isinstance(
        groups,
        dict,
    ), "github-actions entry must define dependency groups"
    return groups


def test_dependabot_config_structure_and_groups() -> None:
    """Validate Dependabot ecosystems and github-actions/cargo/pip groups (#596, #597, #729)."""
    config = _load_dependabot_config()
    assert config.get("version") == 2
    updates = config.get("updates")
    assert isinstance(updates, list)
    by_eco_dir = {
        (entry.get("package-ecosystem"), entry.get("directory")): entry
        for entry in updates
        if isinstance(entry, dict)
    }
    assert {eco for eco, _ in by_eco_dir} == {"cargo", "github-actions", "pip"}
    assert ("cargo", "/findfmt_rs") in by_eco_dir
    assert ("cargo", "/findfmt_rs/fuzz") in by_eco_dir
    cargo_groups = by_eco_dir[("cargo", "/findfmt_rs")]["groups"]
    assert cargo_groups["dev-dependencies"] == {
        "applies-to": "security-updates",
        "patterns": ["proptest*"],
    }
    assert cargo_groups["production-dependencies"] == {
        "applies-to": "security-updates",
        "exclude-patterns": ["proptest*"],
        "patterns": ["*"],
    }
    fuzz_groups = by_eco_dir[("cargo", "/findfmt_rs/fuzz")]["groups"]
    assert fuzz_groups["fuzz-dependencies"] == {
        "applies-to": "security-updates",
        "patterns": ["*"],
    }
    pip_groups = by_eco_dir[("pip", "/")]["groups"]
    assert pip_groups["dev-dependencies"]["dependency-type"] == "development"
    assert pip_groups["production-dependencies"]["dependency-type"] == "production"
    groups = _get_gh_actions_groups()
    for group_name, sample_action in (
        ("codeql-action", "github/codeql-action/init"),
        ("actions", "actions/checkout"),
        ("docker", "docker/build-push-action"),
        ("clusterfuzzlite", "google/clusterfuzzlite/actions/build_fuzzers"),
        ("rust-cache", "Swatinem/rust-cache"),
        ("rust-toolchain", "dtolnay/rust-toolchain"),
        ("trivy", "aquasecurity/trivy-action"),
    ):
        assert group_name in groups
        patterns = groups[group_name].get("patterns")
        assert isinstance(patterns, list)
        assert any(fnmatch.fnmatch(sample_action, pat) for pat in patterns)


def test_dependabot_covers_workflow_codeql_actions() -> None:
    """Assert all CodeQL action steps used across workflows match the group pattern."""
    codeql_patterns = _get_gh_actions_groups()["codeql-action"]["patterns"]
    workflow_files = list((_repo_root() / ".github" / "workflows").glob("*.yml"))
    assert workflow_files
    codeql_uses: set[str] = set()
    for wf in workflow_files:
        for line in wf.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("uses:") and "github/codeql-action" in stripped:
                action_ref = stripped.split("uses:")[1].strip().split("@")[0].split("#")[0].strip()
                codeql_uses.add(action_ref)

    assert codeql_uses
    for action in codeql_uses:
        assert any(fnmatch.fnmatch(action, pat) for pat in codeql_patterns)


def test_ci_dependency_smoke_matrix_structure_and_steps() -> None:
    """Validate dependency smoke matrix job configuration and steps in CI workflow (#771)."""
    ci = _load_ci_workflow()
    assert ci["jobs"]["deps-container"]["needs"] == "quality-gate"
    assert ci["jobs"]["deps-container"]["uses"] == "./.github/workflows/_ci-deps-container.yml"
    deps_wf = _load_yaml_mapping(Path(".github/workflows/_ci-deps-container.yml"))
    job = deps_wf["jobs"]["dependency-smoke-matrix"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job["strategy"]["fail-fast"] is False
    includes = job["strategy"]["matrix"]["include"]
    combinations = {(inc.get("resolution"), inc.get("prerelease")) for inc in includes}
    assert combinations == {("lowest-direct", "disallow"), ("highest", "allow")}
    steps = job["steps"]
    uv_step = next(s for s in steps if "astral-sh/setup-uv" in s.get("uses", ""))
    assert uv_step.get("with", {}).get("enable-cache") is True
    py_step = next(s for s in steps if "actions/setup-python" in s.get("uses", ""))
    assert str(py_step.get("with", {}).get("python-version")) == "3.11"
    install_run = next(s for s in steps if "Install Dependencies" in s.get("name", "")).get("run", "")
    assert "--resolution ${{ matrix.resolution }}" in install_run
    assert "--prerelease ${{ matrix.prerelease }}" in install_run
    diag_step = next(s for s in steps if "Capture Dependency Tree" in s.get("name", ""))
    assert diag_step.get("if") == "failure()"


def test_ci_hermetic_git_ignore_step() -> None:
    """Validate that CI jobs populate ~/.config/git/ignore before running pytest."""
    jobs = load_ci_suite_jobs()
    for job_name in ("test-matrix", "fallback-test-matrix", "dependency-smoke-matrix"):
        steps = jobs[job_name]["steps"]
        hermetic_idx = next(i for i, s in enumerate(steps) if "Hermeticity" in s.get("name", ""))
        pytest_idx = next(i for i, s in enumerate(steps) if "Run Pytest" in s.get("name", ""))
        assert hermetic_idx < pytest_idx


def test_perf_marker_and_ci_job() -> None:
    """Validate perf marker registration, default deselection, and dedicated CI job (#345)."""
    with (_repo_root() / "pyproject.toml").open("rb") as f:
        data = tomllib.load(f)

    pytest_opts = data["tool"]["pytest"]["ini_options"]
    assert any(m.startswith("perf:") for m in pytest_opts.get("markers", []))
    assert "not perf" in pytest_opts.get("addopts", "")
    perf_wf = _load_yaml_mapping(Path(".github/workflows/perf-and-fuzz.yml"))
    perf_steps = perf_wf["jobs"]["perf-tests"]["steps"]
    assert any("pytest -m perf" in str(s.get("run", "")) for s in perf_steps)


def test_local_runner_covers_supported_pythons(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Validate local runner Python version list matches classifiers and CI smoke step (#349)."""
    pyproject_path = _repo_root() / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        data = tomllib.load(f)

    prefix = "Programming Language :: Python :: "
    classifier_versions = {
        c.removeprefix(prefix)
        for c in data["project"]["classifiers"]
        if isinstance(c, str) and c.startswith(prefix + "3.") and c.removeprefix(prefix)[2:].isdigit()
    }
    assert set(load_supported_pythons(pyproject_path)) == classifier_versions
    assert verify_quality.main(["--list"], repo_root=_repo_root()) == 0
    listed_versions = set(
        re.findall(r"py(3\.\d+)\s+\(python=3\.\d+\)", capsys.readouterr().out),
    )
    assert listed_versions == classifier_versions
    qg_runs = [str(s.get("run", "")) for s in _load_ci_workflow()["jobs"]["quality-gate"]["steps"]]
    assert "uv run python tools/verify_quality.py --list" in qg_runs
    assert "uv run python tools/verify_quality.py" in qg_runs
    assert "uv run ruff check" not in qg_runs


def test_ci_fail_fast_policy_across_gating_and_diagnostic_matrices() -> None:
    """Validate gating OS/Python matrices fail fast while diagnostic matrices do not (#689)."""
    ci_jobs = load_ci_suite_jobs()
    assert ci_jobs["packaging-smoke-test"]["strategy"]["fail-fast"] is True
    assert ci_jobs["test-matrix"]["strategy"]["fail-fast"] is True
    assert ci_jobs["fallback-test-matrix"]["strategy"]["fail-fast"] is True
    assert ci_jobs["dependency-smoke-matrix"]["strategy"]["fail-fast"] is False
    pytest_step = next(s for s in ci_jobs["test-matrix"]["steps"] if "Run Pytest" in s.get("name", ""))
    assert pytest_step.get("continue-on-error") == "${{ matrix.experimental || false }}"
    dep_wf = _load_yaml_mapping(Path(".github/workflows/dependency-matrix.yml"))
    assert dep_wf["jobs"]["dependency-matrix"]["strategy"]["fail-fast"] is False
    cflite_wf = _load_yaml_mapping(Path(".github/workflows/cflite.yml"))
    assert cflite_wf["jobs"]["fuzzing"]["strategy"]["fail-fast"] is False


def test_github_actions_pins_use_exact_semver_comments() -> None:
    """Verify official actions/* SHA pins document exact vX.Y.Z tags, not floating # vN tags."""
    workflows_dir = _repo_root() / ".github" / "workflows"
    official_actions_re = re.compile(r"\buses:\s*actions/")
    actions_pin_re = re.compile(
        r"\buses:\s*actions/[\w.-]+@[0-9a-f]{40}\s+#\s*v\d+\.\d+\.\d+\s*$",
    )
    violations: list[str] = []
    for wf_path in sorted(workflows_dir.glob("*.yml")):
        for line_no, line in enumerate(wf_path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.lstrip().startswith("#") or not official_actions_re.search(line):
                continue

            if not actions_pin_re.search(line):
                violations.append(f"{wf_path.name}:{line_no}: {line.strip()}")

    assert not violations, (
        "Official actions/* pins must use 40-char SHAs with exact '# vX.Y.Z' comments:\n"
        + "\n".join(violations)
    )
