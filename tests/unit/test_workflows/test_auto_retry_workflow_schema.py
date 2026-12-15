"""Schema, trigger, concurrency, and rate-limit tests for workflow configs (#624, #689, #771, #820)."""

from __future__ import annotations

from typing import Any

from tests.unit.conftest import (
    REPO_ROOT,
    assert_sparse_workflow_scripts_checkout,
    load_repo_yaml,
)


def load_auto_retry_workflow() -> dict[str, Any]:
    """Load and parse .github/workflows/auto-retry.yml."""
    return load_repo_yaml(".github/workflows/auto-retry.yml")


def test_auto_retry_workflow_triggers_concurrency_and_permissions() -> None:
    """Validate workflow_run targets, concurrency deduplication, timeout, and sparse checkout (#820)."""
    workflow = load_auto_retry_workflow()
    assert workflow.get("name") == "Auto-Retry Timed Out Workflow"
    assert workflow.get("permissions") == {}
    concurrency = workflow.get("concurrency", {})
    assert concurrency == {
        "group": "${{ github.workflow }}-${{ github.event.workflow_run.id }}",
        "cancel-in-progress": True,
    }
    triggers = workflow.get("on", workflow.get(True, {}))
    assert isinstance(triggers, dict)
    wf_run = triggers.get("workflow_run")
    assert isinstance(wf_run, dict)
    expected_workflows = [
        "CI",
        "ClusterFuzzLite",
        "OpenSSF Scorecard",
        "Release Drafter",
        "Trivy Security Scan",
        "Zizmor Security Analysis",
    ]
    assert wf_run.get("workflows") == expected_workflows
    assert wf_run.get("types") == ["completed"]
    defined_workflow_names = {
        str(load_repo_yaml(f".github/workflows/{path.name}").get("name", ""))
        for path in (REPO_ROOT / ".github" / "workflows").glob("*.yml")
    }
    assert set(expected_workflows) <= defined_workflow_names
    job = workflow["jobs"]["rerun"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 15
    assert job.get("permissions") == {
        "actions": "write",
        "checks": "read",
        "contents": "read",
    }
    condition = str(job.get("if", ""))
    assert "github.event.workflow_run.conclusion == 'failure'" in condition
    assert "github.event.workflow_run.conclusion == 'cancelled'" in condition
    assert "github.event.workflow_run.run_attempt < 3" in condition
    script_step = assert_sparse_workflow_scripts_checkout(
        job,
        "tools.workflows.auto_retry",
    )
    step_env = script_step.get("env", {})
    assert step_env.get("HEAD_REPO_ID") == "${{ github.event.workflow_run.head_repository.id }}"


def test_scorecard_and_zizmor_rate_limit_hygiene() -> None:
    """Verify scorecard.yml concurrency/path scoping and zizmor.yml PR offline audits (#820)."""
    scorecard = load_repo_yaml(".github/workflows/scorecard.yml")
    assert scorecard.get("concurrency") == {
        "group": "${{ github.workflow }}-${{ github.ref }}",
        "cancel-in-progress": True,
    }
    sc_triggers = scorecard.get("on", scorecard.get(True, {}))
    assert isinstance(sc_triggers, dict)
    assert "branch_protection_rule" in sc_triggers
    assert "schedule" in sc_triggers
    assert "workflow_dispatch" in sc_triggers
    push_cfg = sc_triggers.get("push", {})
    assert isinstance(push_cfg, dict)
    assert push_cfg.get("branches") == ["main"]
    push_paths = set(push_cfg.get("paths", []))
    assert {
        ".clusterfuzzlite/**",
        ".github/**",
        ".pre-commit-config.yaml",
        ".trivyignore.yaml",
        "Dockerfile",
        "SECURITY.md",
        "findfmt_rs/Cargo.lock",
        "findfmt_rs/Cargo.toml",
        "pyproject.toml",
        "tools/**",
        "uv.lock",
    } <= push_paths
    zizmor = load_repo_yaml(".github/workflows/zizmor.yml")
    assert zizmor.get("concurrency") == {
        "group": "${{ github.workflow }}-${{ github.ref }}",
        "cancel-in-progress": True,
    }
    zizmor_steps = zizmor["jobs"]["zizmor"]["steps"]
    zizmor_step = next(s for s in zizmor_steps if "zizmorcore/zizmor-action@" in str(s.get("uses", "")))
    assert zizmor_step["with"].get("online-audits") == "${{ github.event_name != 'pull_request' }}"
