"""Raw argv option scanning and SystemExit mapping helpers for `findfmt.cli.entrypoints`."""

from __future__ import annotations

import importlib
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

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
        "--file-limit",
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
_SHORT_OPTIONS_WITH_VALUE: frozenset[str] = frozenset(
    opt for opt in _OPTIONS_WITH_VALUE if not opt.startswith("--")
)


def _scan_short_bundle(arg: str) -> tuple[list[str], bool]:
    """Expand a short option token into yielded flags and whether it consumes the next token."""
    flags: list[str] = []
    for idx in range(1, len(arg)):
        short_flag = f"-{arg[idx]}"
        flags.append(short_flag)
        if short_flag in _SHORT_OPTIONS_WITH_VALUE:
            return flags, idx + 1 == len(arg)

    return flags, False


def _iter_option_flags(args: Sequence[str]) -> Iterator[str]:
    """Yield option flag names before '--', skipping option values and expanding bundles."""
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            break

        if arg.startswith("--"):
            flag, has_eq, _ = arg.partition("=")
            yield flag
            i += 2 if not has_eq and flag in _OPTIONS_WITH_VALUE else 1
            continue

        if arg.startswith("-") and len(arg) > 1:
            flags, consumes_next = _scan_short_bundle(arg)
            yield from flags
            i += 2 if consumes_next else 1
            continue

        i += 1


def _has_option(args: Sequence[str], option_names: set[str] | frozenset[str]) -> bool:
    """Check if any option flag is present in args before '--', respecting option values.

    Args:
        args: Sequence of command-line arguments.
        option_names: Set of option flag names to check.

    Returns:
        True if any option matches, False otherwise.
    """
    return any(flag in option_names for flag in _iter_option_flags(args))


def _consume_option(arg: str, next_arg: str | None) -> int:
    """Return number of arguments consumed by this option token.

    Args:
        arg: Current argument string.
        next_arg: Subsequent argument string, if available.

    Returns:
        Number of arguments consumed (1 or 2).
    """
    if next_arg is None or not arg.startswith("-") or len(arg) <= 1:
        return 1

    if arg.startswith("--"):
        return 2 if "=" not in arg and arg in _OPTIONS_WITH_VALUE else 1

    _, consumes_next = _scan_short_bundle(arg)
    return 2 if consumes_next else 1


def _extract_first_positional(args: Sequence[str]) -> tuple[str | None, list[str]]:
    """Extract the first positional argument before '--', preserving option structure.

    Args:
        args: Sequence of raw command-line tokens.

    Returns:
        Tuple of (first positional argument or None, remaining arguments).
    """
    first_pos: str | None = None
    remaining: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            remaining.extend(args[i:])
            break

        if arg.startswith("-") and arg != "-":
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


def _step_config_arg(
    arg: str,
    next_arg: str | None,
    config_path: str | None,
    *,
    no_config: bool,
    show_config: bool,
) -> tuple[str | None, bool, bool, int]:
    """Process one argv token for config pre-scanning and return updated state and step size."""
    if arg == "--no-config":
        return config_path, True, show_config, 1

    if arg == "--show-config":
        return config_path, no_config, True, 1

    if arg == "--config":
        if next_arg is not None:
            return next_arg, no_config, show_config, 2

        return config_path, no_config, show_config, 1

    if arg.startswith("--config="):
        return arg.split("=", 1)[1], no_config, show_config, 1

    step = _consume_option(arg, next_arg) if arg.startswith("-") and arg != "-" else 1
    return config_path, no_config, show_config, step


def extract_config_args(
    args: list[str],
) -> tuple[str | None, bool, bool]:
    """Pre-scan command-line arguments for configuration-related flags.

    Respects POSIX '--' terminator and skips option values of other flags.

    Args:
        args: Raw command line argument list.

    Returns:
        Tuple of (config_path, no_config, show_config).
    """
    config_path: str | None = None
    no_config: bool = False
    show_config: bool = False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            break

        next_arg = args[i + 1] if i + 1 < len(args) else None
        config_path, no_config, show_config, step = _step_config_arg(
            arg,
            next_arg,
            config_path,
            no_config=no_config,
            show_config=show_config,
        )
        i += step

    return config_path, no_config, show_config


_STRICT_VERSION_FLAGS: frozenset[str] = frozenset({"--version", "-v", "-V"})


def _is_strict_plain_version_argv(args: Sequence[str]) -> bool:
    """Return True when every CLI argument is a plain version flag (no other flags or args)."""
    return bool(args) and all(arg in _STRICT_VERSION_FLAGS for arg in args)


def _handle_system_exit(exc: SystemExit) -> int:
    """Map SystemExit to an integer exit status code."""
    is_broken_pipe_wrapper = importlib.import_module(
        "findfmt.cli.signals",
    ).is_broken_pipe_wrapper
    if exc.code == 1 and (is_broken_pipe_wrapper(sys.stdout) or is_broken_pipe_wrapper(sys.stderr)):
        return 0

    if isinstance(exc.code, int):
        return exc.code

    return 0 if exc.code is None else 1
