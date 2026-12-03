"""Re-run timed-out or transiently cancelled CI workflow runs (#624, #689, #771)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlencode

from tools.workflows.gh_api import GhCommandError, gh_json_dict, gh_run, slurp_dict_items

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

JobClass = Literal["deterministic", "retryable", "clean"]
_TIMEOUT_MARKERS: tuple[str, ...] = ("timed out after", "exceeded the maximum execution time")
_DETERMINISTIC_CONCLUSIONS: frozenset[str] = frozenset({"startup_failure", "action_required"})
_RETRYABLE_ZERO_FAILURE_CONCLUSIONS: frozenset[str] = frozenset({"timed_out", "cancelled", "failure"})


@dataclass(frozen=True)
class RunContext:
    """Workflow run identifiers and source-branch metadata from GitHub Actions `env`."""

    repo: str
    run_id: int
    workflow_id: int
    head_branch: str
    head_repo_id: str
    run_event: str


def _same_source_repo(candidate: Mapping[str, Any], head_repo_id: str) -> bool:
    """Return True when `candidate` originated from the same head repository ID."""
    cand_repo = candidate.get("head_repository")
    cand_id = str(cand_repo.get("id") or "") if isinstance(cand_repo, dict) else ""
    return cand_id == head_repo_id


def _fetch_workflow_runs_page(ctx: RunContext, page: int) -> list[dict[str, Any]]:
    """Fetch one page of workflow runs for `ctx` and return dict run records."""
    params = {
        "branch": ctx.head_branch,
        "event": ctx.run_event,
        "per_page": "50",
        "page": str(page),
    }
    runs_endpoint = f"repos/{ctx.repo}/actions/workflows/{ctx.workflow_id}/runs?{urlencode(params)}"
    runs_payload = gh_json_dict([runs_endpoint])
    raw_runs = runs_payload.get("workflow_runs", []) if runs_payload is not None else []
    if not isinstance(raw_runs, list):
        return []

    return [run for run in raw_runs if isinstance(run, dict)]


def _is_superseded(ctx: RunContext) -> bool:
    """Return True when a newer workflow run already exists for the same source branch and event."""
    if not (ctx.head_branch and ctx.run_event):
        return False

    page = 1
    while True:
        workflow_runs = _fetch_workflow_runs_page(ctx, page)
        newer_runs = [run for run in workflow_runs if int(run.get("id", 0)) > ctx.run_id]
        if any(_same_source_repo(run, ctx.head_repo_id) for run in newer_runs):
            return True

        if not workflow_runs or len(newer_runs) < len(workflow_runs):
            return False

        page += 1


def _all_failures_timed_out(repo: str, job_id: int, failed_steps: int) -> bool:
    """Return True when every failure annotation on `job_id` is a step timeout."""
    annotations = slurp_dict_items(f"repos/{repo}/check-runs/{job_id}/annotations?per_page=100")
    messages = [
        str(item.get("message") or "").lower()
        for item in annotations
        if item.get("annotation_level") == "failure"
    ]
    timeout_msgs = sum(1 for msg in messages if any(marker in msg for marker in _TIMEOUT_MARKERS))
    has_other_failure = any(not any(marker in msg for marker in _TIMEOUT_MARKERS) for msg in messages)
    return not has_other_failure and timeout_msgs >= failed_steps


def _fetch_run_jobs(repo: str, run_id: int) -> list[dict[str, Any]]:
    """Fetch and flatten all job records for a workflow run."""
    endpoint = f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"
    jobs_raw = gh_run(["api", "--paginate", "--slurp", endpoint])
    pages = json.loads(jobs_raw or "[]")
    return [
        job
        for page in (pages if isinstance(pages, list) else [])
        if isinstance(page, dict)
        for job in (page.get("jobs") or [])
        if isinstance(job, dict)
    ]


def _count_failed_steps(job: Mapping[str, Any]) -> int:
    """Count job steps whose conclusion is `'failure'`."""
    raw_steps = job.get("steps") or []
    return sum(1 for step in raw_steps if isinstance(step, dict) and step.get("conclusion") == "failure")


def _classify_single_job(repo: str, job: Mapping[str, Any]) -> JobClass:
    """Classify one job record as `'deterministic'`, `'retryable'`, or `'clean'`."""
    conclusion = str(job.get("conclusion") or "")
    if conclusion in _DETERMINISTIC_CONCLUSIONS:
        return "deterministic"

    failed_steps = _count_failed_steps(job)
    if failed_steps > 0:
        job_id = int(job.get("id") or 0)
        return "retryable" if _all_failures_timed_out(repo, job_id, failed_steps) else "deterministic"

    return "retryable" if conclusion in _RETRYABLE_ZERO_FAILURE_CONCLUSIONS else "clean"


def _classify_jobs(repo: str, jobs: Sequence[Mapping[str, Any]]) -> tuple[bool, bool]:
    """Classify run jobs into `(has_deterministic_failure, has_retryable_timeout_or_cancel)`."""
    classes = {_classify_single_job(repo, job) for job in jobs}
    return "deterministic" in classes, "retryable" in classes


def main() -> int:
    """Evaluate failed/cancelled CI workflow jobs and trigger `gh run rerun --failed` on timeouts."""
    ctx = RunContext(
        repo=os.environ["GH_REPO"],
        run_id=int(os.environ["RUN_ID"]),
        workflow_id=int(os.environ["WORKFLOW_ID"]),
        head_branch=os.environ.get("HEAD_BRANCH", "").strip(),
        head_repo_id=os.environ.get("HEAD_REPO_ID", "").strip(),
        run_event=os.environ.get("RUN_EVENT", "").strip(),
    )
    try:
        if _is_superseded(ctx):
            print(f"Skipping rerun of superseded CI run {ctx.run_id}.")
            return 0

        jobs = _fetch_run_jobs(ctx.repo, ctx.run_id)
        has_deterministic, has_retryable = _classify_jobs(ctx.repo, jobs)
        if has_deterministic or not has_retryable:
            print(f"Skipping rerun for CI run {ctx.run_id}: deterministic_failure={has_deterministic}.")
            return 0

        gh_run(["run", "rerun", str(ctx.run_id), "--failed", "--repo", ctx.repo])
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
