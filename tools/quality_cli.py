"""CLI argument parser for `tools/verify_quality.py` and dependency matrix modes."""

from __future__ import annotations

import argparse
import sys

from tools.dep_matrix import VALID_FORK_STRATEGIES, VALID_PRERELEASES, VALID_RESOLUTIONS

__all__ = ["build_parser"]


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for verify_quality.py and dependency matrix modes."""
    parser = argparse.ArgumentParser(
        description="Run findfmt quality suite, multi-Python runner, or dependency matrix.",
    )
    parser.add_argument(
        "--list",
        dest="list_sessions",
        action="store_true",
        help="List supported Python interpreter sessions and dependency matrix cells.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--all-pythons",
        action="store_true",
        help="Run pytest across every supported Python interpreter (3.11-3.15).",
    )
    mode_group.add_argument(
        "--pythons",
        help="Comma-separated list of Python versions to test (e.g. '3.11,3.15').",
    )
    mode_group.add_argument(
        "--smoke",
        action="store_true",
        help="Run curated 2-cell PR dependency smoke matrix (M1, M2).",
    )
    mode_group.add_argument(
        "--full",
        action="store_true",
        help="Run all 6 pruned dependency matrix permutations (M1-M6).",
    )
    parser.add_argument(
        "--resolution",
        choices=VALID_RESOLUTIONS,
        help="uv --resolution mode.",
    )
    parser.add_argument(
        "--prerelease",
        choices=VALID_PRERELEASES,
        help="uv --prerelease mode.",
    )
    parser.add_argument(
        "--fork-strategy",
        choices=VALID_FORK_STRATEGIES,
        help="uv --fork-strategy mode.",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python interpreter version or path for ephemeral virtualenvs.",
    )
    return parser
