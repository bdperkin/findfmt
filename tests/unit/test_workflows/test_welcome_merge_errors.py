"""Error-handling and input-validation tests for `tools.workflows.celebrate_merge` (#635, #828)."""

from __future__ import annotations

import pytest

from tests.unit.test_workflows.test_welcome_merge_celebration import (
    DEFAULT_SHA,
    EARLIER_SHA,
    FakeMergeSetup,
    _run_celebrate,
)


def _error_scenarios() -> dict[str, FakeMergeSetup]:
    """Build invalid-input, gh-error, and partial-push scenarios for `celebrate_merge`."""
    return {
        "bad_sha": FakeMergeSetup(
            gql_pages=[],
            comment_pages=[],
            commit_sha="not-a-sha",
        ),
        "bad": FakeMergeSetup(gql_pages=[], comment_pages=[], pr_author="bad login!"),
        "err": FakeMergeSetup(gql_pages=[], comment_pages=[], fail_rc=5),
        "partial_push_second_sha_error": FakeMergeSetup(
            pushed_shas=[EARLIER_SHA, DEFAULT_SHA],
            fail_sha=DEFAULT_SHA,
            assoc_by_sha={
                EARLIER_SHA: [
                    [
                        {
                            "number": 635,
                            "merged_at": "2026-11-18T12:00:00Z",
                            "user": {"login": "alice-dev", "type": "User"},
                        },
                    ],
                ],
            },
            gql_pages=[
                {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []},
            ],
            comment_pages=[[]],
        ),
    }


def test_celebrate_merge_rejects_bad_inputs_and_propagates_gh_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify invalid SHA/author rejection and gh API failure exit codes."""
    runs = {name: _run_celebrate(setup, monkeypatch, capsys) for name, setup in _error_scenarios().items()}
    rc_bad_sha, _, err_bad_sha, mut_bad_sha = runs["bad_sha"]
    assert rc_bad_sha == 1
    assert "Invalid COMMIT_SHA" in err_bad_sha
    assert mut_bad_sha == []
    rc_bad, _, err_bad, mut_bad = runs["bad"]
    assert rc_bad == 1
    assert "Invalid PR_AUTHOR" in err_bad
    assert mut_bad == []
    rc_err, _, stderr_err, mut_err = runs["err"]
    assert rc_err == 5
    assert "gh: HTTP 503" in stderr_err
    assert mut_err == []
    rc_partial, _, stderr_partial, mut_partial = runs["partial_push_second_sha_error"]
    assert rc_partial == 5
    assert "gh: HTTP 503" in stderr_partial
    assert [(m["method"], m["endpoint"]) for m in mut_partial] == [
        ("POST", "repos/bdperkin/findfmt/issues/635/comments"),
    ]
