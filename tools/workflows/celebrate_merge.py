"""Congratulate contributors when their first pull request merges to `main` (#635, #771, #828)."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from tools.workflows.gh_api import (
    LOGIN_RE,
    GhCommandError,
    find_bot_comment,
    gh_json_dict,
    post_issue_comment,
    slurp_dict_items,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

MARKER = "<!-- findfmt-first-merge-welcome -->"
SHA_RE: re.Pattern[str] = re.compile(r"[0-9a-fA-F]{40}")
MERGED_PRS_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(
      states: MERGED, first: 100, after: $cursor,
      orderBy: {field: UPDATED_AT, direction: DESC}
    ) {
      pageInfo { hasNextPage endCursor }
      nodes { number mergedAt author { login } }
    }
  }
}
"""


@dataclass(frozen=True)
class RepoRef:
    """Repository full name (`owner/name`) and split GraphQL owner/name fields."""

    full_name: str
    owner: str
    name: str


def _parse_commit_shas(pushed_raw: str, commit_sha: str) -> list[str] | None:
    """Return deduplicated 40-hex commit SHAs from `PUSHED_SHAS` and `COMMIT_SHA`, or None if invalid."""
    raw_pushed = json.loads(pushed_raw or "[]")
    pushed_list = raw_pushed if isinstance(raw_pushed, list) else []
    candidates = [*pushed_list, commit_sha]
    shas = list(
        dict.fromkeys(str(sha).strip() for sha in candidates if str(sha).strip()),
    )
    if not shas or any(not SHA_RE.fullmatch(sha) for sha in shas):
        sys.stderr.write(f"::error::Invalid COMMIT_SHA range: {shas!r}\n")
        return None

    return shas


def _node_merged_earlier(
    node: Mapping[str, Any],
    pr_num: int,
    pr_author: str,
    pr_merged_at: datetime,
) -> bool:
    """Return True if GraphQL `node` represents an earlier merged PR by `pr_author`."""
    author_obj = node.get("author")
    login = str(author_obj.get("login", "")) if isinstance(author_obj, dict) else ""
    node_num = int(node.get("number", 0))
    if login.lower() != pr_author.lower() or node_num == pr_num:
        return False

    raw_merged = str(node.get("mergedAt") or "")
    node_merged = datetime.fromisoformat(raw_merged) if raw_merged else pr_merged_at
    return (node_merged, node_num) < (pr_merged_at, pr_num)


def _has_earlier_merged_pr(
    repo_ref: RepoRef,
    pr_num: int,
    pr_author: str,
    pr_merged_at: datetime,
) -> bool:
    """Paginate merged pull requests via GraphQL and return True if `pr_author` merged earlier."""
    cursor: str | None = None
    while True:
        gql_args = [
            "graphql",
            "-f",
            f"query={MERGED_PRS_QUERY}",
            "-F",
            f"owner={repo_ref.owner}",
            "-F",
            f"name={repo_ref.name}",
        ]
        if cursor is not None:
            gql_args.extend(["-F", f"cursor={cursor}"])

        resp = gh_json_dict(gql_args)
        if resp is None:
            return False

        prs = resp["data"]["repository"]["pullRequests"]
        for node in prs.get("nodes", []):
            if isinstance(node, dict) and _node_merged_earlier(
                node,
                pr_num,
                pr_author,
                pr_merged_at,
            ):
                return True

        page_info = prs.get("pageInfo", {})
        if not page_info.get("hasNextPage"):
            return False

        cursor = str(page_info.get("endCursor") or "")
        if not cursor:
            return False


def _render_celebration_body(repo: str, pr_author: str) -> str:
    """Render the celebratory comment body for a contributor's first merged pull request."""
    return "\n".join(
        [
            MARKER,
            f"Congratulations @{pr_author} on merging your first pull request into `findfmt`! 🚀🎉",
            "",
            "Thank you for helping improve the project. If you'd like to tackle another",
            "contribution, check out open",
            f"[`good first issue` and `help wanted` tasks](https://github.com/{repo}/issues).",
        ],
    )


def _celebrate_pr(
    repo_ref: RepoRef,
    pr_num: int,
    pr_author: str,
    pr_merged_at: datetime,
) -> int:
    """Congratulate `pr_author` on `pr_num` when it is their first merged pull request."""
    if not LOGIN_RE.fullmatch(pr_author):
        sys.stderr.write(f"::error::Invalid PR_AUTHOR login: {pr_author!r}\n")
        return 1

    if _has_earlier_merged_pr(repo_ref, pr_num, pr_author, pr_merged_at):
        return 0

    if find_bot_comment(repo_ref.full_name, pr_num, MARKER) is not None:
        return 0

    post_issue_comment(
        repo_ref.full_name,
        pr_num,
        _render_celebration_body(repo_ref.full_name, pr_author),
    )
    return 0


def _iter_merged_human_prs(
    repo: str,
    shas: Sequence[str],
) -> Iterator[tuple[int, str, datetime]]:
    """Yield deduplicated `(pr_number, login, merged_at)` records as each commit SHA is queried."""
    seen_prs: set[int] = set()
    for sha in shas:
        for pr in slurp_dict_items(f"repos/{repo}/commits/{sha}/pulls?per_page=100"):
            if not pr.get("merged_at") or str((pr.get("user") or {}).get("type", "")) == "Bot":
                continue

            pr_number = int(pr["number"])
            if pr_number not in seen_prs:
                seen_prs.add(pr_number)
                login = str((pr.get("user") or {}).get("login", "")).strip()
                yield pr_number, login, datetime.fromisoformat(str(pr["merged_at"]))


def main() -> int:
    """Inspect commits pushed to `main` and congratulate first-time merged PR contributors."""
    repo = os.environ["REPO"]
    owner, name = repo.split("/", 1)
    repo_ref = RepoRef(full_name=repo, owner=owner, name=name)
    shas = _parse_commit_shas(
        os.environ.get("PUSHED_SHAS", ""),
        os.environ.get("COMMIT_SHA", ""),
    )
    if shas is None:
        return 1

    try:
        for pr_number, login, merged_at in _iter_merged_human_prs(repo, shas):
            rc = _celebrate_pr(repo_ref, pr_number, login, merged_at)
            if rc != 0:
                return rc
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
