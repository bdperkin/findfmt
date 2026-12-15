"""Greet first-time issue and pull request contributors via GitHub REST API (#635, #771, #828)."""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from tools.workflows.gh_api import (
    LOGIN_RE,
    GhCommandError,
    find_bot_comment,
    post_issue_comment,
    slurp_dict_items,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

FIRST_ISSUE_MARKER = "<!-- findfmt-first-issue-welcome -->"
FIRST_PR_MARKER = "<!-- findfmt-first-pr-welcome -->"


class _InvalidAuthorError(ValueError):
    """Raised when an untrusted GitHub login fails strict identifier validation."""


def _render_issue_welcome(repo: str, author: str) -> str:
    """Render the welcome comment body for a contributor's first opened issue."""
    return "\n".join(
        [
            FIRST_ISSUE_MARKER,
            f"Welcome to `findfmt`, @{author}, and thank you for opening your first issue! 👋",
            "",
            "To help maintainers triage and resolve your report or proposal quickly, please review:",
            f"- [Contributing Guidelines](https://github.com/{repo}/blob/main/CONTRIBUTING.md)",
            f"- [Issue Templates](https://github.com/{repo}/issues/new/choose)",
            f"- [Support Resources](https://github.com/{repo}/blob/main/SUPPORT.md)",
            f"- [Code of Conduct](https://github.com/{repo}/blob/main/CODE_OF_CONDUCT.md)",
        ],
    )


def _render_pr_welcome(repo: str, author: str) -> str:
    """Render the welcome comment body for a contributor's first opened pull request."""
    contrib_url = f"https://github.com/{repo}/blob/main/CONTRIBUTING.md"
    coc_url = f"https://github.com/{repo}/blob/main/CODE_OF_CONDUCT.md"
    return "\n".join(
        [
            FIRST_PR_MARKER,
            f"Welcome to `findfmt`, @{author}, and thank you for opening your first pull request! 🎉",
            "",
            "Before review, please double-check a few quick project conventions:",
            "- **PR Title & Commits:** Follow",
            f"  [Conventional Commits]({contrib_url}#5-commit-message-conventions)",
            "  and include DCO sign-off (`git commit -s`).",
            "- **Local Quality Suite:** Run `uv run pre-commit run --all-files` and",
            "  `uv run python tools/verify_quality.py` (100% statement and branch coverage).",
            "- **Docs Previews:** If your PR updates `docs/source/`, Read the Docs will",
            "  publish a live preview automatically.",
            "- **Community Standards:** Please review our",
            f"  [Contributing Guidelines]({contrib_url})",
            f"  and [Code of Conduct]({coc_url}).",
        ],
    )


def _has_prior_contribution(
    items: Sequence[Mapping[str, Any]],
    item_num: int,
    *,
    is_issue_event: bool,
) -> bool:
    """Return True if `items` contains an earlier issue (or PR) authored by the same user."""
    if is_issue_event:
        return any("pull_request" not in item and int(item.get("number", 0)) < item_num for item in items)

    return any("pull_request" in item and int(item.get("number", 0)) < item_num for item in items)


def _greet_item(repo: str, item_num: int, author: str, *, is_issue_event: bool) -> None:
    """Post a first-contribution greeting on `item_num` unless prior history or a greeting exists."""
    if not LOGIN_RE.fullmatch(author):
        sys.stderr.write(f"::error::Invalid AUTHOR login: {author!r}\n")
        raise _InvalidAuthorError(author)

    encoded_author = quote(author, safe="")
    items = slurp_dict_items(
        f"repos/{repo}/issues?creator={encoded_author}&state=all&per_page=100",
    )
    if _has_prior_contribution(items, item_num, is_issue_event=is_issue_event):
        return

    marker = FIRST_ISSUE_MARKER if is_issue_event else FIRST_PR_MARKER
    if find_bot_comment(repo, item_num, marker) is not None:
        return

    body = _render_issue_welcome(repo, author) if is_issue_event else _render_pr_welcome(repo, author)
    post_issue_comment(repo, item_num, body)


def _greet_matching_prs(
    repo: str,
    head_owner: str,
    head_branch: str,
    head_sha: str,
) -> None:
    """Resolve non-bot open pull requests matching `head_sha` and greet first-time PR authors."""
    if not (head_owner and head_branch and head_sha):
        return

    head_ref = quote(f"{head_owner}:{head_branch}", safe=":")
    pulls = slurp_dict_items(
        f"repos/{repo}/pulls?state=open&base=main&head={head_ref}&per_page=100",
    )
    for pr in pulls:
        if (
            str((pr.get("head") or {}).get("sha", "")) == head_sha
            and str((pr.get("user") or {}).get("type", "")) != "Bot"
        ):
            login = str((pr.get("user") or {}).get("login", "")).strip()
            _greet_item(repo, int(pr["number"]), login, is_issue_event=False)


def main() -> int:
    """Dispatch first-issue or first-PR welcome greeting based on `EVENT_NAME`."""
    repo = os.environ["REPO"]
    event_name = os.environ["EVENT_NAME"]
    try:
        if event_name == "issues":
            _greet_item(
                repo,
                int(os.environ["ISSUE_NUMBER"]),
                os.environ.get("ISSUE_AUTHOR", "").strip(),
                is_issue_event=True,
            )
        else:
            _greet_matching_prs(
                repo,
                os.environ.get("HEAD_OWNER", "").strip(),
                os.environ.get("HEAD_BRANCH", "").strip(),
                os.environ.get("HEAD_SHA", "").strip(),
            )
    except _InvalidAuthorError:
        return 1
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
