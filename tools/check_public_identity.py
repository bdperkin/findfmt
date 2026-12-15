"""Pre-commit hygiene check preventing personal home paths and non-public maintainer emails."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

_PERSONAL_HOME_PATH_RE = re.compile(
    r"(?:/home/|/Users/|[A-Za-z]:\\Users\\)"
    r"(?!(?:user|u|dev|runner)(?:[\\/\s'\"]|$))"
    r"[A-Za-z0-9._-]+",
)
_NON_PUBLIC_AUTHOR_EMAIL_RE = re.compile(
    r"Brandon Perkins\s*<(?!bdperkin@gmail\.com>)[A-Za-z0-9._%+-]+@[^>]+>",
)


def check_file(path: Path) -> list[str]:
    """Return identity or personal-path hygiene violations found in ``path``."""
    if not path.is_file():
        return []

    violations: list[str] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for line_no, line in enumerate(text.splitlines(), start=1):
        if _PERSONAL_HOME_PATH_RE.search(line):
            violations.append(
                f"{path}:{line_no}: personal home directory path detected",
            )

        if _NON_PUBLIC_AUTHOR_EMAIL_RE.search(line):
            violations.append(
                f"{path}:{line_no}: maintainer email must use public GitHub identity (bdperkin@gmail.com)",
            )

    return violations


def main(argv: Sequence[str] | None = None) -> int:
    """Validate provided text files for public-identity and home-path hygiene."""
    paths = [Path(arg) for arg in (argv if argv is not None else sys.argv[1:])]
    all_violations = [msg for path in paths for msg in check_file(path)]
    for msg in all_violations:
        sys.stderr.write(f"{msg}\n")

    return 1 if all_violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
