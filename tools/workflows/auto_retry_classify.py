"""Job failure classification and step log inspection for tools/workflows/auto_retry.py."""

from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING, Any, Literal

from tools.workflows.auto_retry_quota import RATE_LIMIT_MARKERS, matches_any
from tools.workflows.gh_api import gh_run, slurp_dict_items

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

JobClass = Literal["deterministic", "timeout", "rate_limit", "clean"]
FailureCategory = Literal["timeout", "rate_limit", "cancel", "generic_exit", "other"]
_TIMEOUT_MARKERS: tuple[str, ...] = (
    "timed out after",
    "exceeded the maximum execution time",
)
_COMPANION_CANCEL_MARKERS: tuple[str, ...] = (
    "the operation was canceled",
    "the operation was cancelled",
)
_GENERIC_EXIT_PREFIX = "process completed with exit code"
_TEST_FAILURE_MARKERS: tuple[str, ...] = ("=== failures ===", "assertionerror")
_DETERMINISTIC_CONCLUSIONS: frozenset[str] = frozenset(
    {"startup_failure", "action_required"},
)
_RETRYABLE_ZERO_FAILURE_CONCLUSIONS: frozenset[str] = frozenset(
    {"timed_out", "cancelled", "failure"},
)
_ISO_TS_RE: re.Pattern[str] = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})",
)
_FRAC_RE: re.Pattern[str] = re.compile(r"\.\d+")
_LOG_TAIL_CHARS = 16_384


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


def _job_log_has_rate_limit(
    repo: str,
    job_id: int,
    failed_step: Mapping[str, Any],
) -> bool:
    """Inspect `failed_step`'s log window on `job_id` for GitHub API rate-limit errors."""
    raw_log = gh_run(
        ["api", "--allow-escape-sequences", f"repos/{repo}/actions/jobs/{job_id}/logs"],
    )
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
    annotations = slurp_dict_items(
        f"repos/{repo}/check-runs/{job_id}/annotations?per_page=100",
    )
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


def classify_single_job(repo: str, job: Mapping[str, Any]) -> JobClass:
    """Classify one job record as `'deterministic'`, `'timeout'`, `'rate_limit'`, or `'clean'`."""
    conclusion = str(job.get("conclusion") or "")
    if conclusion in _DETERMINISTIC_CONCLUSIONS:
        return "deterministic"

    failed_steps = _failed_step_records(job)
    if failed_steps:
        job_id = int(job.get("id") or 0)
        return _classify_failed_steps(repo, job_id, failed_steps)

    return "timeout" if conclusion in _RETRYABLE_ZERO_FAILURE_CONCLUSIONS else "clean"
