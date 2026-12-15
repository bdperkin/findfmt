"""GitHub API `core` quota probing and bounded reset-aware backoff for `auto_retry` (#820)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from tools.workflows.gh_api import GhCommandError, gh_json_dict

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

QuotaProbe = tuple[int, int] | Literal["rate_limited"] | None
RATE_LIMIT_MARKERS: tuple[str, ...] = (
    "api rate limit exceeded for ",
    "secondary rate limit",
    'level=info msg="rate limit exceeded.',
)
_PREFLIGHT_REMAINING_FLOOR = 10
_LOW_QUOTA_THRESHOLD = 100
_RESET_BUFFER_SECONDS = 5
_MIN_RATE_LIMIT_DELAY_SECONDS = 60
_MAX_BACKOFF_SECONDS = 600


@dataclass
class RetryClock:
    """Shared sleep-budget tracker (`<= 600s` total) and injectable clock callbacks."""

    now_fn: Callable[[], float]
    sleep_fn: Callable[[float], None]
    remaining_budget: int = _MAX_BACKOFF_SECONDS


def matches_any(text: str, markers: Sequence[str]) -> bool:
    """Return True when any substring in `markers` occurs in `text`."""
    return any(marker in text for marker in markers)


def _parse_core_rate_limit() -> QuotaProbe:
    """Query `GET /rate_limit` and return `(remaining, reset_epoch)`, `'rate_limited'`, or `None`."""
    try:
        payload = gh_json_dict(["rate_limit"])
    except GhCommandError as exc:
        if matches_any(exc.stderr.lower(), RATE_LIMIT_MARKERS):
            return "rate_limited"

        raise

    resources = payload.get("resources") if payload is not None else None
    core = resources.get("core") if isinstance(resources, dict) else None
    if not isinstance(core, dict):
        return None

    remaining = core.get("remaining")
    reset_at = core.get("reset")
    if not isinstance(remaining, int) or not isinstance(reset_at, int):
        return None

    return remaining, reset_at


def _plan_preflight_wait(quota: QuotaProbe, *, now: float, budget: int) -> int | None:
    """Return preflight sleep seconds (`0..budget`), or `None` if exhausted/rate-limited beyond `budget`."""
    if quota is None:
        return 0

    if quota == "rate_limited":
        return _MIN_RATE_LIMIT_DELAY_SECONDS if budget >= _MIN_RATE_LIMIT_DELAY_SECONDS else None

    remaining, reset_epoch = quota
    until_reset = max(0, reset_epoch - int(now)) + _RESET_BUFFER_SECONDS
    if remaining == 0 and until_reset > budget:
        return None

    if remaining < _PREFLIGHT_REMAINING_FLOOR and until_reset <= budget:
        return max(until_reset, 1)

    return 0


def _plan_recovery_wait(quota: QuotaProbe, *, now: float, budget: int) -> int | None:
    """Return post-classification rate-limit sleep (`1..budget`), or `None` if `budget` is insufficient."""
    if budget <= 0:
        return None

    if quota == "rate_limited":
        return _MIN_RATE_LIMIT_DELAY_SECONDS if budget >= _MIN_RATE_LIMIT_DELAY_SECONDS else None

    if quota is None:
        return min(_MIN_RATE_LIMIT_DELAY_SECONDS, budget)

    remaining, reset_epoch = quota
    until_reset = max(0, reset_epoch - int(now)) + _RESET_BUFFER_SECONDS
    if remaining == 0 and until_reset > budget:
        return None

    raw = until_reset if remaining < _LOW_QUOTA_THRESHOLD else _MIN_RATE_LIMIT_DELAY_SECONDS
    return min(max(raw, _MIN_RATE_LIMIT_DELAY_SECONDS), budget)


def _needs_post_sleep_verify(quota: QuotaProbe) -> bool:
    """Return True when the pre-sleep probe reported zero quota or hit a secondary rate limit."""
    return quota == "rate_limited" or (isinstance(quota, tuple) and quota[0] == 0)


def execute_quota_wait(clock: RetryClock, *, had_rate_limit: bool) -> tuple[bool, int]:
    """Apply bounded quota backoff and verify positive quota after waking from exhausted/rejected probes."""
    now = clock.now_fn()
    quota = _parse_core_rate_limit()
    delay = (
        _plan_recovery_wait(quota, now=now, budget=clock.remaining_budget)
        if had_rate_limit
        else _plan_preflight_wait(quota, now=now, budget=clock.remaining_budget)
    )
    if delay is None:
        return False, 0

    if delay == 0:
        return True, 0

    print(
        f"Waiting {delay}s for GitHub API rate-limit recovery (rate_limited={had_rate_limit}).",
    )
    clock.sleep_fn(delay)
    clock.remaining_budget -= delay
    if _needs_post_sleep_verify(quota) and _needs_post_sleep_verify(
        _parse_core_rate_limit(),
    ):
        return False, delay

    return True, delay
