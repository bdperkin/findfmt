"""Rate-limit recovery, shared 600s sleep budget, and zero-quota deferral tests (#820)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.test_workflows.test_auto_retry_workflow import (
    FakeAutoRetrySetup,
    run_auto_retry,
    single_failed_job_page,
)

if TYPE_CHECKING:
    import pytest


def _rate_limit_scenarios() -> dict[str, FakeAutoRetrySetup]:
    """Build rate-limit recovery, shared 600s sleep budget, and exhausted-quota deferral scenarios."""
    return {
        "annotation_rate_limit_zero_quota_reverified": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 40, "reset": 1_180}}},
                {"resources": {"core": {"remaining": 0, "reset": 1_180}}},
                {"resources": {"core": {"remaining": 980, "reset": 4_780}}},
            ],
            annotations={
                "801": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "API rate limit exceeded for installation.",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(801),
        ),
        "scorecard_step_window_rate_limit_already_reset": FakeAutoRetrySetup(
            rate_limits=[{"resources": {"core": {"remaining": 850, "reset": 2_500}}}],
            annotations={"802": [[]]},
            job_logs={
                "802": (
                    '2026-12-01T23:51:02.2081858Z level=info msg="Rate limit exceeded. Retrying..."\n'
                    f"2026-12-01T23:53:00Z Post job cleanup.\n{'x' * 20_000}\n"
                ),
            },
            job_pages=single_failed_job_page(
                802,
                step_extra={
                    "started_at": "2026-12-01T15:50:58.000-08:00",
                    "completed_at": "2026-12-01T15:52:50.000-08:00",
                },
            ),
        ),
        "quota_probe_secondary_rate_limit_recovers_timeout_run": FakeAutoRetrySetup(
            rate_limits=[
                "SECONDARY_RATE_LIMIT_ERR",
                {"resources": {"core": {"remaining": 800, "reset": 2_000}}},
            ],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "quota_probe_secondary_rate_limit_rejected_refresh_deferred": FakeAutoRetrySetup(
            rate_limits=["SECONDARY_RATE_LIMIT_ERR", "SECONDARY_RATE_LIMIT_ERR"],
            job_pages=[{"jobs": [{"conclusion": "timed_out", "steps": []}]}],
        ),
        "recovery_secondary_rate_limit_insufficient_budget_deferred": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 5, "reset": 1_550}}},
                "SECONDARY_RATE_LIMIT_ERR",
            ],
            annotations={
                "809": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "You have exceeded a secondary rate limit",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(809),
        ),
        "recovery_secondary_rate_limit_recovers_with_budget": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 40, "reset": 1_550}}},
                "SECONDARY_RATE_LIMIT_ERR",
                {"resources": {"core": {"remaining": 900, "reset": 3_000}}},
            ],
            annotations={
                "810": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "You have exceeded a secondary rate limit",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(810),
        ),
        "shared_600s_budget_across_preflight_and_recovery": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 5, "reset": 1_040}}},
                {"resources": {"core": {"remaining": 5, "reset": 3_000}}},
            ],
            annotations={
                "803": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "Process completed with exit code 1.",
                        },
                    ],
                ],
            },
            job_logs={
                "803": "gh: API rate limit exceeded for installation (HTTP 403)\n",
            },
            job_pages=single_failed_job_page(803),
        ),
        "preflight_zero_quota_beyond_budget_deferred": FakeAutoRetrySetup(
            rate_limits=[{"resources": {"core": {"remaining": 0, "reset": 3_000}}}],
            job_pages=single_failed_job_page(805),
        ),
        "preflight_zero_quota_still_zero_after_sleep_deferred": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 0, "reset": 1_050}}},
                {"resources": {"core": {"remaining": 0, "reset": 2_000}}},
            ],
            job_pages=single_failed_job_page(806),
        ),
        "recovery_zero_quota_beyond_budget_deferred": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 40, "reset": 1_595}}},
                {"resources": {"core": {"remaining": 0, "reset": 3_000}}},
            ],
            annotations={
                "807": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "You have exceeded a secondary rate limit",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(807),
        ),
        "preflight_consumes_full_600s_budget_leaves_zero_for_recovery": FakeAutoRetrySetup(
            rate_limits=[
                {"resources": {"core": {"remaining": 5, "reset": 1_595}}},
                None,
            ],
            annotations={
                "808": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "You have exceeded a secondary rate limit",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(808),
        ),
        "malformed_rate_limit_payload_and_superseded_during_backoff": FakeAutoRetrySetup(
            rate_limits=[
                None,
                {"resources": {"core": {"remaining": "bad", "reset": 1_100}}},
            ],
            workflow_runs=[{"id": 500, "head_repository": {"id": 111}}],
            post_sleep_workflow_runs=[
                {"id": 501, "head_repository": {"id": 111}},
                {"id": 500, "head_repository": {"id": 111}},
            ],
            annotations={
                "804": [
                    [
                        {
                            "annotation_level": "failure",
                            "message": "You have exceeded a secondary rate limit",
                        },
                    ],
                ],
            },
            job_pages=single_failed_job_page(804),
        ),
    }


def test_auto_retry_rate_limit_recovery_and_bounded_backoff(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify rate-limit detection, shared 600s sleep budget, and exhausted-quota deferral (#820)."""
    runs = {name: run_auto_retry(s, monkeypatch, capsys) for name, s in _rate_limit_scenarios().items()}
    expected_cmd = [
        "gh",
        "run",
        "rerun",
        "500",
        "--failed",
        "--repo",
        "bdperkin/findfmt",
    ]
    rc1, out1, _, reruns1, _, slept1 = runs["annotation_rate_limit_zero_quota_reverified"]
    assert rc1 == 0
    assert reruns1 == [expected_cmd]
    assert slept1 == [185]
    assert "Waiting 185s" in out1
    rc2, _, _, reruns2, _, slept2 = runs["scorecard_step_window_rate_limit_already_reset"]
    assert rc2 == 0
    assert reruns2 == [expected_cmd]
    assert slept2 == [60]
    rc3, _, _, reruns3, _, slept3 = runs["shared_600s_budget_across_preflight_and_recovery"]
    assert rc3 == 0
    assert reruns3 == [expected_cmd]
    assert slept3 == [45, 555]
    assert sum(slept3) == 600
    rc_sec, _, _, reruns_sec, _, slept_sec = runs["quota_probe_secondary_rate_limit_recovers_timeout_run"]
    assert rc_sec == 0
    assert reruns_sec == [expected_cmd]
    assert slept_sec == [60]
    rc_rec_sec, _, _, reruns_rec_sec, _, slept_rec_sec = runs[
        "recovery_secondary_rate_limit_recovers_with_budget"
    ]
    assert rc_rec_sec == 0
    assert reruns_rec_sec == [expected_cmd]
    assert slept_rec_sec == [60]
    for deferred_name, expected_slept in (
        ("preflight_zero_quota_beyond_budget_deferred", []),
        ("preflight_zero_quota_still_zero_after_sleep_deferred", [55]),
        ("quota_probe_secondary_rate_limit_rejected_refresh_deferred", [60]),
        ("recovery_secondary_rate_limit_insufficient_budget_deferred", [555]),
        ("recovery_zero_quota_beyond_budget_deferred", []),
        ("preflight_consumes_full_600s_budget_leaves_zero_for_recovery", [600]),
        ("malformed_rate_limit_payload_and_superseded_during_backoff", [60]),
    ):
        rc_d, _, _, reruns_d, _, slept_d = runs[deferred_name]
        assert rc_d == 0
        assert reruns_d == []
        assert slept_d == expected_slept
