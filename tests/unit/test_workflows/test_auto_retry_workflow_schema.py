"""Schema, trigger, and permission tests for .github/workflows/auto-retry.yml (#624, #689, #771)."""

from __future__ import annotations

from typing import Any

from tests.unit.conftest import assert_sparse_workflow_scripts_checkout, load_repo_yaml


def load_auto_retry_workflow() -> dict[str, Any]:
    """Load and parse .github/workflows/auto-retry.yml."""
    return load_repo_yaml(".github/workflows/auto-retry.yml")


def test_auto_retry_workflow_triggers_and_permissions() -> None:
    """Validate workflow_run trigger, minimal permissions, trusted sparse checkout, and loop guard."""
    workflow = load_auto_retry_workflow()
    assert workflow.get("name") == "Auto-Retry Timed Out Workflow"
    assert workflow.get("permissions") == {}

    triggers = workflow.get("on", workflow.get(True, {}))
    assert isinstance(triggers, dict)
    wf_run = triggers.get("workflow_run")
    assert isinstance(wf_run, dict)
    assert wf_run.get("workflows") == ["CI"]
    assert wf_run.get("types") == ["completed"]

    job = workflow["jobs"]["rerun"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 5
    assert job.get("permissions") == {"actions": "write", "checks": "read", "contents": "read"}

    condition = str(job.get("if", ""))
    assert "github.event.workflow_run.conclusion == 'failure'" in condition
    assert "github.event.workflow_run.conclusion == 'cancelled'" in condition
    assert "github.event.workflow_run.run_attempt < 3" in condition

    script_step = assert_sparse_workflow_scripts_checkout(job, "tools.workflows.auto_retry")
    step_env = script_step.get("env", {})
    assert step_env.get("HEAD_REPO_ID") == "${{ github.event.workflow_run.head_repository.id }}"
