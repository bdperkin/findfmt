"""Validate pull request titles against Conventional Commits formatting (#692, #771)."""

from __future__ import annotations

import os
import re
import sys

CONVENTIONAL_TITLE_RE: re.Pattern[str] = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|sec|revert)"
    r"(\([a-zA-Z0-9_.,/-]+\))?!?: \S.*$",
)


def validate_pr_title(title: str) -> bool:
    """Return True when `title` conforms to the repository Conventional Commits pattern."""
    return CONVENTIONAL_TITLE_RE.fullmatch(title) is not None


def main() -> int:
    """Validate `PR_TITLE` from the environment and return a POSIX exit status."""
    title = os.environ.get("PR_TITLE", "")
    if not validate_pr_title(title):
        sys.stderr.write(
            f"Invalid PR title: {title!r}\n"
            "Expected Conventional Commits format: "
            "<type>[optional (<scope>)][optional !]: <description>\n"
            "Allowed types: feat, fix, docs, style, refactor, perf, "
            "test, build, ci, chore, sec, revert\n",
        )
        return 1

    print(f"Valid Conventional Commit PR title: {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
