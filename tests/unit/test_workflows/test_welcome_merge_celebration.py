"""Unit tests for `tools.workflows.celebrate_merge` first-merged-PR congratulations (#635, #771, #828)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

import pytest
from tools.workflows import celebrate_merge

RunOutcome = tuple[int, str, str, list[dict[str, Any]]]
EARLIER_SHA = "1" * 40
DEFAULT_SHA = "d" * 40


@dataclass(frozen=True)
class FakeMergeSetup:
    """Synthetic GitHub GraphQL and REST state for testing `tools.workflows.celebrate_merge`."""

    gql_pages: list[Any]
    comment_pages: list[list[dict[str, Any]]]
    assoc_by_sha: dict[str, list[list[Any]]] | None = None
    pushed_shas: Any = None
    commit_sha: str = DEFAULT_SHA
    pr_author: str = "alice-dev"
    pr_number: str = "635"
    pr_merged_at: str = "2026-11-18T12:00:00Z"
    fail_rc: int = 0
    fail_sha: str | None = None
    post_stdout: str = ""


def _run_celebrate(
    setup: FakeMergeSetup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> RunOutcome:
    """Execute `celebrate_merge.main()` in-process with synthetic GraphQL and REST responses."""
    mutations: list[dict[str, Any]] = []
    gql_idx = 0
    default_assoc = {
        setup.commit_sha: [
            [
                {
                    "number": int(setup.pr_number),
                    "merged_at": setup.pr_merged_at,
                    "user": {"login": setup.pr_author, "type": "User"},
                },
            ],
        ],
    }
    assoc = setup.assoc_by_sha if setup.assoc_by_sha is not None else default_assoc

    def _fake_run(
        cmd: list[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        nonlocal gql_idx
        assert cmd[:2] == ["gh", "api"], f"Unexpected command: {cmd}"
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("check") is False
        if setup.fail_rc:
            return subprocess.CompletedProcess(cmd, setup.fail_rc, stdout="", stderr="gh: HTTP 503")

        rest = cmd[2:]
        if rest[0] == "graphql":
            expected_cursor = setup.gql_pages[gql_idx - 1]["pageInfo"]["endCursor"] if gql_idx > 0 else None
            cursor_args = [arg.split("=", 1)[1] for arg in rest if arg.startswith("cursor=")]
            actual_cursor = cursor_args[0] if cursor_args else None
            assert actual_cursor == expected_cursor, f"Bad cursor: {actual_cursor!r} != {expected_cursor!r}"
            page = setup.gql_pages[gql_idx]
            gql_idx += 1
            stdout = "" if page is None else json.dumps({"data": {"repository": {"pullRequests": page}}})
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        if "-X" in rest:
            idx = rest.index("-X")
            method = rest[idx + 1]
            target = next(arg for arg in rest if "/" in arg)
            stdin_data = kwargs.get("input")
            body = json.loads(stdin_data) if isinstance(stdin_data, str) else None
            mutations.append({"method": method, "endpoint": target, "body": body})
            return subprocess.CompletedProcess(cmd, 0, stdout=setup.post_stdout, stderr="")

        endpoint = next(arg for arg in rest if "/" in arg)
        if "/commits/" in endpoint and "/pulls" in endpoint:
            sha = endpoint.split("/commits/", 1)[1].split("/pulls", 1)[0]
            if sha == setup.fail_sha:
                return subprocess.CompletedProcess(cmd, 5, stdout="", stderr="gh: HTTP 503")

            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(assoc[sha]), stderr="")

        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(setup.comment_pages), stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setenv("GH_TOKEN", "test-token")
    monkeypatch.setenv("REPO", "bdperkin/findfmt")
    monkeypatch.setenv("COMMIT_SHA", setup.commit_sha)
    monkeypatch.setenv(
        "PUSHED_SHAS",
        json.dumps(setup.pushed_shas) if setup.pushed_shas is not None else "",
    )
    capsys.readouterr()
    rc = celebrate_merge.main()
    captured = capsys.readouterr()
    return rc, captured.out, captured.err, mutations


def _scenario_definitions() -> dict[str, FakeMergeSetup]:
    """Build synthetic scenario matrix exercising every `celebrate_merge` branch."""
    return {
        "delayed_first_pr": FakeMergeSetup(
            pr_number="635",
            pr_merged_at="2026-11-18T12:00:00Z",
            post_stdout="",
            pushed_shas=["", EARLIER_SHA, DEFAULT_SHA],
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
                DEFAULT_SHA: [
                    [
                        None,
                        {"number": 634, "merged_at": None, "user": {"login": "alice-dev", "type": "User"}},
                        {
                            "number": 636,
                            "merged_at": "2026-11-18T12:00:00Z",
                            "user": {"login": "dependabot[bot]", "type": "Bot"},
                        },
                        {
                            "number": 635,
                            "merged_at": "2026-11-18T12:00:00Z",
                            "user": {"login": "alice-dev", "type": "User"},
                        },
                    ],
                ],
            },
            gql_pages=[
                {
                    "pageInfo": {"hasNextPage": True, "endCursor": "cur1"},
                    "nodes": [
                        None,
                        {"number": 640, "mergedAt": "2026-11-18T12:05:00Z", "author": {"login": "alice-dev"}},
                        {"number": 650, "mergedAt": None, "author": {"login": "alice-dev"}},
                        {"number": 635, "mergedAt": "2026-11-18T12:00:00Z", "author": {"login": "alice-dev"}},
                        {"number": 633, "mergedAt": "2026-11-18T11:00:00Z", "author": None},
                    ],
                },
                {
                    "pageInfo": {"hasNextPage": True, "endCursor": ""},
                    "nodes": [
                        {"number": 630, "mergedAt": "2026-11-18T10:00:00Z", "author": {"login": "bob-dev"}},
                    ],
                },
            ],
            comment_pages=[
                [{"id": 1, "user": {"login": "evil"}, "body": "<!-- findfmt-first-merge-welcome -->"}],
            ],
        ),
        "empty_graphql_response_posts": FakeMergeSetup(
            pushed_shas={"unexpected": "mapping"},
            gql_pages=[None],
            comment_pages=[[]],
        ),
        "second_pr": FakeMergeSetup(
            pr_number="640",
            pr_merged_at="2026-11-18T12:05:00Z",
            gql_pages=[
                {
                    "pageInfo": {"hasNextPage": True, "endCursor": "cur1"},
                    "nodes": [
                        {"number": 640, "mergedAt": "2026-11-18T12:05:00Z", "author": {"login": "alice-dev"}},
                    ],
                },
                {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [
                        {"number": 635, "mergedAt": "2026-11-18T12:00:00Z", "author": {"login": "Alice-Dev"}},
                    ],
                },
            ],
            comment_pages=[[]],
        ),
        "missing_merged_at_and_non_dict": FakeMergeSetup(
            pr_number="635",
            pr_merged_at="2026-11-18T12:00:00Z",
            gql_pages=[
                {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [
                        "non-dict-history-node",
                        {"number": 630, "mergedAt": None, "author": {"login": "alice-dev"}},
                    ],
                },
            ],
            comment_pages=[[]],
        ),
        "dup": FakeMergeSetup(
            gql_pages=[{"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}],
            comment_pages=[
                [
                    {
                        "id": 9,
                        "user": {"login": "github-actions[bot]"},
                        "body": "<!-- findfmt-first-merge-welcome -->",
                    },
                ],
            ],
        ),
        "bad_sha": FakeMergeSetup(gql_pages=[], comment_pages=[], commit_sha="not-a-sha"),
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
            gql_pages=[{"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}],
            comment_pages=[[]],
        ),
    }


def test_celebrate_first_merged_pr_skips_earlier_merges_and_handles_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify first-merge celebrations, GraphQL pagination/skips, and error handling (#635, #771, #828)."""
    runs = {
        name: _run_celebrate(setup, monkeypatch, capsys) for name, setup in _scenario_definitions().items()
    }

    for post_case in ("delayed_first_pr", "empty_graphql_response_posts"):
        rc_ok, _, _, mutations = runs[post_case]
        assert rc_ok == 0
        assert len(mutations) == 1
        assert mutations[0]["method"] == "POST"
        assert mutations[0]["endpoint"] == "repos/bdperkin/findfmt/issues/635/comments"
        assert "Congratulations @alice-dev" in mutations[0]["body"]["body"]

    for skipped in ("second_pr", "missing_merged_at_and_non_dict", "dup"):
        rc_skip, _, _, mut_skip = runs[skipped]
        assert rc_skip == 0
        assert mut_skip == []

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
