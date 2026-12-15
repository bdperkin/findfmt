"""Shared GitHub CLI (`gh`) execution and pagination helpers for workflow scripts."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

BOT_LOGINS: frozenset[str] = frozenset(
    {"github-actions[bot]", "github-actions", "app/github-actions"},
)
LOGIN_RE: re.Pattern[str] = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")


class GhCommandError(RuntimeError):
    """Raised when a `gh` CLI subprocess exits with a non-zero status code."""

    def __init__(self, returncode: int, stderr: str = "") -> None:
        """Record the failing subprocess exit code and captured stderr."""
        msg = f"gh command exited with status {returncode}"
        super().__init__(msg)
        self.returncode = returncode
        self.stderr = stderr


def gh_run(args: Sequence[str], *, payload: Mapping[str, str] | None = None) -> str:
    """Execute `gh` with optional JSON stdin payload and return stdout."""
    stdin_text = json.dumps(dict(payload)) if payload is not None else None
    proc = subprocess.run(
        ["gh", *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise GhCommandError(proc.returncode, proc.stderr)

    return proc.stdout


def gh_json(args: Sequence[str], *, payload: Mapping[str, str] | None = None) -> object:
    """Execute `gh api` and decode non-empty JSON stdout."""
    stdout = gh_run(["api", *args], payload=payload)
    return json.loads(stdout) if stdout.strip() else None


def gh_json_dict(
    args: Sequence[str],
    *,
    payload: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """Execute `gh api` and return a JSON object mapping, or None when empty/non-dict."""
    data = gh_json(args, payload=payload)
    return cast("dict[str, Any]", data) if isinstance(data, dict) else None


def slurp_dict_items(endpoint: str) -> list[dict[str, Any]]:
    """Fetch a paginated `gh api --paginate --slurp` list endpoint and flatten dict items."""
    pages = gh_json(["--paginate", "--slurp", endpoint])
    if not isinstance(pages, list):
        return []

    return [
        cast("dict[str, Any]", item)
        for page in pages
        if isinstance(page, list)
        for item in page
        if isinstance(item, dict)
    ]


def find_bot_comment(repo: str, item_num: int, marker: str) -> dict[str, Any] | None:
    """Return the first existing `github-actions` bot comment containing `marker`, if any."""
    comments = slurp_dict_items(f"repos/{repo}/issues/{item_num}/comments")
    return next(
        (
            comment
            for comment in comments
            if marker in str(comment.get("body", ""))
            and str((comment.get("user") or {}).get("login", "")) in BOT_LOGINS
        ),
        None,
    )


def post_issue_comment(repo: str, item_num: int, body: str) -> None:
    """Create a new issue or pull request comment via `gh api`."""
    gh_json(
        ["-X", "POST", f"repos/{repo}/issues/{item_num}/comments", "--input", "-"],
        payload={"body": body},
    )
