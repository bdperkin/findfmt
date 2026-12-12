"""Entry point for python -m findfmt."""

from __future__ import annotations

import sys

from findfmt.cli.entrypoints import main

__all__: list[str] = []

if __name__ == "__main__":
    sys.exit(main())
