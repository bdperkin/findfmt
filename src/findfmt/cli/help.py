"""Comprehensive help reference manual and tag inspection callbacks."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

import typer

from findfmt.cli._help_text import (
    _DEFAULT_PANEL,
    _PANEL_ORDER,
    APP_HELP,
    CLI_EPILOG,
    HELP_ABSOLUTE,
    HELP_ALL_TAGS,
    HELP_ALLOW_OUTSIDE_ROOT,
    HELP_ANSI_LINES,
    HELP_CLASSIFIER,
    HELP_CLASSIFY,
    HELP_COLOR,
    HELP_CONFIG,
    HELP_CP437,
    HELP_CSV_SAFE,
    HELP_CTIME,
    HELP_DEVICE,
    HELP_DIAGNOSTICS,
    HELP_DIRS_FIRST,
    HELP_DIRS_ONLY,
    HELP_DU,
    HELP_EXCLUDE_PATTERN,
    HELP_EXCLUDE_TAGS,
    HELP_EXIT_STATUS,
    HELP_FILE_LIMIT,
    HELP_FILES_FIRST,
    HELP_FOLLOW_SYMLINKS,
    HELP_FORMAT,
    HELP_FROM_FILE,
    HELP_GENERATE_CONFIG,
    HELP_GITIGNORE_FILE,
    HELP_GROUP,
    HELP_HELP_ALL,
    HELP_HIDDEN,
    HELP_HIDE_CONTROL_CHARS,
    HELP_HTML,
    HELP_HUMAN_READABLE,
    HELP_HYPERLINK,
    HELP_HYPERLINK_AUTHORITY,
    HELP_HYPERLINK_SCHEMA,
    HELP_IGNORE_CASE,
    HELP_IGNORE_FILE,
    HELP_IGNORE_TYPE,
    HELP_INODES,
    HELP_INTRO,
    HELP_JSON,
    HELP_KNOWN_TAGS,
    HELP_LIST_TAGS,
    HELP_LITERAL,
    HELP_LOCALE,
    HELP_MATCH_DIRS,
    HELP_MAX_DEPTH,
    HELP_MTIME,
    HELP_NO_CONFIG,
    HELP_NO_IGNORE,
    HELP_NO_INDENT,
    HELP_NO_LINKS,
    HELP_OFFLINE,
    HELP_ONE_FILE_SYSTEM,
    HELP_OUTPUT,
    HELP_OUTRO,
    HELP_PAGER,
    HELP_PATHS,
    HELP_PATTERN,
    HELP_PERMISSIONS,
    HELP_PRINT0,
    HELP_PRUNE,
    HELP_QUOTE_NAME,
    HELP_RELATIVE,
    HELP_REVERSE,
    HELP_SHEBANG,
    HELP_SHOW_CONFIG,
    HELP_SI,
    HELP_SIZE,
    HELP_SORT,
    HELP_SUMMARY,
    HELP_TABLE_STYLE,
    HELP_TAGS,
    HELP_TIME_FORMAT,
    HELP_TITLE,
    HELP_TREE,
    HELP_UNSORTED,
    HELP_USER,
    HELP_VERBOSE,
    HELP_VERSION,
    HELP_XML,
    get_manual_footer,
)
from findfmt.cli.diagnostics import get_version
from findfmt.i18n import _

if TYPE_CHECKING:
    from collections.abc import Sequence

    from typer.core import _click

__all__ = [
    "APP_HELP",
    "CLI_EPILOG",
    "HELP_ABSOLUTE",
    "HELP_ALLOW_OUTSIDE_ROOT",
    "HELP_ALL_TAGS",
    "HELP_ANSI_LINES",
    "HELP_CLASSIFIER",
    "HELP_CLASSIFY",
    "HELP_COLOR",
    "HELP_CONFIG",
    "HELP_CP437",
    "HELP_CSV_SAFE",
    "HELP_CTIME",
    "HELP_DEVICE",
    "HELP_DIAGNOSTICS",
    "HELP_DIRS_FIRST",
    "HELP_DIRS_ONLY",
    "HELP_DU",
    "HELP_EXCLUDE_PATTERN",
    "HELP_EXCLUDE_TAGS",
    "HELP_EXIT_STATUS",
    "HELP_FILES_FIRST",
    "HELP_FILE_LIMIT",
    "HELP_FOLLOW_SYMLINKS",
    "HELP_FORMAT",
    "HELP_FROM_FILE",
    "HELP_GENERATE_CONFIG",
    "HELP_GITIGNORE_FILE",
    "HELP_GROUP",
    "HELP_HELP_ALL",
    "HELP_HIDDEN",
    "HELP_HIDE_CONTROL_CHARS",
    "HELP_HTML",
    "HELP_HUMAN_READABLE",
    "HELP_IGNORE_CASE",
    "HELP_IGNORE_FILE",
    "HELP_IGNORE_TYPE",
    "HELP_INODES",
    "HELP_INTRO",
    "HELP_KNOWN_TAGS",
    "HELP_LIST_TAGS",
    "HELP_LITERAL",
    "HELP_LOCALE",
    "HELP_MATCH_DIRS",
    "HELP_MAX_DEPTH",
    "HELP_MTIME",
    "HELP_NO_CONFIG",
    "HELP_NO_IGNORE",
    "HELP_NO_INDENT",
    "HELP_NO_LINKS",
    "HELP_OFFLINE",
    "HELP_ONE_FILE_SYSTEM",
    "HELP_OUTPUT",
    "HELP_OUTRO",
    "HELP_PAGER",
    "HELP_PATHS",
    "HELP_PATTERN",
    "HELP_PERMISSIONS",
    "HELP_PRINT0",
    "HELP_PRUNE",
    "HELP_QUOTE_NAME",
    "HELP_RELATIVE",
    "HELP_REVERSE",
    "HELP_SHEBANG",
    "HELP_SHOW_CONFIG",
    "HELP_SI",
    "HELP_SIZE",
    "HELP_SORT",
    "HELP_SUMMARY",
    "HELP_TABLE_STYLE",
    "HELP_TAGS",
    "HELP_TIME_FORMAT",
    "HELP_TITLE",
    "HELP_TREE",
    "HELP_UNSORTED",
    "HELP_USER",
    "HELP_VERBOSE",
    "HELP_VERSION",
    "HELP_XML",
    "get_help_all",
    "help_all_callback",
    "known_tags_callback",
]
_INTERNAL_REEXPORTS = (
    HELP_HYPERLINK,
    HELP_HYPERLINK_AUTHORITY,
    HELP_HYPERLINK_SCHEMA,
    HELP_JSON,
)


def _order_flags(flags: Sequence[str]) -> list[str]:
    """Order option flags with long options preceding short options."""
    long_flags = [flag for flag in flags if flag.startswith("--")]
    short_flags = [flag for flag in flags if not flag.startswith("--")]
    return [*long_flags, *short_flags]


def _format_option_spec(param: _click.Parameter) -> str:
    """Format the flag specification and metavar for a Click option parameter."""
    primary = ", ".join(_order_flags(param.opts))
    secondary_opts: Sequence[str] = param.secondary_opts
    spec = f"{primary} / {', '.join(_order_flags(secondary_opts))}" if secondary_opts else primary
    if not getattr(param, "is_flag", False):
        return _("{spec} <value>").format(spec=spec)

    return spec


def _format_option_description(param: _click.Parameter) -> str:
    """Format the help description and choice list for a Click option parameter."""
    raw_help = str(getattr(param, "help", None) or "")
    description = _(raw_help).replace("-rw-r--r--", "drwxr-xr-x")
    type_source = getattr(param, "type", None) or getattr(
        param,
        "type_descriptor",
        None,
    )
    choices = getattr(type_source, "choices", None)
    if choices is not None:
        choices_str = ", ".join(str(getattr(choice, "value", choice)) for choice in choices)
        return _("{description} (choices: {choices})").format(
            description=description,
            choices=choices_str,
        )

    return description


def get_help_all(prog_name: str = "findfmt") -> str:
    """Compile comprehensive help reference manual from Click command introspection.

    Args:
        prog_name: Invoked command name to display in the Usage line.

    Returns:
        Formatted multi-line manual text string ending in a newline.
    """
    app = importlib.import_module("findfmt.cli.main").app
    get_command = importlib.import_module("typer.main").get_command
    command = get_command(app)
    ctx = command.context_class(command)
    groups: dict[str, list[str]] = {panel: [] for panel in _PANEL_ORDER}
    for param in command.get_params(ctx):
        if not any(opt.startswith("-") for opt in param.opts):
            continue

        panel = str(getattr(param, "rich_help_panel", None) or _DEFAULT_PANEL)
        spec = _format_option_spec(param)
        desc = _format_option_description(param)
        groups.setdefault(panel, []).append(f"  {spec:<29} {desc}\n")

    sections = [
        _("{panel}:").format(panel=_(panel)) + f"\n{''.join(lines)}" for panel, lines in groups.items()
    ]
    header = _("findfmt {version} - Comprehensive CLI Reference").format(version=get_version()) + "\n\n"
    usage = _("Usage: {prog_name} [OPTIONS] [paths]...").format(prog_name=prog_name) + "\n\n"
    return f"{header}{usage}" + "\n".join(sections) + f"\n{get_manual_footer()}"


def help_all_callback(
    ctx: typer.Context | bool | None = None,
    value: bool = False,
) -> None:
    """Display comprehensive help reference and exit.

    Args:
        ctx: Typer context, if provided by Click callback.
        value: Boolean flag indicating if help-all flag was passed.

    Raises:
        typer.Exit: Upon printing comprehensive help reference.
    """
    if isinstance(ctx, bool):
        value = ctx
        ctx = None

    if value:
        display_with_pager = importlib.import_module(
            "findfmt.cli.pager",
        ).display_with_pager
        prog_name = (ctx.info_name or "findfmt") if ctx is not None else "findfmt"
        display_with_pager(get_help_all(prog_name=prog_name), ctx=ctx)
        raise typer.Exit(code=0)


def known_tags_callback(
    ctx: typer.Context | bool | None = None,
    value: bool = False,
) -> None:
    """List all known classification tags supported by the engine and exit.

    Args:
        ctx: Typer context, if provided by Click callback.
        value: Boolean flag indicating if known-tags flag was passed.

    Raises:
        typer.Exit: Upon printing known tags.
    """
    if isinstance(ctx, bool):
        value = ctx
        ctx = None

    if value:
        get_known_tags = importlib.import_module("findfmt.classifier").get_known_tags
        display_with_pager = importlib.import_module(
            "findfmt.cli.pager",
        ).display_with_pager
        content = "".join(f"{tag}\n" for tag in sorted(get_known_tags()))
        display_with_pager(content, ctx=ctx)
        raise typer.Exit(code=0)
