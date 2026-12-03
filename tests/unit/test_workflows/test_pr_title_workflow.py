"""Tests for .github/workflows/pr-title.yml and `tools.workflows.validate_pr_title` (#692, #771)."""

from __future__ import annotations

import pytest
from tools.workflows import validate_pr_title

from tests.unit.conftest import assert_sparse_workflow_scripts_checkout, load_repo_yaml


def _eval_mergify_guard(
    *,
    user_login: str,
    head_repo_full_name: str,
    repository: str,
    head_ref: str,
) -> bool:
    """Mirror the job-level `if:` expression on `validate-pr-title`."""
    wf = load_repo_yaml(".github/workflows/pr-title.yml")
    condition = " ".join(str(wf["jobs"]["validate-pr-title"].get("if", "")).split())
    expected = (
        "!(github.event.pull_request.user.login == 'mergify[bot]' && "
        "github.event.pull_request.head.repo.full_name == github.repository && "
        "startsWith(github.head_ref, 'mergify/merge-queue/'))"
    )
    assert condition == expected
    return not (
        user_login == "mergify[bot]"
        and head_repo_full_name == repository
        and head_ref.startswith("mergify/merge-queue/")
    )


def test_pr_title_workflow_triggers_permissions_and_mergify_alignment() -> None:
    """Validate pr-title.yml triggers, minimal permissions, queue skip, and .github/mergify.yml (#692)."""
    wf = load_repo_yaml(".github/workflows/pr-title.yml")
    assert wf.get("name") == "PR Title Lint"
    assert wf.get("permissions") == {}

    triggers = wf.get("on", wf.get(True, {}))
    assert isinstance(triggers, dict)
    pr_trigger = triggers.get("pull_request")
    assert isinstance(pr_trigger, dict)
    assert pr_trigger.get("branches") == ["main"]
    assert pr_trigger.get("types") == ["opened", "edited", "synchronize", "reopened"]

    job = wf["jobs"]["validate-pr-title"]
    assert job.get("name") == "Validate Conventional Commit PR Title"
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 5
    assert job.get("permissions") == {"contents": "read"}
    script_step = assert_sparse_workflow_scripts_checkout(
        job,
        "tools.workflows.validate_pr_title",
        expected_ref="${{ github.event.pull_request.base.sha }}",
    )
    assert script_step.get("env") == {"PR_TITLE": "${{ github.event.pull_request.title }}"}

    # Mergify speculative draft PR (#691) is skipped
    assert (
        _eval_mergify_guard(
            user_login="mergify[bot]",
            head_repo_full_name="bdperkin/findfmt",
            repository="bdperkin/findfmt",
            head_ref="mergify/merge-queue/3f5cb22681",
        )
        is False
    )
    # Fork branch spoofing mergify/merge-queue/* still runs validation
    assert (
        _eval_mergify_guard(
            user_login="contributor",
            head_repo_full_name="contributor/findfmt",
            repository="bdperkin/findfmt",
            head_ref="mergify/merge-queue/3f5cb22681",
        )
        is True
    )
    # Renovate, pre-commit.ci, and contributor PRs still run validation
    for login, ref in (
        ("renovate[bot]", "renovate/ruff-0.x"),
        ("pre-commit-ci[bot]", "pre-commit-ci-update-config"),
        ("bdperkin", "fix/692-mergify-queue-pr-title"),
    ):
        assert (
            _eval_mergify_guard(
                user_login=login,
                head_repo_full_name="bdperkin/findfmt",
                repository="bdperkin/findfmt",
                head_ref=ref,
            )
            is True
        )

    # Verify .github/mergify.yml requires title & CodeRabbit checks before queueing, not on queue draft PRs
    mergify = load_repo_yaml(".github/mergify.yml")
    coderabbit = load_repo_yaml(".coderabbit.yaml")
    auto_review = coderabbit["reviews"]["auto_review"]
    assert auto_review["drafts"] is True
    assert "mergify[bot]" in auto_review["ignore_usernames"]
    assert "merge queue: checking" in auto_review["ignore_title_keywords"]
    queue_rule = mergify["queue_rules"][0]
    for pr_only_check in (
        "check-success = Validate Conventional Commit PR Title",
        "check-success = CodeRabbit",
    ):
        assert pr_only_check in queue_rule["queue_conditions"]
        assert pr_only_check not in queue_rule["merge_conditions"]


@pytest.mark.parametrize(
    ("title", "expected_rc"),
    [
        ("ci(workflows): skip PR Title Lint on Mergify queue draft PRs (#692)", 0),
        ("chore(deps)!: drop legacy dependency", 0),
        ("revert: revert bad commit", 0),
        ("merge queue: checking #690 on main (21b8842)", 1),
        ("feat:missing space after colon", 1),
    ],
)
def test_validate_pr_title_module_cases(
    title: str,
    expected_rc: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Execute `validate_pr_title.main()` across valid and invalid PR titles (#692, #771)."""
    monkeypatch.setenv("PR_TITLE", title)
    rc = validate_pr_title.main()
    captured = capsys.readouterr()
    assert rc == expected_rc
    if expected_rc == 0:
        assert f"Valid Conventional Commit PR title: {title}" in captured.out
    else:
        assert "Invalid PR title:" in captured.err
