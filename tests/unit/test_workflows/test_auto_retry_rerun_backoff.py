"""Transient HTTP 5xx backoff and partial-start idempotency tests for `auto_retry` (#841)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.test_workflows.test_auto_retry_workflow import (
    FakeAutoRetrySetup,
    run_auto_retry,
)

if TYPE_CHECKING:
    import pytest

TIMED_OUT_JOBS = [{"jobs": [{"conclusion": "timed_out", "steps": []}]}]


def _rerun_backoff_scenarios() -> dict[str, FakeAutoRetrySetup]:
    """Build transient 502/503/504 backoff, partial-start idempotency, and fail-fast rerun scenarios."""
    return {
        "transient_502_503_504_then_succeeds": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[
                (1, "gh: Server Error (HTTP 502)\n"),
                (1, "gh: HTTP 503: Service Unavailable\n"),
                (1, "gh: HTTP 504: Gateway Timeout\n"),
                (0, ""),
            ],
        ),
        "transient_502_then_already_running_idempotent_success": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[
                (1, "gh: Server Error (HTTP 502)\n"),
                (1, "run 500 cannot be rerun; This workflow is already running\n"),
            ],
        ),
        "transient_502_then_superseded_during_backoff_skips": FakeAutoRetrySetup(
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            post_sleep_workflow_runs=[
                {"id": 501, "head_repository": {"id": 111}},
                {"id": 500, "head_repository": {"id": 111}},
            ],
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[(1, "gh: Server Error (HTTP 502)\n")],
        ),
        "persistent_502_exhausts_four_attempts": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[(1, "gh: Server Error (HTTP 502)\n")],
        ),
        "budget_clamped_and_exhausted_across_preflight_and_rerun": FakeAutoRetrySetup(
            rate_limits=[{"resources": {"core": {"remaining": 5, "reset": 1_592}}}],
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[(1, "gh: Server Error (HTTP 502)\n")],
        ),
        "non_transient_403_fails_fast": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[
                (1, "gh: HTTP 403: Resource not accessible by integration\n"),
            ],
        ),
        "first_attempt_already_running_without_prior_5xx_fails_fast": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[
                (1, "run 500 cannot be rerun; This workflow is already running\n"),
            ],
        ),
        "internal_500_fails_fast": FakeAutoRetrySetup(
            job_pages=TIMED_OUT_JOBS,
            rerun_outcomes=[(1, "gh: HTTP 500: Internal Server Error\n")],
        ),
    }


def test_auto_retry_rerun_transient_5xx_backoff_and_idempotency(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify `gh run rerun --failed` retries HTTP 502/503/504 and handles partial-start races (#841)."""
    runs = {name: run_auto_retry(s, monkeypatch, capsys) for name, s in _rerun_backoff_scenarios().items()}
    expected_cmd = [
        "gh",
        "run",
        "rerun",
        "500",
        "--failed",
        "--repo",
        "bdperkin/findfmt",
    ]
    rc_ok, out_ok, err_ok, reruns_ok, _, slept_ok = runs["transient_502_503_504_then_succeeds"]
    assert rc_ok == 0
    assert reruns_ok == [expected_cmd] * 4
    assert slept_ok == [5, 10, 20]
    assert "attempt 1/3" in out_ok
    assert "attempt 2/3" in out_ok
    assert "attempt 3/3" in out_ok
    assert "HTTP 502" in err_ok
    rc_idem, out_idem, _, reruns_idem, _, slept_idem = runs[
        "transient_502_then_already_running_idempotent_success"
    ]
    assert rc_idem == 0
    assert reruns_idem == [expected_cmd] * 2
    assert slept_idem == [5]
    assert "already running after prior 5xx response" in out_idem
    rc_sup, out_sup, _, reruns_sup, _, slept_sup = runs["transient_502_then_superseded_during_backoff_skips"]
    assert rc_sup == 0
    assert reruns_sup == [expected_cmd]
    assert slept_sup == [5]
    assert "Skipping rerun of superseded workflow run 500 after 5xx backoff." in out_sup
    rc_exh, _, _, reruns_exh, _, slept_exh = runs["persistent_502_exhausts_four_attempts"]
    assert rc_exh == 1
    assert reruns_exh == [expected_cmd] * 4
    assert slept_exh == [5, 10, 20]
    rc_bgt, _, _, reruns_bgt, _, slept_bgt = runs["budget_clamped_and_exhausted_across_preflight_and_rerun"]
    assert rc_bgt == 1
    assert reruns_bgt == [expected_cmd] * 2
    assert slept_bgt == [597, 3]
    assert sum(slept_bgt) == 600
    for fail_fast_name in (
        "non_transient_403_fails_fast",
        "first_attempt_already_running_without_prior_5xx_fails_fast",
        "internal_500_fails_fast",
    ):
        rc_ff, _, _, reruns_ff, _, slept_ff = runs[fail_fast_name]
        assert rc_ff == 1, f"{fail_fast_name} should fail fast with exit code 1"
        assert reruns_ff == [expected_cmd]
        assert slept_ff == []
