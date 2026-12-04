"""Tests for `tools.workflows.auto_retry` timeout, step-window, and fail-fast guards (#689, #771, #820)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from tools.workflows import auto_retry

RunOutcome = tuple[int, str, str, list[list[str]], list[str], list[float]]
DEFAULT_RATE_LIMIT: dict[str, Any] = {"resources": {"core": {"remaining": 900, "reset": 1_600}}}


@dataclass(frozen=True)
class FakeAutoRetrySetup:
    """Synthetic GitHub Actions REST state for testing `tools.workflows.auto_retry`."""

    job_pages: Any
    workflow_runs: list[Any] = field(default_factory=list)
    workflow_run_pages: list[Any] = field(default_factory=list)
    post_sleep_workflow_runs: list[Any] | None = None
    annotations: dict[str, Any] = field(default_factory=dict)
    job_logs: dict[str, str] = field(default_factory=dict)
    rate_limits: list[Any] = field(default_factory=lambda: [DEFAULT_RATE_LIMIT])
    run_id: str = "500"
    workflow_id: str = "10"
    head_branch: str = "feat/demo"
    head_repo_id: str = "111"
    run_event: str = "pull_request"
    fail_rc: int = 0
    rerun_outcomes: list[tuple[int, str]] = field(default_factory=list)


def single_failed_job_page(
    job_id: int,
    conclusion: str = "failure",
    *,
    step_extra: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build a one-job `/jobs` response page with a single failing step."""
    step: dict[str, Any] = {"conclusion": "failure", **(step_extra or {})}
    return [{"jobs": [{"id": job_id, "conclusion": conclusion, "steps": [step]}]}]


def _apply_run_env(setup: FakeAutoRetrySetup, monkeypatch: pytest.MonkeyPatch) -> None:
    """Populate GitHub Actions environment variables for `auto_retry.main()`."""
    for key, val in (
        ("GH_TOKEN", "test-token"),
        ("GH_REPO", "bdperkin/findfmt"),
        ("RUN_ID", setup.run_id),
        ("WORKFLOW_ID", setup.workflow_id),
        ("HEAD_BRANCH", setup.head_branch),
        ("HEAD_REPO_ID", setup.head_repo_id),
        ("RUN_EVENT", setup.run_event),
    ):
        monkeypatch.setenv(key, val)


def _fake_rerun_process(
    cmd: list[str],
    reruns: list[list[str]],
    outcomes: list[tuple[int, str]],
) -> subprocess.CompletedProcess[str]:
    """Record a `gh run rerun` invocation and return its configured `CompletedProcess`."""
    reruns.append([str(part) for part in cmd])
    if not outcomes:
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    rc_out, err_out = outcomes[min(len(reruns) - 1, len(outcomes) - 1)]
    return subprocess.CompletedProcess(cmd, rc_out, stdout="", stderr=err_out)


def run_auto_retry(
    setup: FakeAutoRetrySetup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> RunOutcome:
    """Execute `auto_retry.main()` in-process with an advancing fake clock."""
    reruns: list[list[str]] = []
    queried_annotations: list[str] = []
    slept: list[float] = []
    current_now = 1_000.0
    rate_idx = 0

    def _sleep(seconds: float) -> None:
        nonlocal current_now
        slept.append(seconds)
        current_now += seconds

    def _fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal rate_idx
        assert cmd[0] == "gh", f"Unexpected command: {cmd}"
        assert kwargs.get("input") is None
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("check") is False
        if setup.fail_rc:
            return subprocess.CompletedProcess(cmd, setup.fail_rc, stdout="", stderr="gh: HTTP 503")

        if cmd[1:3] == ["run", "rerun"]:
            return _fake_rerun_process(cmd, reruns, setup.rerun_outcomes)

        endpoint = cmd[-1]
        if endpoint == "rate_limit":
            chosen = setup.rate_limits[min(rate_idx, len(setup.rate_limits) - 1)]
            rate_idx += 1
            if chosen == "SECONDARY_RATE_LIMIT_ERR":
                return subprocess.CompletedProcess(
                    cmd,
                    1,
                    stdout="",
                    stderr="gh: You have exceeded a secondary rate limit (HTTP 403)",
                )

            stdout = "" if chosen is None else json.dumps(chosen)
        elif endpoint.endswith("/logs"):
            assert "--allow-escape-sequences" in cmd
            job_id = endpoint.split("/actions/jobs/", 1)[1].split("/", 1)[0]
            stdout = setup.job_logs.get(job_id, "")
        elif "/check-runs/" in endpoint:
            job_id = endpoint.split("/check-runs/", 1)[1].split("/", 1)[0]
            queried_annotations.append(job_id)
            pages = setup.annotations.get(job_id, [[]])
            stdout = "" if pages is None else json.dumps(pages)
        elif "/workflows/" in endpoint:
            active_runs = (
                [setup.post_sleep_workflow_runs]
                if slept and setup.post_sleep_workflow_runs is not None
                else (setup.workflow_run_pages or [setup.workflow_runs])
            )
            page_idx = int(parse_qs(urlparse(endpoint).query).get("page", ["1"])[0]) - 1
            raw_page = active_runs[page_idx] if page_idx < len(active_runs) else []
            stdout = "" if raw_page is None else json.dumps({"workflow_runs": raw_page})
        else:
            stdout = json.dumps(setup.job_pages)

        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    _apply_run_env(setup, monkeypatch)
    capsys.readouterr()
    rc = auto_retry.main(now_fn=lambda: current_now, sleep_fn=_sleep)
    captured = capsys.readouterr()
    return rc, captured.out, captured.err, reruns, queried_annotations, slept


def _core_scenarios() -> dict[str, FakeAutoRetrySetup]:
    """Build timeout, fail-fast, step-log windowing, and pagination scenarios."""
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
        "step_timeout_and_companion_cancel_rerun": FakeAutoRetrySetup(
            head_branch="",
            annotations={
                "701": [
                    None,
                    [
                        None,
                        {"annotation_level": "notice", "message": "queue info"},
                        {
                            "annotation_level": "failure",
                            "message": "The job has exceeded the maximum execution time of 20m0s",
                        },
                        {"annotation_level": "failure", "message": "The operation was canceled."},
                    ],
                ],
            },
            job_pages=[
                {
                    "jobs": [
                        {"id": 701, "conclusion": "cancelled", "steps": [{"conclusion": "failure"}]},
                        {"id": 702, "conclusion": "cancelled", "steps": []},
                    ],
                },
            ],
        ),
        "manual_cancel_only_skip": FakeAutoRetrySetup(
            annotations={
                "710": [[{"annotation_level": "failure", "message": "The operation was cancelled."}]],
            },
            job_pages=single_failed_job_page(710, conclusion="cancelled"),
        ),
        "earlier_step_rate_limit_recovered_then_lint_failed_skip": FakeAutoRetrySetup(
            annotations={
                "711": [[{"annotation_level": "failure", "message": "Process completed with exit code 1."}]],
            },
            job_logs={
                "711": (
                    "2026-12-01T12:00:05Z api rate limit exceeded for installation\n"
                    "2026-12-01T12:00:22Z ruff check failed\n"
                    "2026-12-01T12:00:35Z api rate limit exceeded for installation\n"
                    "2026-12-01T12:00:40Z Post job cleanup.\n"
                    "2026-12-01T12:00:41Z api rate limit exceeded for installation\n"
                ),
            },
            job_pages=single_failed_job_page(
                711,
                step_extra={
                    "started_at": "2026-12-01T07:00:20.000-05:00",
                    "completed_at": "2026-12-01T07:00:30.000-05:00",
                },
            ),
        ),
        "deterministic_annotation_skip": FakeAutoRetrySetup(
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            annotations={"703": [[{"annotation_level": "failure", "message": "Ruff E501 line too long"}]]},
            job_pages=single_failed_job_page(703),
        ),
        "mixed_failure_and_timeout_skip": FakeAutoRetrySetup(
            annotations={
                "705": [[{"annotation_level": "failure", "message": "Action timed out after 5 minutes."}]],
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
        "pytest_log_with_rate_limit_literal_skip": FakeAutoRetrySetup(
            annotations={
                "706": [[{"annotation_level": "failure", "message": "Process completed with exit code 1."}]],
            },
            job_logs={
                "706": f"=== FAILURES ===\n{'x' * 20_000}\nValueError: api rate limit exceeded for user\n",
            },
            job_pages=single_failed_job_page(706),
        ),
        "startup_failure_skip": FakeAutoRetrySetup(
            workflow_run_pages=[None],
            job_pages=[{"jobs": [{"conclusion": "startup_failure", "steps": []}]}],
        ),
        "empty_annotations_and_clean_log_skip": FakeAutoRetrySetup(
            annotations={"707": None},
            job_pages=single_failed_job_page(707),
        ),
        "non_list_jobs_skip": FakeAutoRetrySetup(workflow_run_pages=["non-list-runs"], job_pages={}),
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


def test_auto_retry_timeouts_fail_fast_and_superseded_runs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify timeouts rerun with zero sleep while deterministic or superseded runs skip (#689, #820)."""
    runs = {name: run_auto_retry(s, monkeypatch, capsys) for name, s in _core_scenarios().items()}
    expected_cmd = ["gh", "run", "rerun", "500", "--failed", "--repo", "bdperkin/findfmt"]
    expected_reruns = {
        "queue_timeout_rerun": [expected_cmd],
        "step_timeout_and_companion_cancel_rerun": [expected_cmd],
        "manual_cancel_only_skip": [],
        "earlier_step_rate_limit_recovered_then_lint_failed_skip": [],
        "deterministic_annotation_skip": [],
        "mixed_failure_and_timeout_skip": [],
        "pytest_log_with_rate_limit_literal_skip": [],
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
