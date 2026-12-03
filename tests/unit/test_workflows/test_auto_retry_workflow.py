"""Tests for `tools.workflows.auto_retry` timeout and fail-fast retry guards (#624, #689, #771)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from tools.workflows import auto_retry

RunOutcome = tuple[int, str, str, list[list[str]], list[str]]


@dataclass(frozen=True)
class FakeAutoRetrySetup:
    """Synthetic GitHub Actions REST state for testing `tools.workflows.auto_retry`."""

    job_pages: Any
    workflow_runs: list[Any] = field(default_factory=list)
    workflow_run_pages: list[Any] = field(default_factory=list)
    annotations: dict[str, Any] = field(default_factory=dict)
    run_id: str = "500"
    workflow_id: str = "10"
    head_branch: str = "feat/demo"
    head_repo_id: str = "111"
    run_event: str = "pull_request"
    fail_rc: int = 0


def _run_auto_retry(
    setup: FakeAutoRetrySetup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> RunOutcome:
    """Execute `auto_retry.main()` in-process against synthetic `gh` subprocess responses."""
    reruns: list[list[str]] = []
    queried_annotations: list[str] = []
    run_pages = setup.workflow_run_pages or [setup.workflow_runs]

    def _fake_run(
        cmd: list[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        assert cmd[0] == "gh", f"Unexpected command: {cmd}"
        assert kwargs.get("input") is None
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("check") is False
        if setup.fail_rc:
            return subprocess.CompletedProcess(cmd, setup.fail_rc, stdout="", stderr="gh: HTTP 503")

        if cmd[1:3] == ["run", "rerun"]:
            reruns.append([str(part) for part in cmd])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        endpoint = cmd[-1]
        if "/check-runs/" in endpoint:
            job_id = endpoint.split("/check-runs/", 1)[1].split("/", 1)[0]
            queried_annotations.append(job_id)
            pages = setup.annotations.get(job_id, [[]])
            stdout = "" if pages is None else json.dumps(pages)
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        if "/workflows/" in endpoint:
            page_idx = int(parse_qs(urlparse(endpoint).query).get("page", ["1"])[0]) - 1
            raw_page = run_pages[page_idx] if page_idx < len(run_pages) else []
            payload = "" if raw_page is None else json.dumps({"workflow_runs": raw_page})
            return subprocess.CompletedProcess(cmd, 0, stdout=payload, stderr="")

        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(setup.job_pages), stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setenv("GH_TOKEN", "test-token")
    monkeypatch.setenv("GH_REPO", "bdperkin/findfmt")
    monkeypatch.setenv("RUN_ID", setup.run_id)
    monkeypatch.setenv("WORKFLOW_ID", setup.workflow_id)
    monkeypatch.setenv("HEAD_BRANCH", setup.head_branch)
    monkeypatch.setenv("HEAD_REPO_ID", setup.head_repo_id)
    monkeypatch.setenv("RUN_EVENT", setup.run_event)
    capsys.readouterr()
    rc = auto_retry.main()
    captured = capsys.readouterr()
    return rc, captured.out, captured.err, reruns, queried_annotations


def _scenario_definitions() -> dict[str, FakeAutoRetrySetup]:
    """Build synthetic scenarios exercising timeout retries, fail-fast skips, and superseded runs."""
    return {
        "queue_timeout_rerun": FakeAutoRetrySetup(
            workflow_runs=[None, {"id": 500}, {"id": 499}],
            job_pages=[
                None,
                {
                    "jobs": [
                        None,
                        {"conclusion": "success", "steps": [None, {"conclusion": "success"}]},
                        {"conclusion": "failure", "steps": [{"conclusion": "cancelled"}]},
                    ],
                },
            ],
        ),
        "step_timeout_detached_branch": FakeAutoRetrySetup(
            head_branch="",
            annotations={
                "701": [
                    None,
                    [
                        None,
                        {"annotation_level": "notice", "message": "queue info"},
                        {
                            "annotation_level": "failure",
                            "message": "The action 'Run Pytest' has timed out after 15 minutes.",
                        },
                    ],
                ],
            },
            job_pages=[
                {
                    "jobs": [
                        {"id": 701, "conclusion": "failure", "steps": [{"conclusion": "failure"}]},
                        {"id": 702, "conclusion": "cancelled", "steps": []},
                    ],
                },
            ],
        ),
        "deterministic_failure_with_fail_fast_cancels": FakeAutoRetrySetup(
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            annotations={
                "703": [[{"annotation_level": "failure", "message": "Process completed with exit code 1."}]],
            },
            job_pages=[
                {
                    "jobs": [
                        {
                            "id": 703,
                            "conclusion": "failure",
                            "steps": [{"conclusion": "success"}, {"conclusion": "failure"}],
                        },
                        {"id": 704, "conclusion": "cancelled", "steps": []},
                    ],
                },
            ],
        ),
        "mixed_failure_and_timeout_skip": FakeAutoRetrySetup(
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            annotations={
                "705": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "The action 'Cleanup' has timed out after 5 minutes.",
                        },
                    ],
                ],
            },
            job_pages=[
                {
                    "jobs": [
                        {
                            "id": 705,
                            "conclusion": "failure",
                            "steps": [{"conclusion": "failure"}, {"conclusion": "failure"}],
                        },
                    ],
                },
            ],
        ),
        "cancelled_job_with_failed_step_skip": FakeAutoRetrySetup(
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            annotations={
                "706": [[{"annotation_level": "failure", "message": "Process completed with exit code 1."}]],
            },
            job_pages=[
                {
                    "jobs": [
                        {
                            "id": 706,
                            "conclusion": "cancelled",
                            "steps": [{"conclusion": "failure"}, {"conclusion": "cancelled"}],
                        },
                    ],
                },
            ],
        ),
        "startup_failure_skip": FakeAutoRetrySetup(
            workflow_run_pages=[None],
            job_pages=[{"jobs": [{"conclusion": "startup_failure", "steps": []}]}],
        ),
        "empty_annotations_skip": FakeAutoRetrySetup(
            annotations={"707": None},
            job_pages=[
                {
                    "jobs": [
                        {"id": 707, "conclusion": "failure", "steps": [{"conclusion": "failure"}]},
                    ],
                },
            ],
        ),
        "non_list_jobs_skip": FakeAutoRetrySetup(
            workflow_run_pages=["non-list-runs"],
            job_pages={},
        ),
        "superseded_run_skip": FakeAutoRetrySetup(
            workflow_runs=[
                {"id": 501, "head_repository": {"id": 111}},
                {"id": 500, "head_repository": {"id": 111}},
            ],
            job_pages=[{"jobs": [{"conclusion": "cancelled", "steps": []}]}],
        ),
        "superseded_on_second_page_skip": FakeAutoRetrySetup(
            workflow_run_pages=[
                [{"id": 503, "head_repository": {"id": 999}}, {"id": 502, "head_repository": {"id": 888}}],
                [{"id": 501, "head_repository": {"id": 111}}, {"id": 500, "head_repository": {"id": 111}}],
            ],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "cross_fork_same_branch_rerun": FakeAutoRetrySetup(
            workflow_run_pages=[
                [{"id": 502, "head_repository": {"id": 999}}, {"id": 501, "head_repository": None}],
                [],
            ],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "gh_error": FakeAutoRetrySetup(job_pages=[], fail_rc=7),
    }


def test_auto_retry_reruns_timeouts_and_skips_deterministic_or_superseded_runs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify timeouts rerun while fail-fast step failures and superseded runs do not (#689, #771)."""
    scenarios = _scenario_definitions()
    runs = {name: _run_auto_retry(setup, monkeypatch, capsys) for name, setup in scenarios.items()}

    expected_cmd = ["gh", "run", "rerun", "500", "--failed", "--repo", "bdperkin/findfmt"]
    expected_reruns = {
        "queue_timeout_rerun": [expected_cmd],
        "step_timeout_detached_branch": [expected_cmd],
        "deterministic_failure_with_fail_fast_cancels": [],
        "mixed_failure_and_timeout_skip": [],
        "cancelled_job_with_failed_step_skip": [],
        "startup_failure_skip": [],
        "empty_annotations_skip": [],
        "non_list_jobs_skip": [],
        "superseded_run_skip": [],
        "superseded_on_second_page_skip": [],
        "cross_fork_same_branch_rerun": [expected_cmd],
    }
    for scenario_name, expected in expected_reruns.items():
        rc, _, err, reruns, _ = runs[scenario_name]
        assert rc == 0, f"{scenario_name} failed: {err}"
        assert reruns == expected, f"Unexpected reruns for {scenario_name}: {reruns}"

    assert runs["empty_annotations_skip"][4] == ["707"]
    assert runs["non_list_jobs_skip"][4] == []

    rc_err, _, stderr_err, reruns_err, _ = runs["gh_error"]
    assert rc_err == 7
    assert "gh: HTTP 503" in stderr_err
    assert reruns_err == []
