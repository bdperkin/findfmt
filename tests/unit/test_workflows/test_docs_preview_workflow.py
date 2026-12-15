"""Unit tests for .github/workflows/docs-preview.yml and `tools.workflows.docs_preview` (#633, #771, #828)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

import pytest
from tools.workflows import docs_preview

from tests.unit.conftest import (
    REPO_ROOT,
    assert_sparse_workflow_scripts_checkout,
    load_repo_yaml,
)

RunOutcome = tuple[int, str, str, list[dict[str, Any]]]
DEFAULT_SHA = "a" * 40


@dataclass(frozen=True)
class FakeGhSetup:
    """Synthetic GitHub API state for executing `tools.workflows.docs_preview`."""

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


def _run_preview(
    setup: FakeGhSetup,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> RunOutcome:
    """Execute `docs_preview.main()` in-process with synthetic `gh api` responses."""
    mutations: list[dict[str, Any]] = []
    pulls = (
        setup.pull_pages
        if setup.pull_pages is not None
        else [[{"number": setup.pr_number, "head": {"sha": setup.head_sha}}]]
    )

    def _fake_run(
        cmd: list[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        assert cmd[:2] == ["gh", "api"], f"Unexpected command: {cmd}"
        assert kwargs.get("capture_output") is True
        assert kwargs.get("text") is True
        assert kwargs.get("check") is False
        rest = cmd[2:]
        endpoint = next(arg for arg in rest if "/" in arg)
        if setup.fail_suffix is not None and endpoint.endswith(setup.fail_suffix):
            return subprocess.CompletedProcess(
                cmd,
                setup.fail_rc,
                stdout="",
                stderr="gh: HTTP 502 Bad Gateway",
            )

        if "-X" in rest:
            idx = rest.index("-X")
            method = rest[idx + 1]
            target = next(arg for arg in rest[idx + 2 :] if arg not in ("--input", "-"))
            stdin_data = kwargs.get("input")
            body = json.loads(stdin_data) if "--input" in rest and isinstance(stdin_data, str) else None
            mutations.append({"method": method, "endpoint": target, "body": body})
            stdout = "" if method == "DELETE" else "{}"
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        if "pulls?state=open&base=main&head=" in endpoint:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps(pulls),
                stderr="",
            )

        if endpoint.endswith("/files"):
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps(setup.file_pages),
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
    monkeypatch.setenv("HEAD_OWNER", setup.head_owner)
    monkeypatch.setenv("HEAD_BRANCH", setup.head_branch)
    monkeypatch.setenv("HEAD_SHA", setup.head_sha)
    monkeypatch.setenv("RTD_SLUG", setup.slug)
    capsys.readouterr()
    rc = docs_preview.main()
    captured = capsys.readouterr()
    return rc, captured.out, captured.err, mutations


def _scenario_definitions(config_body: str) -> dict[str, FakeGhSetup]:
    """Build synthetic scenario matrix exercising every `docs_preview` branch."""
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
                    {
                        "filename": "docs/source/guides/quickstart.md",
                        "status": "modified",
                    },
                    {"filename": "docs/source/guides/a#b.md", "status": "added"},
                    {"filename": "docs/source/guides/a|b`c.md", "status": "added"},
                    {"filename": "docs/source/assets/diagram.png", "status": "added"},
                    {"filename": "docs/source/old_removed.md", "status": "removed"},
                    {
                        "filename": "docs/source/locale/es/LC_MESSAGES/index.po",
                        "status": "modified",
                    },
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
            comment_pages=[
                [
                    {
                        "id": 99,
                        "user": {"login": "github-actions[bot]"},
                        "body": config_body,
                    },
                ],
            ],
        ),
        "renamed_out_of_docs": FakeGhSetup(
            file_pages=[
                [
                    {
                        "filename": "archive/guide.md",
                        "previous_filename": "docs/source/guides/old.md",
                        "status": "renamed",
                    },
                ],
            ],
            comment_pages=[[]],
        ),
        "patch": FakeGhSetup(
            file_pages=[[{"filename": "docs/source/index.md", "status": "modified"}]],
            comment_pages=[
                [
                    {
                        "id": 11,
                        "user": {"login": "evil-user"},
                        "body": "<!-- findfmt-docs-preview --> spoof",
                    },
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


def test_docs_preview_workflow_security_and_structure() -> None:
    """Validate .github/workflows/docs-preview.yml fork safety, permissions, and triggers (#633, #771)."""
    for wf_file in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
        parsed = load_repo_yaml(f".github/workflows/{wf_file.name}")
        wf_triggers = parsed.get("on", parsed.get(True))
        assert isinstance(wf_triggers, dict)
        assert "pull_request_target" not in wf_triggers, f"{wf_file.name} must not use pull_request_target"

    wf = load_repo_yaml(".github/workflows/docs-preview.yml")
    triggers = wf.get("on", wf.get(True))
    assert triggers == {
        "workflow_run": {"workflows": ["PR Title Lint"], "types": ["completed"]},
    }
    assert wf.get("permissions") == {}
    concurrency = wf.get("concurrency", {})
    assert "head_branch" in str(concurrency.get("group", ""))
    assert "head_sha" not in str(concurrency.get("group", ""))
    assert concurrency.get("cancel-in-progress") is False
    job = wf["jobs"]["comment-preview-links"]
    assert job.get("if") == "github.event.workflow_run.event == 'pull_request'"
    assert job.get("timeout-minutes") == 5
    assert job.get("permissions") == {"contents": "read", "pull-requests": "write"}
    assert_sparse_workflow_scripts_checkout(job, "tools.workflows.docs_preview")


def test_docs_preview_posts_sticky_lifecycle_and_handles_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify POST/PATCH/DELETE sticky comments, sanitization, skips, and error exits (#633, #771, #828)."""
    config_init = _run_preview(
        FakeGhSetup(
            file_pages=[[{"filename": ".readthedocs.yaml", "status": "added"}]],
            comment_pages=[[]],
        ),
        monkeypatch,
        capsys,
    )
    posted_config_body = config_init[3][0]["body"]["body"]
    runs = {"config_post": config_init}
    for name, setup in _scenario_definitions(posted_config_body).items():
        runs[name] = _run_preview(setup, monkeypatch, capsys)

    rc_multi, _, _, mutations = runs["page_links_multi_pr"]
    assert rc_multi == 0
    assert [(m["method"], m["endpoint"]) for m in mutations] == [
        ("POST", "repos/bdperkin/findfmt/issues/633/comments"),
        ("POST", "repos/bdperkin/findfmt/issues/634/comments"),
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
    for site_root_case in ("config_post", "renamed_out_of_docs"):
        rc_cfg, _, _, mut_cfg = runs[site_root_case]
        assert rc_cfg == 0
        assert mut_cfg[0]["method"] == "POST"
        assert "Documentation build configuration or shared assets changed" in mut_cfg[0]["body"]["body"]
        assert "archive/guide" not in mut_cfg[0]["body"]["body"]

    for skipped in ("config_noop", "none", "stale", "missing_head"):
        rc_skip, _, _, mut_skip = runs[skipped]
        assert rc_skip == 0
        assert mut_skip == []

    rc_patch, _, _, mut_patch = runs["patch"]
    assert rc_patch == 0
    assert mut_patch[0]["method"] == "PATCH"
    assert mut_patch[0]["endpoint"] == "repos/bdperkin/findfmt/issues/comments/22"
    assert "https://custom-slug--633.org.readthedocs.build/en/633/index.html" in mut_patch[0]["body"]["body"]
    rc_del, _, _, mut_del = runs["delete"]
    assert rc_del == 0
    assert mut_del == [
        {
            "method": "DELETE",
            "endpoint": "repos/bdperkin/findfmt/issues/comments/22",
            "body": None,
        },
    ]
    rc_bad, _, err_bad, _ = runs["bad_slug"]
    assert rc_bad == 1
    assert "Invalid READTHEDOCS_SLUG" in err_bad
    rc_err, _, stderr_err, mut_err = runs["api_err"]
    assert rc_err == 4
    assert "gh: HTTP 502 Bad Gateway" in stderr_err
    assert mut_err == []
