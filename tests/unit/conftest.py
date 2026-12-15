"""Shared helpers for unit tests inspecting repository YAML and workflow script invocations."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKOUT_SHA_RE = re.compile(r"^actions/checkout@[0-9a-f]{40}$")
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


def assert_sparse_workflow_scripts_checkout(
    job: dict[str, Any],
    expected_module: str,
) -> dict[str, Any]:
    """Verify `job` sparse-checks out `tools/workflows` and runs `python3 -m <expected_module>`."""
    steps = job.get("steps", [])
    assert len(steps) == 2, f"Expected [checkout, script] steps, got {len(steps)}"
    checkout = steps[0]
    assert "if" not in checkout, "Workflow helper checkout must not be conditionally skipped"
    assert "continue-on-error" not in checkout, "Workflow helper checkout must fail the job on error"
    assert CHECKOUT_SHA_RE.fullmatch(str(checkout.get("uses", ""))) is not None
    checkout_with = checkout.get("with", {})
    assert isinstance(checkout_with, dict)
    assert checkout_with.get("fetch-depth") == 1
    assert checkout_with.get("persist-credentials") is False
    assert checkout_with.get("sparse-checkout") == "tools/workflows"
    assert "ref" not in checkout_with, "Workflow helper checkout must never override default ref"
    assert "repository" not in checkout_with, "Workflow helper checkout must never target untrusted repos"
    script_step = steps[1]
    assert "uses" not in script_step
    run_cmd = str(script_step.get("run", "")).strip()
    assert "${{" not in run_cmd, "Untrusted inputs must be passed via env:, never interpolated in run:"
    assert run_cmd == f"python3 -m {expected_module}"
    return script_step
