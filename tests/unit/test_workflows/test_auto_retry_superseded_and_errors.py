"""Tests for `tools.workflows.auto_retry` superseded pagination, cross-fork runs, and errors (#820)."""

from __future__ import annotations

import pytest

from tests.unit.test_workflows.test_auto_retry_workflow import (
    FakeAutoRetrySetup,
    run_auto_retry,
    single_failed_job_page,
)


def _edge_scenarios() -> dict[str, FakeAutoRetrySetup]:
    """Build superseded-run pagination, cross-fork, empty-annotation, and error scenarios."""
    return {
        "startup_failure_skip": FakeAutoRetrySetup(
            workflow_run_pages=[None],
            job_pages=[{"jobs": [{"conclusion": "startup_failure", "steps": []}]}],
        ),
        "empty_annotations_and_clean_log_skip": FakeAutoRetrySetup(
            annotations={"707": None},
            job_pages=single_failed_job_page(707),
        ),
        "non_list_jobs_skip": FakeAutoRetrySetup(
            workflow_run_pages=["non-list-runs"],
            job_pages={},
        ),
        "superseded_on_second_page_skip": FakeAutoRetrySetup(
            workflow_run_pages=[
                [
                    {"id": 503, "head_repository": {"id": 999}},
                    {"id": 502, "head_repository": {"id": 888}},
                ],
                [
                    {"id": 501, "head_repository": {"id": 111}},
                    {"id": 500, "head_repository": {"id": 111}},
                ],
            ],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "cross_fork_same_branch_rerun": FakeAutoRetrySetup(
            workflow_run_pages=[
                [
                    {"id": 502, "head_repository": {"id": 999}},
                    {"id": 501, "head_repository": None},
                ],
                [],
            ],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "gh_error": FakeAutoRetrySetup(job_pages=[], fail_rc=7),
    }


def test_auto_retry_superseded_pagination_cross_fork_and_gh_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify multi-page superseded detection, cross-fork reruns, and gh failure propagation."""
    runs = {name: run_auto_retry(s, monkeypatch, capsys) for name, s in _edge_scenarios().items()}
    expected_cmd = [
        "gh",
        "run",
        "rerun",
        "500",
        "--failed",
        "--repo",
        "bdperkin/findfmt",
    ]
    expected_reruns = {
        "startup_failure_skip": [],
        "empty_annotations_and_clean_log_skip": [],
        "non_list_jobs_skip": [],
        "superseded_on_second_page_skip": [],
        "cross_fork_same_branch_rerun": [expected_cmd],
    }
    for name, expected in expected_reruns.items():
        rc, _, err, reruns, _, slept = runs[name]
        assert rc == 0, f"{name} failed: {err}"
        assert reruns == expected, f"Unexpected reruns for {name}: {reruns}"
        assert slept == []

    assert runs["empty_annotations_and_clean_log_skip"][4] == ["707"]
    assert runs["non_list_jobs_skip"][4] == []
    rc_err, _, stderr_err, reruns_err, _, _ = runs["gh_error"]
    assert rc_err == 7
    assert "gh: HTTP 503" in stderr_err
    assert reruns_err == []
