"""Unit tests for the CI Gate fan-in job and Mergify check consolidation (#731)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.unit.conftest import CHECKOUT_SHA_RE, load_ci_suite_jobs

EXPECTED_UPSTREAM_ENV_MAP: dict[str, str] = {
    "quality-gate": "QUALITY_GATE_RESULT",
    "packaging": "PACKAGING_RESULT",
    "deps-container": "DEPS_CONTAINER_RESULT",
    "tests": "TESTS_RESULT",
}


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_yaml_mapping(rel_path: str) -> dict[str, Any]:
    """Load and parse a YAML mapping relative to the repository root."""
    full_path = _repo_root() / rel_path
    with full_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)

    assert isinstance(data, dict), f"Expected YAML mapping in {full_path}"
    return data


def _ci_gate_step() -> dict[str, Any]:
    """Validate sparse script checkout and return the verification step from `ci-gate` in `ci.yml`."""
    ci_jobs = _load_yaml_mapping(".github/workflows/ci.yml")["jobs"]
    gate = ci_jobs["ci-gate"]
    steps = gate.get("steps")
    assert isinstance(steps, list)
    assert len(steps) == 2
    checkout = steps[0]
    assert isinstance(checkout, dict)
    assert CHECKOUT_SHA_RE.fullmatch(str(checkout.get("uses", ""))) is not None
    assert checkout.get("with") == {
        "fetch-depth": 1,
        "persist-credentials": False,
        "sparse-checkout": "tools/workflows",
    }
    step = steps[1]
    assert isinstance(step, dict)
    assert step.get("run") == "./tools/workflows/verify_ci_gate.sh"
    return step


def test_ci_gate_job_structure_and_upstream_coverage() -> None:
    """Verify ci-gate depends on every sibling ci.yml job and binds results safely via env (#731)."""
    ci_jobs = _load_yaml_mapping(".github/workflows/ci.yml")["jobs"]
    assert "ci-gate" in ci_jobs
    upstream_jobs = {job_id for job_id in ci_jobs if job_id != "ci-gate"}
    assert upstream_jobs == set(EXPECTED_UPSTREAM_ENV_MAP)
    gate = ci_jobs["ci-gate"]
    assert gate.get("name") == "CI Gate"
    assert gate.get("if") == "always()"
    assert gate.get("runs-on") == "ubuntu-latest"
    assert gate.get("timeout-minutes") == 5
    assert set(gate.get("needs", [])) == upstream_jobs
    suite_jobs = load_ci_suite_jobs()
    assert suite_jobs["test-matrix"].get("continue-on-error") == "${{ matrix.experimental || false }}"
    step = _ci_gate_step()
    env_map = step.get("env")
    assert isinstance(env_map, dict)
    expected_exprs = {
        env_var: f"${{{{ needs.{job_id}.result }}}}" for job_id, env_var in EXPECTED_UPSTREAM_ENV_MAP.items()
    }
    assert env_map == expected_exprs
    run_script = str(step.get("run", ""))
    assert "${{" not in run_script, "ci-gate shell script must read env vars, never raw ${{ }} expressions"


def _resolve_bash_executable() -> str:
    """Resolve a non-WSL bash executable, preferring Git Bash on Windows."""
    if sys.platform == "win32":
        for env_key, default_dir in (
            ("ProgramFiles", r"C:\Program Files"),
            ("ProgramW6432", r"C:\Program Files"),
        ):
            git_bash = Path(os.environ.get(env_key, default_dir)) / "Git" / "bin" / "bash.exe"
            if git_bash.is_file():
                return str(git_bash)

        pytest.skip("Git Bash not installed on this Windows host")

    resolved = shutil.which("bash")
    assert resolved is not None, "Expected bash on POSIX host"
    return resolved


@pytest.mark.parametrize(
    ("overrides", "expected_rc", "expected_errors"),
    [
        ({}, 0, ()),
        (
            {"TESTS_RESULT": "failure"},
            1,
            ("Upstream job 'tests' finished with result 'failure'.",),
        ),
        (
            {"PACKAGING_RESULT": "cancelled"},
            1,
            ("Upstream job 'packaging' finished with result 'cancelled'.",),
        ),
        (
            {"QUALITY_GATE_RESULT": "skipped", "DEPS_CONTAINER_RESULT": "failure"},
            1,
            (
                "Upstream job 'quality-gate' finished with result 'skipped'.",
                "Upstream job 'deps-container' finished with result 'failure'.",
            ),
        ),
    ],
)
def test_ci_gate_shell_script_enforces_all_upstream_results(
    overrides: dict[str, str],
    expected_rc: int,
    expected_errors: tuple[str, ...],
) -> None:
    """Execute ci-gate bash script across success, failure, cancelled, and skipped states (#731)."""
    _ci_gate_step()
    script_path = (_repo_root() / "tools" / "workflows" / "verify_ci_gate.sh").as_posix()
    env = {
        **os.environ,
        **dict.fromkeys(EXPECTED_UPSTREAM_ENV_MAP.values(), "success"),
        **overrides,
    }
    proc = subprocess.run(
        [_resolve_bash_executable(), script_path],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == expected_rc
    for job_id in EXPECTED_UPSTREAM_ENV_MAP:
        assert f"{job_id}: " in proc.stdout

    if expected_rc == 0:
        assert "::error" not in proc.stdout
    else:
        for err_fragment in expected_errors:
            assert f"::error title=CI Gate failed::{err_fragment}" in proc.stdout


def test_mergify_consolidates_ci_checks_behind_ci_gate() -> None:
    """Verify .github/mergify.yml gates on CI Gate + perf-and-fuzz jobs without per-cell checks (#731)."""
    mergify = _load_yaml_mapping(".github/mergify.yml")
    perf_jobs = _load_yaml_mapping(".github/workflows/perf-and-fuzz.yml")["jobs"]
    expected_perf_checks = {f"check-success = {job['name']}" for job in perf_jobs.values()}
    retired_prefixes = (
        "check-success = Code Quality & Gatekeeping",
        "check-success = Package Metadata & Wheel Contents",
        "check-success = Container Smoke Test",
        "check-success = Dependency Smoke Matrix (",
        "check-success = Test (",
        "check-success = Pure-Python Fallback Test (",
        "check-success = Packaging Smoke Test (",
    )
    default_queue = mergify["queue_rules"][0]
    for cond_key in ("queue_conditions", "merge_conditions"):
        conds = default_queue[cond_key]
        str_conds = {c for c in conds if isinstance(c, str)}
        assert "check-success = CI Gate" in str_conds
        assert expected_perf_checks <= str_conds
        assert not [c for c in str_conds if c.startswith(retired_prefixes)]

    pr_rules = {str(r["name"]): r for r in mergify["pull_request_rules"]}
    for rule_name in (
        "Automatic merge queue for Renovate and pre-commit.ci bot PRs",
        "Automatic merge queue for approved or automerge-labeled PRs",
    ):
        conds = pr_rules[rule_name]["conditions"]
        assert "check-success = CI Gate" in conds
        assert "check-success = Code Quality & Gatekeeping" not in conds
