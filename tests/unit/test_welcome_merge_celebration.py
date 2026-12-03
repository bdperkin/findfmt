"""Unit tests for celebrate-first-merged-pr logic in .github/workflows/welcome.yml (#635, #828)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.unit.conftest import assert_full_script_branch_coverage, extract_workflow_python_script

RunOutcome = tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]
EARLIER_SHA = "1" * 40
DEFAULT_SHA = "d" * 40


@dataclass(frozen=True)
class FakeMergeSetup:
    """Synthetic GitHub GraphQL and REST state for testing celebrate-first-merged-pr."""

    gql_pages: list[Any]
    comment_pages: list[list[dict[str, Any]]]
    assoc_by_sha: dict[str, list[list[Any]]] | None = None
    pushed_shas: list[str] | None = None
    commit_sha: str = DEFAULT_SHA
    pr_author: str = "alice-dev"
    pr_number: str = "635"
    pr_merged_at: str = "2026-11-18T12:00:00Z"
    fail_rc: int = 0
    post_stdout: str = ""


@dataclass(frozen=True)
class CelebrateSuiteResult:
    """Executed scenario outcomes and child-process coverage paths for celebrate-first-merged-pr."""

    runs: dict[str, RunOutcome]
    cov_data: Path
    workflow_py: Path


def _run_celebrate_script(
    case_dir: Path,
    setup: FakeMergeSetup,
    *,
    workflow_py: Path,
    cov_data: Path,
) -> RunOutcome:
    """Execute celebrate-first-merged-pr cross-platform under branch coverage."""
    case_dir.mkdir(parents=True, exist_ok=True)
    state_file = case_dir / "gh_state.json"
    log_file = case_dir / "gh_mutations.jsonl"
    harness_py = case_dir / "harness.py"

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
    state_file.write_text(
        json.dumps(
            {
                "assoc_by_sha": setup.assoc_by_sha if setup.assoc_by_sha is not None else default_assoc,
                "gql_pages": setup.gql_pages,
                "gql_idx": 0,
                "comments": setup.comment_pages,
                "fail_rc": setup.fail_rc,
                "post_stdout": setup.post_stdout,
            },
        ),
        encoding="utf-8",
    )
    harness_py.write_text(
        f"""import coverage, json, pathlib, runpy, subprocess

state_path = pathlib.Path({str(state_file)!r})
log_path = pathlib.Path({str(log_file)!r})


def _fake_run(cmd, *, input=None, capture_output=False, text=False, check=False):
    assert cmd[:2] == ["gh", "api"], f"Unexpected command: {{cmd}}"
    assert capture_output is True and text is True and check is False
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state["fail_rc"]:
        return subprocess.CompletedProcess(cmd, state["fail_rc"], stdout="", stderr="gh: HTTP 503")
    rest = cmd[2:]
    if rest[0] == "graphql":
        idx = state["gql_idx"]
        expected_cursor = state["gql_pages"][idx - 1]["pageInfo"]["endCursor"] if idx > 0 else None
        cursor_args = [a.split("=", 1)[1] for a in rest if a.startswith("cursor=")]
        actual_cursor = cursor_args[0] if cursor_args else None
        assert actual_cursor == expected_cursor, f"Bad cursor: {{actual_cursor!r}} != {{expected_cursor!r}}"
        page = state["gql_pages"][idx]
        state["gql_idx"] = idx + 1
        state_path.write_text(json.dumps(state), encoding="utf-8")
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps({{"data": {{"repository": {{"pullRequests": page}}}}}}),
            stderr="",
        )
    if "-X" in rest:
        idx = rest.index("-X")
        method = rest[idx + 1]
        target = [a for a in rest if "/" in a][0]
        body = json.loads(input) if input is not None else None
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({{"method": method, "endpoint": target, "body": body}}) + "\\n")
        return subprocess.CompletedProcess(cmd, 0, stdout=state["post_stdout"], stderr="")
    endpoint = [a for a in rest if "/" in a][0]
    if "/commits/" in endpoint and "/pulls" in endpoint:
        sha = endpoint.split("/commits/", 1)[1].split("/pulls", 1)[0]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(state["assoc_by_sha"][sha]), stderr="")
    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(state["comments"]), stderr="")


subprocess.run = _fake_run
cov = coverage.Coverage(
    data_file={str(cov_data)!r},
    data_suffix=True,
    branch=True,
    config_file=False,
    include=[{str(workflow_py)!r}],
)
cov.start()
try:
    runpy.run_path({str(workflow_py)!r}, run_name="__main__")
finally:
    cov.stop()
    cov.save()
""",
        encoding="utf-8",
    )

    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("COV_CORE_")}
    env = {
        **clean_env,
        "GH_TOKEN": "test-token",
        "REPO": "bdperkin/findfmt",
        "COMMIT_SHA": setup.commit_sha,
        "PUSHED_SHAS": json.dumps(setup.pushed_shas) if setup.pushed_shas is not None else "",
    }
    proc = subprocess.run(
        [sys.executable, str(harness_py)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    mutations = (
        [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if log_file.is_file()
        else []
    )
    return proc, mutations


def _scenario_definitions() -> dict[str, FakeMergeSetup]:
    """Build synthetic scenario matrix exercising every celebrate-first-merged-pr branch."""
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
    }


@pytest.fixture(scope="module")
def celebrate_suite(tmp_path_factory: pytest.TempPathFactory) -> CelebrateSuiteResult:
    """Execute all celebrate-first-merged-pr scenarios once and record child branch coverage."""
    suite_dir = tmp_path_factory.mktemp("celebrate_suite").resolve()
    workflow_py = suite_dir / "celebrate_script.py"
    cov_data = suite_dir / ".coverage"
    script_text = extract_workflow_python_script(
        ".github/workflows/welcome.yml",
        "celebrate-first-merged-pr",
    )
    workflow_py.write_text(script_text, encoding="utf-8")

    runs = {
        name: _run_celebrate_script(
            suite_dir / name,
            setup,
            workflow_py=workflow_py,
            cov_data=cov_data,
        )
        for name, setup in _scenario_definitions().items()
    }
    return CelebrateSuiteResult(runs=runs, cov_data=cov_data, workflow_py=workflow_py)


def test_celebrate_first_merged_pr_and_delayed_later_merge(celebrate_suite: CelebrateSuiteResult) -> None:
    """Verify first merge posts despite later merges, null nodes, or missing mergedAt (#635)."""
    proc, mutations = celebrate_suite.runs["delayed_first_pr"]
    assert proc.returncode == 0
    assert len(mutations) == 1
    assert mutations[0]["method"] == "POST"
    assert mutations[0]["endpoint"] == "repos/bdperkin/findfmt/issues/635/comments"
    assert "Congratulations @alice-dev" in mutations[0]["body"]["body"]


def test_celebrate_skips_earlier_merges_existing_comments_and_errors(
    celebrate_suite: CelebrateSuiteResult,
) -> None:
    """Verify earlier merges, missing-mergedAt fallback, non-dict nodes, duplicates, and errors (#635)."""
    for skipped in ("second_pr", "missing_merged_at_and_non_dict", "dup"):
        proc_skip, mut_skip = celebrate_suite.runs[skipped]
        assert proc_skip.returncode == 0
        assert mut_skip == []

    proc_bad_sha, mut_bad_sha = celebrate_suite.runs["bad_sha"]
    assert proc_bad_sha.returncode == 1
    assert "Invalid COMMIT_SHA" in proc_bad_sha.stderr
    assert mut_bad_sha == []

    proc_bad, mut_bad = celebrate_suite.runs["bad"]
    assert proc_bad.returncode == 1
    assert "Invalid PR_AUTHOR" in proc_bad.stderr
    assert mut_bad == []

    proc_err, mut_err = celebrate_suite.runs["err"]
    assert proc_err.returncode == 5
    assert "gh: HTTP 503" in proc_err.stderr
    assert mut_err == []


def test_celebrate_embedded_script_100_percent_branch_coverage(
    celebrate_suite: CelebrateSuiteResult,
) -> None:
    """Enforce 100% statement and branch coverage on the embedded celebrate-first-merged-pr script (#635)."""
    assert_full_script_branch_coverage(celebrate_suite.cov_data, celebrate_suite.workflow_py)
