"""Unit tests for modular CI workflow decomposition, line ceilings, and orchestration (#771)."""

from __future__ import annotations

from tools.quality_targets import WORKFLOW_FILES

from tests.unit.conftest import (
    CI_SUBWORKFLOW_PATHS,
    CI_WORKFLOW_PATHS,
    REPO_ROOT,
    load_ci_suite_jobs,
    load_repo_yaml,
)


def test_ci_modular_workflow_decomposition_and_line_limits() -> None:
    """Verify ci.yml orchestrates reusable _ci-*.yml workflows with each CI workflow < 300 lines (#771)."""
    assert set(CI_WORKFLOW_PATHS) <= set(WORKFLOW_FILES)
    for wf_rel in CI_WORKFLOW_PATHS:
        wf_path = REPO_ROOT / wf_rel
        line_count = len(wf_path.read_text(encoding="utf-8").splitlines())
        assert line_count < 300, f"{wf_rel} has {line_count} lines (must stay < 300 lines)"

    ci_wf = load_repo_yaml(".github/workflows/ci.yml")
    assert ci_wf.get("name") == "CI"
    assert ci_wf.get("permissions") == {"contents": "read"}
    ci_jobs = ci_wf["jobs"]

    expected_calls = {
        "packaging": (
            "./.github/workflows/_ci-packaging.yml",
            {"package-check", "packaging-smoke-test"},
        ),
        "deps-container": (
            "./.github/workflows/_ci-deps-container.yml",
            {"container-smoke-test", "dependency-smoke-matrix"},
        ),
        "tests": (
            "./.github/workflows/_ci-tests.yml",
            {"test-matrix", "fallback-test-matrix"},
        ),
    }
    assert set(ci_jobs) == {"quality-gate", *expected_calls, "ci-gate"}

    for caller_id, (expected_uses, expected_subjobs) in expected_calls.items():
        caller = ci_jobs[caller_id]
        assert caller.get("needs") == "quality-gate"
        assert caller.get("permissions") == {"contents": "read"}
        assert caller.get("uses") == expected_uses
        assert "timeout-minutes" not in caller

        sub_rel = expected_uses.removeprefix("./")
        assert sub_rel in CI_SUBWORKFLOW_PATHS
        sub_wf = load_repo_yaml(sub_rel)
        triggers = sub_wf.get("on", sub_wf.get(True, {}))
        assert "workflow_call" in triggers
        assert len(triggers) == 1
        assert sub_wf.get("permissions") == {"contents": "read"}
        assert set(sub_wf["jobs"]) == expected_subjobs
        for sub_id, sub_job in sub_wf["jobs"].items():
            assert isinstance(sub_job.get("timeout-minutes"), int), f"{sub_rel}:{sub_id} missing timeout"

    assert ci_jobs["tests"].get("secrets") == {"CODECOV_TOKEN": "${{ secrets.CODECOV_TOKEN }}"}
    tests_wf = load_repo_yaml(".github/workflows/_ci-tests.yml")
    tests_on = tests_wf.get("on", tests_wf.get(True, {}))
    assert tests_on["workflow_call"]["secrets"] == {"CODECOV_TOKEN": {"required": False}}

    suite_jobs = load_ci_suite_jobs()
    assert {
        "quality-gate",
        "package-check",
        "packaging-smoke-test",
        "container-smoke-test",
        "dependency-smoke-matrix",
        "test-matrix",
        "fallback-test-matrix",
        "ci-gate",
    } <= set(suite_jobs)
