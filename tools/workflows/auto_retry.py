"""Rerun timed-out, cancelled, or rate-limited GitHub Actions runs (#624, #689, #771, #820, #841)."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from tools.workflows.auto_retry_classify import JobClass, classify_single_job
from tools.workflows.auto_retry_quota import RetryClock, execute_quota_wait
from tools.workflows.gh_api import GhCommandError, gh_json_dict, gh_run

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

_RERUN_BACKOFF_DELAYS: tuple[int, ...] = (5, 10, 20)
_TRANSIENT_RERUN_5XX_RE: re.Pattern[str] = re.compile(
    r"\bhttp 50[234]\b",
    re.IGNORECASE,
)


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


def _should_rerun_classes(
    ctx: RunContext,
    clock: RetryClock,
    classes: set[JobClass],
) -> bool:
    """Return True when `classes` warrant a rerun and post-classification backoff succeeds."""
    has_deterministic = "deterministic" in classes
    has_rate_limit = "rate_limit" in classes
    if has_deterministic or not (has_rate_limit or "timeout" in classes):
        print(
            f"Skipping rerun for workflow run {ctx.run_id}: deterministic_failure={has_deterministic}.",
        )
        return False

    if not has_rate_limit:
        return True

    can_rerun, _ = execute_quota_wait(clock, had_rate_limit=True)
    if not can_rerun or _is_superseded(ctx):
        print(f"Skipping rerun of workflow run {ctx.run_id} after backoff check.")
        return False

    return True


def _is_already_running_on_retry(attempt: int, stderr: str) -> bool:
    """Return True when a retry (`attempt > 0`) reports the workflow is already running."""
    return attempt > 0 and "already running" in stderr.lower()


def _plan_rerun_retry_delay(stderr: str, *, attempt: int, budget: int) -> int | None:
    """Return bounded retry sleep seconds for a transient `HTTP 502/503/504`, or `None` to fail."""
    if attempt >= len(_RERUN_BACKOFF_DELAYS) or budget <= 0:
        return None

    if _TRANSIENT_RERUN_5XX_RE.search(stderr) is None:
        return None

    return min(_RERUN_BACKOFF_DELAYS[attempt], budget)


def _rerun_failed_jobs(ctx: RunContext, clock: RetryClock) -> None:
    """Invoke `gh run rerun --failed` with bounded exponential backoff on transient `HTTP 502/503/504`."""
    cmd = ["run", "rerun", str(ctx.run_id), "--failed", "--repo", ctx.repo]
    attempt = 0
    while True:
        try:
            gh_run(cmd)
        except GhCommandError as exc:
            if _is_already_running_on_retry(attempt, exc.stderr):
                print(
                    f"Workflow run {ctx.run_id} is already running after prior 5xx response; "
                    "treating rerun as succeeded.",
                )
                return

            delay = _plan_rerun_retry_delay(
                exc.stderr,
                attempt=attempt,
                budget=clock.remaining_budget,
            )
            if delay is None:
                raise

            attempt += 1
            print(
                f"Transient HTTP 5xx on rerun of workflow run {ctx.run_id} "
                f"(attempt {attempt}/{len(_RERUN_BACKOFF_DELAYS)}); retrying in {delay}s.",
            )
            clock.sleep_fn(delay)
            clock.remaining_budget -= delay
            if _is_superseded(ctx):
                print(
                    f"Skipping rerun of superseded workflow run {ctx.run_id} after 5xx backoff.",
                )
                return
        else:
            return


def main(
    *,
    now_fn: Callable[[], float] = time.time,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """Evaluate failed/cancelled workflow jobs and rerun transient timeouts or rate-limit failures."""
    ctx = RunContext(
        repo=os.environ["GH_REPO"],
        run_id=int(os.environ["RUN_ID"]),
        workflow_id=int(os.environ["WORKFLOW_ID"]),
        head_branch=os.environ.get("HEAD_BRANCH", "").strip(),
        head_repo_id=os.environ.get("HEAD_REPO_ID", "").strip(),
        run_event=os.environ.get("RUN_EVENT", "").strip(),
    )
    clock = RetryClock(now_fn=now_fn, sleep_fn=sleep_fn)
    try:
        can_proceed, _ = execute_quota_wait(clock, had_rate_limit=False)
        if not can_proceed:
            print(
                f"Deferring rerun for workflow run {ctx.run_id}: core API quota exhausted beyond budget.",
            )
            return 0

        if _is_superseded(ctx):
            print(f"Skipping rerun of superseded workflow run {ctx.run_id}.")
            return 0

        classes = {classify_single_job(ctx.repo, job) for job in _fetch_run_jobs(ctx.repo, ctx.run_id)}
        if _should_rerun_classes(ctx, clock, classes):
            _rerun_failed_jobs(ctx, clock)
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
