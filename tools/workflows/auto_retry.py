"""Rerun timed-out, cancelled, or rate-limited GitHub Actions runs (#624, #689, #771, #820, #841)."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlencode

from tools.workflows.auto_retry_quota import (
    RATE_LIMIT_MARKERS,
    RetryClock,
    execute_quota_wait,
    matches_any,
)
from tools.workflows.gh_api import GhCommandError, gh_json_dict, gh_run, slurp_dict_items

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

JobClass = Literal["deterministic", "timeout", "rate_limit", "clean"]
FailureCategory = Literal["timeout", "rate_limit", "cancel", "generic_exit", "other"]

_TIMEOUT_MARKERS: tuple[str, ...] = ("timed out after", "exceeded the maximum execution time")
_COMPANION_CANCEL_MARKERS: tuple[str, ...] = ("the operation was canceled", "the operation was cancelled")
_GENERIC_EXIT_PREFIX = "process completed with exit code"
_TEST_FAILURE_MARKERS: tuple[str, ...] = ("=== failures ===", "assertionerror")
_DETERMINISTIC_CONCLUSIONS: frozenset[str] = frozenset({"startup_failure", "action_required"})
_RETRYABLE_ZERO_FAILURE_CONCLUSIONS: frozenset[str] = frozenset({"timed_out", "cancelled", "failure"})
_ISO_TS_RE: re.Pattern[str] = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})",
)
_FRAC_RE: re.Pattern[str] = re.compile(r"\.\d+")
_LOG_TAIL_CHARS = 16_384
_RERUN_BACKOFF_DELAYS: tuple[int, ...] = (5, 10, 20)
_TRANSIENT_RERUN_5XX_RE: re.Pattern[str] = re.compile(r"\bhttp 50[234]\b", re.IGNORECASE)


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


def _classify_failure_message(msg: str) -> FailureCategory:
    """Categorize a lowercase check-run failure annotation message."""
    if matches_any(msg, RATE_LIMIT_MARKERS):
        return "rate_limit"

    if matches_any(msg, _TIMEOUT_MARKERS):
        return "timeout"

    if matches_any(msg, _COMPANION_CANCEL_MARKERS):
        return "cancel"

    if msg.startswith(_GENERIC_EXIT_PREFIX):
        return "generic_exit"

    return "other"


def _parse_iso_epoch(text: str) -> int | None:
    """Extract the first ISO-8601 timestamp from `text` and return integer UTC epoch seconds."""
    match = _ISO_TS_RE.search(text)
    if match is None:
        return None

    normalized = _FRAC_RE.sub("", match.group(0))
    return int(dt.datetime.fromisoformat(normalized).timestamp())


def _extract_step_log_window(raw_log: str, failed_step: Mapping[str, Any]) -> str:
    """Filter `raw_log` to lines inside `failed_step`'s UTC-normalized `[started_at, completed_at]`."""
    start_sec = _parse_iso_epoch(str(failed_step.get("started_at") or ""))
    end_sec = _parse_iso_epoch(str(failed_step.get("completed_at") or ""))
    kept: list[str] = []
    for line in raw_log.splitlines():
        lower = line.lower()
        if "post job cleanup." in lower:
            break

        line_sec = _parse_iso_epoch(line)
        if (
            line_sec is not None
            and start_sec is not None
            and (line_sec < start_sec or (end_sec is not None and line_sec > end_sec))
        ):
            continue

        kept.append(lower)

    return "\n".join(kept)


def _job_log_has_rate_limit(repo: str, job_id: int, failed_step: Mapping[str, Any]) -> bool:
    """Inspect `failed_step`'s log window on `job_id` for GitHub API rate-limit errors."""
    raw_log = gh_run(["api", "--allow-escape-sequences", f"repos/{repo}/actions/jobs/{job_id}/logs"])
    full_window = _extract_step_log_window(raw_log, failed_step)
    if matches_any(full_window, _TEST_FAILURE_MARKERS):
        return False

    return matches_any(full_window[-_LOG_TAIL_CHARS:], RATE_LIMIT_MARKERS)


def _failed_step_records(job: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return all step mappings in `job` whose conclusion is `'failure'`."""
    raw_steps = job.get("steps") or []
    return [step for step in raw_steps if isinstance(step, dict) and step.get("conclusion") == "failure"]


def _classify_failed_steps(
    repo: str,
    job_id: int,
    failed_steps: Sequence[Mapping[str, Any]],
) -> JobClass:
    """Classify a job with `failed_steps` via failure annotations and single-step log fallback."""
    annotations = slurp_dict_items(f"repos/{repo}/check-runs/{job_id}/annotations?per_page=100")
    categories = [
        _classify_failure_message(str(item.get("message") or "").lower())
        for item in annotations
        if item.get("annotation_level") == "failure"
    ]
    if "other" in categories:
        return "deterministic"

    step_count = len(failed_steps)
    rate_limit_count = categories.count("rate_limit")
    timeout_count = categories.count("timeout")
    if categories.count("generic_exit") == 0 and (rate_limit_count + timeout_count) >= step_count:
        return "rate_limit" if rate_limit_count > 0 else "timeout"

    if step_count == 1 and _job_log_has_rate_limit(repo, job_id, failed_steps[0]):
        return "rate_limit"

    return "deterministic"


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


def _classify_single_job(repo: str, job: Mapping[str, Any]) -> JobClass:
    """Classify one job record as `'deterministic'`, `'timeout'`, `'rate_limit'`, or `'clean'`."""
    conclusion = str(job.get("conclusion") or "")
    if conclusion in _DETERMINISTIC_CONCLUSIONS:
        return "deterministic"

    failed_steps = _failed_step_records(job)
    if failed_steps:
        job_id = int(job.get("id") or 0)
        return _classify_failed_steps(repo, job_id, failed_steps)

    return "timeout" if conclusion in _RETRYABLE_ZERO_FAILURE_CONCLUSIONS else "clean"


def _should_rerun_classes(ctx: RunContext, clock: RetryClock, classes: set[JobClass]) -> bool:
    """Return True when `classes` warrant a rerun and post-classification backoff succeeds."""
    has_deterministic = "deterministic" in classes
    has_rate_limit = "rate_limit" in classes
    if has_deterministic or not (has_rate_limit or "timeout" in classes):
        print(f"Skipping rerun for workflow run {ctx.run_id}: deterministic_failure={has_deterministic}.")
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
                print(f"Skipping rerun of superseded workflow run {ctx.run_id} after 5xx backoff.")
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
            print(f"Deferring rerun for workflow run {ctx.run_id}: core API quota exhausted beyond budget.")
            return 0

        if _is_superseded(ctx):
            print(f"Skipping rerun of superseded workflow run {ctx.run_id}.")
            return 0

        classes = {_classify_single_job(ctx.repo, job) for job in _fetch_run_jobs(ctx.repo, ctx.run_id)}
        if _should_rerun_classes(ctx, clock, classes):
            _rerun_failed_jobs(ctx, clock)
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
