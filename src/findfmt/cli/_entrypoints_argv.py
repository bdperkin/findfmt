"""Raw argv option scanning and SystemExit mapping helpers for `findfmt.cli.entrypoints`."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from findfmt.cli.signals import is_broken_pipe_wrapper

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__: list[str] = []

_OPTIONS_WITH_VALUE: frozenset[str] = frozenset(
    {
        "-H",
        "-I",
        "-L",
        "-P",
        "-T",
        "-e",
        "-f",
        "-o",
        "-t",
        "--classifier",
        "--config",
        "--exclude",
        "--exclude-pattern",
        "--exclude-tag",
        "--filelimit",
        "--format",
        "--from-file",
        "--fromfile",
        "--gitignore-file",
        "--html",
        "--hyperlink-authority",
        "--hyperlink-schema",
        "--ignore-file",
        "--ignore-type",
        "--include-pattern",
        "--intro",
        "--lang",
        "--locale",
        "--max-depth",
        "--output",
        "--outro",
        "--pattern",
        "--shebang",
        "--sort",
        "--table-style",
        "--tag",
        "--time-format",
        "--timefmt",
        "--title",
        "--type",
    },
)


def _matches_option(arg: str, opt: str) -> bool:
    """Return True if a single argument token matches the given option flag."""
    if arg == opt or arg.startswith(f"{opt}="):
        return True

    return not opt.startswith("--") and arg.startswith(opt)


def _has_option(args: Sequence[str], option_names: set[str] | frozenset[str]) -> bool:
    """Check if any option name or prefix is present in args before '--'.

    Args:
        args: Sequence of command-line arguments.
        option_names: Set of option flag names to check.

    Returns:
        True if any option matches, False otherwise.
    """
    for arg in args:
        if arg == "--":
            break

        if any(_matches_option(arg, opt) for opt in option_names):
            return True

    return False


def _consume_option(arg: str, next_arg: str | None) -> int:
    """Return number of arguments consumed by this option flag.

    Args:
        arg: Current argument string.
        next_arg: Subsequent argument string, if available.

    Returns:
        Number of arguments consumed (1 or 2).
    """
    if "=" in arg or arg not in _OPTIONS_WITH_VALUE:
        return 1

    return 2 if next_arg is not None else 1


def _extract_first_positional(args: Sequence[str]) -> tuple[str | None, list[str]]:
    """Extract the first positional argument from args, preserving option structure.

    Args:
        args: Sequence of raw command-line tokens.

    Returns:
        Tuple of (first positional argument or None, remaining arguments).
    """
    first_pos: str | None = None
    remaining: list[str] = []
    i = 0
    passthrough = False

    while i < len(args):
        arg = args[i]
        if not passthrough and arg.startswith("-") and arg != "-":
            if arg == "--":
                passthrough = True
                remaining.append(arg)
                i += 1
            else:
                next_arg = args[i + 1] if i + 1 < len(args) else None
                count = _consume_option(arg, next_arg)
                remaining.extend(args[i : i + count])
                i += count

            continue

        if first_pos is None:
            first_pos = arg
        else:
            remaining.append(arg)

        i += 1

    return first_pos, remaining


def _handle_system_exit(exc: SystemExit) -> int:
    """Map SystemExit to an integer exit status code."""
    if exc.code == 1 and (is_broken_pipe_wrapper(sys.stdout) or is_broken_pipe_wrapper(sys.stderr)):
        return 0

    if isinstance(exc.code, int):
        return exc.code

    return 0 if exc.code is None else 1
