"""Unit tests for .github/workflows/welcome.yml and `tools.workflows.welcome_contributor` (#635, #771)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

import pytest
from tools.workflows import welcome_contributor

from tests.unit.conftest import (
    REPO_ROOT,
    assert_sparse_workflow_scripts_checkout,
    load_repo_yaml,
)

RunOutcome = tuple[int, str, str, list[dict[str, Any]]]
DEFAULT_SHA = "c" * 40


@dataclass(frozen=True)
class FakeWelcomeSetup:
    """Synthetic GitHub REST API state for testing `tools.workflows.welcome_contributor`."""

    history_pages: list[list[Any]]
    comment_pages: list[list[dict[str, Any]]]
    pull_pages: list[list[Any]] | None = None
    event_name: str = "workflow_run"
    item_number: str = "635"
    author: str = "alice-dev"
    head_owner: str = "fork-user"
    head_branch: str = "feat/first-pr"
    head_sha: str = DEFAULT_SHA
    fail_rc: int = 0


def _run_welcome(
    setup: FakeWelcomeSetup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> RunOutcome:
    """Execute `welcome_contributor.main()` in-process with synthetic `gh api` responses."""
    mutations: list[dict[str, Any]] = []
    default_pulls = [
        [
            {
                "number": int(setup.item_number),
                "head": {"sha": setup.head_sha},
                "user": {"login": setup.author, "type": "User"},
            },
        ],
    ]
    pulls = setup.pull_pages if setup.pull_pages is not None else default_pulls

    def _fake_run(
        cmd: list[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        assert cmd[:2] == ["gh", "api"], f"Unexpected command: {cmd}"
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("check") is False
        if setup.fail_rc:
            return subprocess.CompletedProcess(
                cmd,
                setup.fail_rc,
                stdout="",
                stderr="gh: HTTP 502",
            )

        rest = cmd[2:]
        if "-X" in rest:
            idx = rest.index("-X")
            method = rest[idx + 1]
            target = next(arg for arg in rest if "/" in arg)
            stdin_data = kwargs.get("input")
            body = json.loads(stdin_data) if isinstance(stdin_data, str) else None
            mutations.append({"method": method, "endpoint": target, "body": body})
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        endpoint = next(arg for arg in rest if "/" in arg)
        if "pulls?state=open&base=main&head=" in endpoint:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps(pulls),
                stderr="",
            )

        if "creator=" in endpoint:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps(setup.history_pages),
                stderr="",
            )

        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps(setup.comment_pages),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setenv("GH_TOKEN", "test-token")
    monkeypatch.setenv("REPO", "bdperkin/findfmt")
    monkeypatch.setenv("EVENT_NAME", setup.event_name)
    monkeypatch.setenv("ISSUE_NUMBER", setup.item_number)
    monkeypatch.setenv("ISSUE_AUTHOR", setup.author)
    monkeypatch.setenv("HEAD_OWNER", setup.head_owner)
    monkeypatch.setenv("HEAD_BRANCH", setup.head_branch)
    monkeypatch.setenv("HEAD_SHA", setup.head_sha)
    capsys.readouterr()
    rc = welcome_contributor.main()
    captured = capsys.readouterr()
    return rc, captured.out, captured.err, mutations


def _scenario_definitions() -> dict[str, FakeWelcomeSetup]:
    """Build synthetic scenario matrix exercising every `welcome_contributor` branch."""
    return {
        "first_issue": FakeWelcomeSetup(
            event_name="issues",
            item_number="700",
            history_pages=[
                [None, {"number": 650, "pull_request": {}}, {"number": 700}],
            ],
            comment_pages=[[]],
        ),
        "first_pr": FakeWelcomeSetup(
            event_name="workflow_run",
            item_number="701",
            pull_pages=[
                [
                    None,
                    {
                        "number": 700,
                        "head": {"sha": "stale"},
                        "user": {"login": "alice-dev", "type": "User"},
                    },
                    {
                        "number": 705,
                        "head": {"sha": DEFAULT_SHA},
                        "user": {"login": "dependabot[bot]", "type": "Bot"},
                    },
                    {
                        "number": 701,
                        "head": {"sha": DEFAULT_SHA},
                        "user": {"login": "alice-dev", "type": "User"},
                    },
                ],
            ],
            history_pages=[[{"number": 600}, {"number": 701, "pull_request": {}}]],
            comment_pages=[[]],
        ),
        "repeat_pr_no_issues": FakeWelcomeSetup(
            event_name="workflow_run",
            item_number="702",
            history_pages=[
                [
                    {"number": 650, "pull_request": {}},
                    {"number": 702, "pull_request": {}},
                ],
            ],
            comment_pages=[[]],
        ),
        "repeat_issue": FakeWelcomeSetup(
            event_name="issues",
            item_number="703",
            history_pages=[[{"number": 600}, {"number": 703}]],
            comment_pages=[[]],
        ),
        "dup": FakeWelcomeSetup(
            event_name="workflow_run",
            item_number="704",
            history_pages=[[{"number": 704, "pull_request": {}}]],
            comment_pages=[
                [
                    {
                        "id": 5,
                        "user": {"login": "github-actions[bot]"},
                        "body": "<!-- findfmt-first-pr-welcome -->",
                    },
                ],
            ],
        ),
        "missing_head": FakeWelcomeSetup(
            event_name="workflow_run",
            head_sha="",
            history_pages=[],
            comment_pages=[],
            fail_rc=9,
        ),
        "bad": FakeWelcomeSetup(
            event_name="issues",
            history_pages=[],
            comment_pages=[],
            author="invalid author!",
        ),
        "err": FakeWelcomeSetup(
            event_name="issues",
            history_pages=[],
            comment_pages=[],
            fail_rc=6,
        ),
    }


def test_welcome_workflow_security_triggers_and_links() -> None:
    """Validate .github/workflows/welcome.yml triggers, bot guards, sparse checkout, and doc links."""
    wf = load_repo_yaml(".github/workflows/welcome.yml")
    triggers = wf.get("on", wf.get(True))
    assert isinstance(triggers, dict)
    assert "pull_request_target" not in triggers
    assert triggers == {
        "issues": {"types": ["opened"]},
        "push": {"branches": ["main"]},
        "workflow_run": {"workflows": ["PR Title Lint"], "types": ["completed"]},
    }
    assert wf.get("permissions") == {}
    welcome_job = wf["jobs"]["welcome-first-interaction"]
    assert welcome_job.get("timeout-minutes") == 5
    assert welcome_job.get("permissions") == {
        "contents": "read",
        "issues": "write",
        "pull-requests": "write",
    }
    assert welcome_job.get("concurrency", {}).get("cancel-in-progress") is False
    assert "head_branch" in str(welcome_job.get("concurrency", {}).get("group", ""))
    welcome_if = str(welcome_job.get("if", ""))
    assert "github.event.sender.type != 'Bot'" in welcome_if
    assert "github.event.workflow_run.event == 'pull_request'" in welcome_if
    assert "github.event.workflow_run.actor.type != 'Bot'" in welcome_if
    assert_sparse_workflow_scripts_checkout(
        welcome_job,
        "tools.workflows.welcome_contributor",
    )
    celebrate_job = wf["jobs"]["celebrate-first-merged-pr"]
    assert celebrate_job.get("timeout-minutes") == 5
    assert celebrate_job.get("permissions") == {
        "contents": "read",
        "pull-requests": "write",
    }
    assert celebrate_job.get("if") == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert_sparse_workflow_scripts_checkout(
        celebrate_job,
        "tools.workflows.celebrate_merge",
    )
    for doc_file in ("CONTRIBUTING.md", "SUPPORT.md", "CODE_OF_CONDUCT.md"):
        assert (REPO_ROOT / doc_file).is_file()


def test_welcome_greets_first_issue_and_first_pr_and_skips_repeats(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify first-issue/first-PR greetings, repeat/duplicate skips, and error handling (#635, #771)."""
    runs = {name: _run_welcome(setup, monkeypatch, capsys) for name, setup in _scenario_definitions().items()}
    rc_issue, _, _, mut_issue = runs["first_issue"]
    assert rc_issue == 0
    assert len(mut_issue) == 1
    issue_body = mut_issue[0]["body"]["body"]
    assert "thank you for opening your first issue" in issue_body
    assert "CONTRIBUTING.md" in issue_body
    assert "issues/new/choose" in issue_body
    assert "SUPPORT.md" in issue_body
    assert "CODE_OF_CONDUCT.md" in issue_body
    rc_pr, _, _, mut_pr = runs["first_pr"]
    assert rc_pr == 0
    assert len(mut_pr) == 1
    assert mut_pr[0]["endpoint"] == "repos/bdperkin/findfmt/issues/701/comments"
    pr_body = mut_pr[0]["body"]["body"]
    assert "thank you for opening your first pull request" in pr_body
    assert "Conventional Commits" in pr_body
    for skipped in ("repeat_pr_no_issues", "repeat_issue", "dup", "missing_head"):
        rc_skip, _, _, mut_skip = runs[skipped]
        assert rc_skip == 0
        assert mut_skip == []

    rc_bad, _, err_bad, _ = runs["bad"]
    assert rc_bad == 1
    assert "Invalid AUTHOR" in err_bad
    rc_err, _, stderr_err, _ = runs["err"]
    assert rc_err == 6
    assert "gh: HTTP 502" in stderr_err
