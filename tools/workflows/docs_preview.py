"""Synchronize sticky Read the Docs preview comments on pull requests (#633, #771, #828)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from tools.workflows.gh_api import (
    GhCommandError,
    find_bot_comment,
    gh_json,
    post_issue_comment,
    slurp_dict_items,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

MARKER = "<!-- findfmt-docs-preview -->"
SLUG_RE: re.Pattern[str] = re.compile(r"[a-z0-9][a-z0-9-]*")
INCLUDED_PAGES: dict[str, str] = {
    "ACCESSIBILITY.md": "accessibility.html",
    "SECURITY.md": "security.html",
    "docs/performance.md": "quality/performance.html",
}
_EXCLUDED_SOURCE_PREFIXES: tuple[str, ...] = ("_static/", "_templates/", "locale/")
_DOC_SUFFIXES: frozenset[str] = frozenset({".md", ".rst"})


def _sanitize_cell(value: str) -> str:
    """Escape Markdown table delimiters and inline-code backticks in a file label."""
    return value.replace("\r", "").replace("\n", "").replace("|", "\\|").replace("`", "")


def _is_docs_path(path: str) -> bool:
    """Return True when `path` affects the Read the Docs Sphinx build."""
    return path == ".readthedocs.yaml" or path.startswith("docs/source/") or path in INCLUDED_PAGES


def _map_preview_entry(
    filename: str,
    status: str,
) -> tuple[bool, tuple[str, str] | None]:
    """Classify one changed PR file into `(docs_touched, optional_source_to_html_pair)`."""
    docs_touched = _is_docs_path(filename)
    if status == "removed":
        return docs_touched, None

    if filename in INCLUDED_PAGES:
        return docs_touched, (filename, INCLUDED_PAGES[filename])

    if not filename.startswith("docs/source/"):
        return docs_touched, None

    rel = filename.removeprefix("docs/source/")
    if rel.startswith(_EXCLUDED_SOURCE_PREFIXES) or PurePosixPath(rel).suffix not in _DOC_SUFFIXES:
        return docs_touched, None

    html_rel = PurePosixPath(rel).with_suffix(".html").as_posix()
    return docs_touched, (filename, html_rel)


def _collect_preview_pages(
    files: Sequence[Mapping[str, Any]],
) -> tuple[bool, list[tuple[str, str]]]:
    """Return `(docs_touched, sorted_unique_preview_entries)` for a pull request's file list."""
    docs_touched = False
    entries: set[tuple[str, str]] = set()
    for entry in files:
        prev_filename = str(entry.get("previous_filename", ""))
        touched, mapped = _map_preview_entry(
            str(entry.get("filename", "")),
            str(entry.get("status", "")),
        )
        docs_touched = docs_touched or touched or _is_docs_path(prev_filename)
        if mapped is not None:
            entries.add(mapped)

    return docs_touched, sorted(entries)


def _render_preview_body(
    slug: str,
    pr_num: int,
    page_entries: Sequence[tuple[str, str]],
) -> str:
    """Render the sticky Markdown comment body for Read the Docs pull request previews."""
    base_url = f"https://{slug}--{pr_num}.org.readthedocs.build/en/{pr_num}"
    lines = [
        MARKER,
        "### 📚 Documentation Preview",
        "",
        f"- **Live Site Root:** [{base_url}/]({base_url}/)",
        "",
    ]
    if page_entries:
        lines.extend(["| Source File | Preview Page |", "| :--- | :--- |"])
        for src_file, html_rel in page_entries:
            safe_src = _sanitize_cell(src_file)
            safe_label = _sanitize_cell(html_rel)
            encoded_rel = quote(html_rel, safe="/")
            lines.append(
                f"| `{safe_src}` | [`{safe_label}`]({base_url}/{encoded_rel}) |",
            )

        lines.append("")
    else:
        lines.extend(
            [
                (
                    "_Documentation build configuration or shared assets changed; "
                    "verify rendering from the site root above._"
                ),
                "",
            ],
        )

    lines.append(
        "_Preview URLs become active once the Read the Docs pull request build completes._",
    )
    return "\n".join(lines)


def _sync_pr(repo: str, slug: str, pr_num: int) -> None:
    """Create, update, or delete the sticky documentation preview comment on `pr_num`."""
    files = slurp_dict_items(f"repos/{repo}/pulls/{pr_num}/files")
    docs_touched, page_entries = _collect_preview_pages(files)
    existing = find_bot_comment(repo, pr_num, MARKER)
    if not docs_touched:
        if existing is not None:
            gh_json(["-X", "DELETE", f"repos/{repo}/issues/comments/{existing['id']}"])

        return

    body = _render_preview_body(slug, pr_num, page_entries)
    if existing is not None:
        if str(existing.get("body", "")) != body:
            comment_url = f"repos/{repo}/issues/comments/{existing['id']}"
            gh_json(
                ["-X", "PATCH", comment_url, "--input", "-"],
                payload={"body": body},
            )
    else:
        post_issue_comment(repo, pr_num, body)


def _matching_open_pr_numbers(
    repo: str,
    head_owner: str,
    head_branch: str,
    head_sha: str,
) -> list[int]:
    """Return open pull request numbers whose head branch and SHA match `head_sha`."""
    head_ref = quote(f"{head_owner}:{head_branch}", safe=":")
    open_prs = slurp_dict_items(
        f"repos/{repo}/pulls?state=open&base=main&head={head_ref}&per_page=100",
    )
    return [int(pr["number"]) for pr in open_prs if str((pr.get("head") or {}).get("sha", "")) == head_sha]


def main() -> int:
    """Resolve open pull requests matching the `workflow_run` head SHA and sync preview links."""
    repo = os.environ["REPO"]
    head_owner = os.environ.get("HEAD_OWNER", "").strip()
    head_branch = os.environ.get("HEAD_BRANCH", "").strip()
    head_sha = os.environ.get("HEAD_SHA", "").strip()
    slug = os.environ.get("RTD_SLUG", "").strip() or "findfmt"
    if not SLUG_RE.fullmatch(slug):
        sys.stderr.write(f"::error::Invalid READTHEDOCS_SLUG: {slug!r}\n")
        return 1

    if not (head_owner and head_branch and head_sha):
        return 0

    try:
        for matched_pr_num in _matching_open_pr_numbers(
            repo,
            head_owner,
            head_branch,
            head_sha,
        ):
            _sync_pr(repo, slug, matched_pr_num)
    except GhCommandError as exc:
        return exc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
