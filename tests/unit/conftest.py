"""Shared helpers for unit tests inspecting repository YAML and embedded workflow scripts."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import coverage
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_SUBWORKFLOW_PATHS: tuple[str, ...] = (
    ".github/workflows/_ci-packaging.yml",
    ".github/workflows/_ci-deps-container.yml",
    ".github/workflows/_ci-tests.yml",
)
CI_WORKFLOW_PATHS: tuple[str, ...] = (
    ".github/workflows/ci.yml",
    *CI_SUBWORKFLOW_PATHS,
)


def load_repo_yaml(rel_path: str) -> dict[str, Any]:
    """Load and parse a YAML mapping relative to the repository root."""
    path = REPO_ROOT / rel_path
    assert path.is_file(), f"Missing YAML file at {path}"
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict), f"{rel_path} must parse to a YAML mapping"
    return data


def load_ci_suite_jobs() -> dict[str, Any]:
    """Return merged job definitions across `ci.yml` and its reusable `_ci-*.yml` sub-workflows."""
    merged: dict[str, Any] = {}
    for rel_path in CI_WORKFLOW_PATHS:
        jobs = load_repo_yaml(rel_path).get("jobs", {})
        assert isinstance(jobs, dict)
        overlap = set(merged) & set(jobs)
        assert not overlap, f"Duplicate CI job IDs in {rel_path}: {overlap}"
        merged.update(jobs)

    return merged


def extract_workflow_python_script(rel_path: str, job_name: str) -> str:
    """Extract the inline `python3 - <<'PY'` heredoc from a workflow job's first step."""
    wf = load_repo_yaml(rel_path)
    step = wf["jobs"][job_name]["steps"][0]
    run_script = str(step.get("run", ""))
    assert "${{" not in run_script, "Untrusted inputs must not be interpolated directly in run:"
    lines = run_script.strip().splitlines()
    assert lines[0].strip().startswith("python3 - <<'PY'")
    assert lines[-1].strip() == "PY"
    return "\n".join(lines[1:-1])


def assert_full_script_branch_coverage(cov_data: Path, workflow_py: Path) -> None:
    """Combine child-process coverage files and assert 100.0% statement and branch coverage."""
    cov = coverage.Coverage(
        data_file=str(cov_data),
        branch=True,
        config_file=False,
        include=[str(workflow_py)],
    )
    cov.combine()
    report_buf = io.StringIO()
    total = cov.report(file=report_buf, show_missing=True)
    assert total == 100.0, report_buf.getvalue()
