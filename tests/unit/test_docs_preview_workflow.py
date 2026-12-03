"""Unit tests for .github/workflows/docs-preview.yml security and sticky PR comments (#633, #828)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.unit.conftest import (
    REPO_ROOT,
    assert_full_script_branch_coverage,
    extract_workflow_python_script,
    load_repo_yaml,
)

RunOutcome = tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]
DEFAULT_SHA = "a" * 40


@dataclass(frozen=True)
class FakeGhSetup:
    """Synthetic GitHub API state for executing the docs-preview workflow script."""

    file_pages: list[list[dict[str, Any]]]
    comment_pages: list[list[dict[str, Any]]]
    pull_pages: list[list[Any]] | None = None
    slug: str = "findfmt"
    pr_number: int = 633
    head_owner: str = "fork-contributor"
    head_branch: str = "docs/update-guide"
    head_sha: str = DEFAULT_SHA
    fail_suffix: str | None = None
    fail_rc: int = 3


@dataclass(frozen=True)
class PreviewSuiteResult:
    """Executed scenario outcomes and child-process coverage paths for docs-preview."""

    runs: dict[str, RunOutcome]
    cov_data: Path
    workflow_py: Path


def _run_preview_script(
    case_dir: Path,
    setup: FakeGhSetup,
    *,
    workflow_py: Path,
    cov_data: Path,
) -> RunOutcome:
    """Execute the docs-preview script cross-platform under branch coverage."""
    case_dir.mkdir(parents=True, exist_ok=True)
    state_file = case_dir / "gh_state.json"
    log_file = case_dir / "gh_mutations.jsonl"
    harness_py = case_dir / "harness.py"

    default_pulls = [[{"number": setup.pr_number, "head": {"sha": setup.head_sha}}]]
    state_file.write_text(
        json.dumps(
            {
                "pulls": setup.pull_pages if setup.pull_pages is not None else default_pulls,
                "files": setup.file_pages,
                "comments": setup.comment_pages,
                "fail_suffix": setup.fail_suffix,
                "fail_rc": setup.fail_rc,
            },
        ),
        encoding="utf-8",
    )
    harness_py.write_text(
        f"""import coverage, json, pathlib, runpy, subprocess

state = json.loads(pathlib.Path({str(state_file)!r}).read_text(encoding="utf-8"))
log_path = pathlib.Path({str(log_file)!r})


def _fake_run(cmd, *, input=None, capture_output=False, text=False, check=False):
    assert cmd[:2] == ["gh", "api"], f"Unexpected command: {{cmd}}"
    assert capture_output is True and text is True and check is False
    rest = cmd[2:]
    endpoint = [a for a in rest if "/" in a][0]
    if state["fail_suffix"] and endpoint.endswith(state["fail_suffix"]):
        return subprocess.CompletedProcess(
            cmd, state["fail_rc"], stdout="", stderr="gh: HTTP 502 Bad Gateway"
        )
    if "-X" in rest:
        idx = rest.index("-X")
        method = rest[idx + 1]
        target = [a for a in rest[idx + 2 :] if a not in ("--input", "-")][0]
        body = json.loads(input) if "--input" in rest and input is not None else None
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({{"method": method, "endpoint": target, "body": body}}) + "\\n")
        stdout = "" if method == "DELETE" else "{{}}"
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
    if "pulls?state=open&base=main&head=" in endpoint:
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(state["pulls"]), stderr="")
    if endpoint.endswith("/files"):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(state["files"]), stderr="")
    if endpoint.endswith("/comments"):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(state["comments"]), stderr="")
    return subprocess.CompletedProcess(cmd, 2, stdout="", stderr="unknown endpoint")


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
        "HEAD_OWNER": setup.head_owner,
        "HEAD_BRANCH": setup.head_branch,
        "HEAD_SHA": setup.head_sha,
        "RTD_SLUG": setup.slug,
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


def _scenario_definitions(config_body: str) -> dict[str, FakeGhSetup]:
    """Build synthetic scenario matrix exercising every docs-preview branch."""
    return {
        "page_links_multi_pr": FakeGhSetup(
            pull_pages=[
                [
                    {"number": 633, "head": {"sha": DEFAULT_SHA}},
                    {"number": 634, "head": {"sha": DEFAULT_SHA}},
                ],
            ],
            file_pages=[
                [
                    {"filename": "docs/source/guides/quickstart.md", "status": "modified"},
                    {"filename": "docs/source/guides/a#b.md", "status": "added"},
                    {"filename": "docs/source/guides/a|b`c.md", "status": "added"},
                    {"filename": "docs/source/assets/diagram.png", "status": "added"},
                    {"filename": "docs/source/old_removed.md", "status": "removed"},
                    {"filename": "docs/source/locale/es/LC_MESSAGES/index.po", "status": "modified"},
                ],
                [
                    {"filename": "docs/performance.md", "status": "modified"},
                    {"filename": "src/findfmt/cli/main.py", "status": "modified"},
                ],
            ],
            comment_pages=[[]],
        ),
        "config_noop": FakeGhSetup(
            file_pages=[[{"filename": ".readthedocs.yaml", "status": "added"}]],
            comment_pages=[[{"id": 99, "user": {"login": "github-actions[bot]"}, "body": config_body}]],
        ),
        "patch": FakeGhSetup(
            file_pages=[[{"filename": "docs/source/index.md", "status": "modified"}]],
            comment_pages=[
                [
                    {"id": 11, "user": {"login": "evil-user"}, "body": "<!-- findfmt-docs-preview --> spoof"},
                    {
                        "id": 22,
                        "user": {"login": "github-actions[bot]"},
                        "body": "<!-- findfmt-docs-preview --> old",
                    },
                ],
            ],
            slug="custom-slug",
        ),
        "delete": FakeGhSetup(
            file_pages=[[{"filename": "README.md", "status": "modified"}]],
            comment_pages=[
                [
                    {
                        "id": 22,
                        "user": {"login": "github-actions[bot]"},
                        "body": "<!-- findfmt-docs-preview -->",
                    },
                ],
            ],
        ),
        "none": FakeGhSetup(
            file_pages=[[{"filename": "README.md", "status": "modified"}]],
            comment_pages=[[]],
        ),
        "stale": FakeGhSetup(
            pull_pages=[[None, {"number": 633, "head": {"sha": "b" * 40}}]],
            file_pages=[],
            comment_pages=[],
            fail_suffix="/files",
        ),
        "missing_head": FakeGhSetup(
            file_pages=[],
            comment_pages=[],
            head_sha="",
            fail_suffix="per_page=100",
        ),
        "bad_slug": FakeGhSetup(file_pages=[[]], comment_pages=[[]], slug="BAD SLUG!"),
        "api_err": FakeGhSetup(
            file_pages=[[{"filename": "docs/source/index.md", "status": "modified"}]],
            comment_pages=[[]],
            fail_suffix="/comments",
            fail_rc=4,
        ),
    }


@pytest.fixture(scope="module")
def preview_suite(tmp_path_factory: pytest.TempPathFactory) -> PreviewSuiteResult:
    """Execute all docs-preview scenarios and record child-process branch coverage."""
    suite_dir = tmp_path_factory.mktemp("preview_suite").resolve()
    workflow_py = suite_dir / "docs_preview_script.py"
    cov_data = suite_dir / ".coverage"
    script_text = extract_workflow_python_script(
        ".github/workflows/docs-preview.yml",
        "comment-preview-links",
    )
    workflow_py.write_text(script_text, encoding="utf-8")

    config_init = _run_preview_script(
        suite_dir / "config_post",
        FakeGhSetup(file_pages=[[{"filename": ".readthedocs.yaml", "status": "added"}]], comment_pages=[[]]),
        workflow_py=workflow_py,
        cov_data=cov_data,
    )
    posted_config_body = config_init[1][0]["body"]["body"]
    runs = {"config_post": config_init}
    for name, setup in _scenario_definitions(posted_config_body).items():
        runs[name] = _run_preview_script(
            suite_dir / name,
            setup,
            workflow_py=workflow_py,
            cov_data=cov_data,
        )

    return PreviewSuiteResult(runs=runs, cov_data=cov_data, workflow_py=workflow_py)


def test_docs_preview_workflow_security_and_structure() -> None:
    """Validate .github/workflows/docs-preview.yml fork safety, permissions, and triggers (#633, #828)."""
    for wf_file in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
        parsed = load_repo_yaml(f".github/workflows/{wf_file.name}")
        wf_triggers = parsed.get("on", parsed.get(True))
        assert isinstance(wf_triggers, dict)
        assert "pull_request_target" not in wf_triggers, f"{wf_file.name} must not use pull_request_target"

    wf = load_repo_yaml(".github/workflows/docs-preview.yml")
    triggers = wf.get("on", wf.get(True))
    assert triggers == {"workflow_run": {"workflows": ["PR Title Lint"], "types": ["completed"]}}
    assert wf.get("permissions") == {}
    concurrency = wf.get("concurrency", {})
    assert "head_branch" in str(concurrency.get("group", ""))
    assert "head_sha" not in str(concurrency.get("group", ""))
    assert concurrency.get("cancel-in-progress") is False

    job = wf["jobs"]["comment-preview-links"]
    assert job.get("if") == "github.event.workflow_run.event == 'pull_request'"
    assert job.get("timeout-minutes") == 5
    assert job.get("permissions") == {"contents": "read", "pull-requests": "write"}
    for step in job.get("steps", []):
        assert "uses" not in step, "docs-preview.yml must not check out or execute untrusted PR code"


def test_docs_preview_posts_page_links_sanitizes_cells_and_handles_multi_pr(
    preview_suite: PreviewSuiteResult,
) -> None:
    """Verify POST across matching open PRs, cell sanitization, URL encoding, and exclusions (#633, #828)."""
    proc, mutations = preview_suite.runs["page_links_multi_pr"]
    assert proc.returncode == 0
    assert [m["endpoint"] for m in mutations] == [
        "repos/bdperkin/findfmt/issues/633/comments",
        "repos/bdperkin/findfmt/issues/634/comments",
    ]
    body = mutations[0]["body"]["body"]
    assert "https://findfmt--633.org.readthedocs.build/en/633/" in body
    assert "`docs/source/guides/quickstart.md`" in body
    assert (
        "| `docs/source/guides/a#b.md` | "
        "[`guides/a#b.html`](https://findfmt--633.org.readthedocs.build/en/633/guides/a%23b.html) |"
    ) in body
    assert (
        "| `docs/source/guides/a\\|bc.md` | "
        "[`guides/a\\|bc.html`](https://findfmt--633.org.readthedocs.build/en/633/guides/a%7Cb%60c.html) |"
    ) in body
    assert "`docs/performance.md`" in body
    assert "quality/performance.html)" in body
    assert "diagram.png" not in body
    assert "old_removed" not in body
    assert "locale/es" not in body


def test_docs_preview_sticky_lifecycle_skips_and_errors(preview_suite: PreviewSuiteResult) -> None:
    """Verify config-only post/no-op, PATCH, DELETE, stale/missing skips, and error exits (#633, #828)."""
    proc_cfg, mut_cfg = preview_suite.runs["config_post"]
    assert proc_cfg.returncode == 0
    assert "Documentation build configuration or shared assets changed" in mut_cfg[0]["body"]["body"]

    for skipped in ("config_noop", "none", "stale", "missing_head"):
        proc_skip, mut_skip = preview_suite.runs[skipped]
        assert proc_skip.returncode == 0
        assert mut_skip == []

    proc_patch, mut_patch = preview_suite.runs["patch"]
    assert proc_patch.returncode == 0
    assert mut_patch[0]["method"] == "PATCH"
    assert mut_patch[0]["endpoint"] == "repos/bdperkin/findfmt/issues/comments/22"
    assert "https://custom-slug--633.org.readthedocs.build/en/633/index.html" in mut_patch[0]["body"]["body"]

    proc_del, mut_del = preview_suite.runs["delete"]
    assert proc_del.returncode == 0
    assert mut_del == [
        {"method": "DELETE", "endpoint": "repos/bdperkin/findfmt/issues/comments/22", "body": None},
    ]

    proc_bad, _ = preview_suite.runs["bad_slug"]
    assert proc_bad.returncode == 1
    assert "Invalid READTHEDOCS_SLUG" in proc_bad.stderr

    proc_err, mut_err = preview_suite.runs["api_err"]
    assert proc_err.returncode == 4
    assert "gh: HTTP 502 Bad Gateway" in proc_err.stderr
    assert mut_err == []


def test_docs_preview_embedded_script_100_percent_branch_coverage(
    preview_suite: PreviewSuiteResult,
) -> None:
    """Enforce 100% statement and branch coverage on the embedded docs-preview script (#828)."""
    assert_full_script_branch_coverage(preview_suite.cov_data, preview_suite.workflow_py)
