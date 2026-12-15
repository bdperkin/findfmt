"""CLI command wrappers and entry points for specialized aliases."""

from __future__ import annotations

import copy
import importlib
import sys
from typing import TYPE_CHECKING, Any

from findfmt.cli._entrypoints_argv import (
    _OPTIONS_WITH_VALUE,
    _consume_option,
    _extract_first_positional,
    _handle_system_exit,
    _has_option,
    _is_strict_plain_version_argv,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


def _(message: str) -> str:
    """Lazily translate CLI wrapper help strings without eager i18n import."""
    return str(importlib.import_module("findfmt.i18n")._(message))


_INTERNAL_REEXPORTS = (_OPTIONS_WITH_VALUE, _consume_option)
__all__ = [
    "main",
    "main_findfilefmt",
    "main_findfilemime",
    "main_findfiles",
    "main_findfmt0",
    "main_findshebang",
    "main_findsummary",
]


def _invoke_with_defaults(
    info_name: str,
    defaults: dict[str, Any],
    argv: Sequence[str] | None = None,
    help_text: Callable[[], str] | None = None,
) -> int:
    """Helper to invoke the main Typer command with injected default options.

    Args:
        info_name: Command name to display in usage and help.
        defaults: Default options to inject into Click context.
        argv: Optional command-line arguments (defaults to sys.argv[1:]).
        help_text: Optional custom help text for the command.

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    effective_args = list(argv) if argv is not None else list(sys.argv[1:])
    if _is_strict_plain_version_argv(effective_args):
        get_version = importlib.import_module("findfmt").get_version
        try:
            sys.stdout.write(f"findfmt {get_version()}\n")
            sys.stdout.flush()
        except BrokenPipeError:
            signals_mod = importlib.import_module("findfmt.cli.signals")
            typer_mod = importlib.import_module("typer")
            try:
                signals_mod.handle_broken_pipe(sys.stdout)
            except typer_mod.Exit as exc:
                return int(exc.exit_code)

        return 0

    typer_mod = importlib.import_module("typer")
    from findfmt.cli.main import app
    from findfmt.cli.signals import install_signal_handlers, trap_cli_signals

    install_signal_handlers()
    cmd = typer_mod.main.get_command(app)
    if help_text is not None:
        cmd = copy.copy(cmd)
        cmd.help = help_text()

    args_list = list(argv) if argv is not None else None
    try:
        with trap_cli_signals():
            return int(
                cmd.main(
                    args=args_list,
                    prog_name=info_name,
                    default_map=defaults,
                    obj={"argv": effective_args},
                ),
            )
    except SystemExit as exc:
        return _handle_system_exit(exc)
    except typer_mod.Exit as exc:
        return int(exc.exit_code)


def main(argv: Sequence[str] | None = None) -> int:
    """Main CLI entrypoint for findfmt.

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    return _invoke_with_defaults("findfmt", {}, argv=argv)


def main_findfiles(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findfiles' (findfmt --hidden).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    return _invoke_with_defaults(
        "findfiles",
        {"hidden": True},
        argv=argv,
        help_text=lambda: _(
            "Find all files and directories, including hidden files respecting .gitignore.",
        ),
    )


def main_findfilemime(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findfilemime' (findfmt --hidden --list-tags).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    return _invoke_with_defaults(
        "findfilemime",
        {"hidden": True, "list_tags": True},
        argv=argv,
        help_text=lambda: _(
            "Find files and list detected format and MIME tags, "
            "including hidden files respecting .gitignore.",
        ),
    )


def main_findfilefmt(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findfilefmt' (findfmt --hidden [--tag TAG]).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    raw_args = list(argv) if argv is not None else list(sys.argv[1:])
    defaults: dict[str, Any] = {"hidden": True}
    if not _has_option(raw_args, {"-t", "--type", "--tag"}):
        first_pos, remaining = _extract_first_positional(raw_args)
        if first_pos is not None:
            raw_args = ["--tag", first_pos, *remaining]

    return _invoke_with_defaults(
        "findfilefmt",
        defaults,
        argv=raw_args,
        help_text=lambda: _(
            "Find files by format tag, including hidden files respecting .gitignore.\n\n"
            "Optionally provide TAG as the first positional argument (e.g. 'findfilefmt python').",
        ),
    )


def main_findshebang(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findshebang' (findfmt --hidden [--shebang INTERPRETER]).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    raw_args = list(argv) if argv is not None else list(sys.argv[1:])
    defaults: dict[str, Any] = {"hidden": True}
    if not _has_option(raw_args, {"--shebang"}):
        first_pos, remaining = _extract_first_positional(raw_args)
        if first_pos is not None:
            raw_args = ["--shebang", first_pos, *remaining]

    return _invoke_with_defaults(
        "findshebang",
        defaults,
        argv=raw_args,
        help_text=lambda: _(
            "Find files by shebang interpreter pattern, including hidden files respecting "
            ".gitignore.\n\n"
            "Optionally provide INTERPRETER as the first positional argument "
            "(e.g. 'findshebang bash').",
        ),
    )


def main_findfmt0(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findfmt0' (findfmt --hidden --print0).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    return _invoke_with_defaults(
        "findfmt0",
        {"hidden": True, "print0": True},
        argv=argv,
        help_text=lambda: _(
            "Find files and output NUL-delimited paths (--print0), "
            "including hidden files respecting .gitignore.",
        ),
    )


def main_findsummary(argv: Sequence[str] | None = None) -> int:
    """Entry point for 'findsummary' (findfmt --hidden --summary).

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Integer exit code (0 for success, non-zero on error).
    """
    return _invoke_with_defaults(
        "findsummary",
        {"hidden": True, "summary": True},
        argv=argv,
        help_text=lambda: _(
            "Find files and print summary statistics to stderr, "
            "including hidden files respecting .gitignore.",
        ),
    )
