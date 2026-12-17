"""UTF-8 stream normalization, eager flag resolution, and help capture for `findfmt.cli.pager`."""

from __future__ import annotations

import codecs
import contextlib
import copy
import io
import os
import sys
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import typer.core

from findfmt.cli._entrypoints_argv import _iter_option_flags
from findfmt.cli.terminal import is_color_enabled
from findfmt.i18n import N_, _

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping, Sequence

    from typer.core import _click

__all__ = [
    "resolve_color_flag",
    "resolve_pager_flag",
]
_CLICK_DEFAULT_HELP = N_("Show this message and exit.")


def _is_utf8(stream: object) -> bool:
    """Return whether a text stream already encodes as UTF-8 (under any alias)."""
    try:
        return codecs.lookup(getattr(stream, "encoding", None) or "utf-8").name == "utf-8"
    except LookupError:
        return False


def _ensure_utf8_output(
    streams: Sequence[object] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    platform: str = sys.platform,
) -> None:
    """Write UTF-8 to redirected standard streams on Windows, as Python 3.15 does (#496).

    Before Python 3.15 (PEP 686), Windows encodes redirected output with the ANSI code page, such
    as cp1252, which cannot encode help-panel borders or most non-Latin file names. An explicit
    ``PYTHONIOENCODING`` or ``PYTHONUTF8=0`` is respected. Elsewhere, the locale encoding is the
    terminal's real encoding and is left unchanged.

    Args:
        streams: Streams to check (defaults to ``sys.stdout`` and ``sys.stderr``).
        env: Environment variable mapping override.
        platform: Platform identifier override.
    """
    mapping = os.environ if env is None else env
    if platform != "win32" or "PYTHONIOENCODING" in mapping or mapping.get("PYTHONUTF8") == "0":
        return

    for stream in (sys.stdout, sys.stderr) if streams is None else streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure) and not _is_utf8(stream):
            reconfigure(
                encoding="utf-8",
                errors=getattr(stream, "errors", None) or "strict",
            )


def _extract_from_context(ctx: object | None) -> list[str] | None:
    """Extract argv from Click/Typer context args or obj dictionary.

    Args:
        ctx: Click/Typer context instance, if available.

    Returns:
        List of argument strings, or None if not found.
    """
    if ctx is None:
        return None

    args = getattr(ctx, "args", None)
    if isinstance(args, list | tuple) and args:
        return [str(x) for x in args]

    obj = getattr(ctx, "obj", None)
    if isinstance(obj, dict):
        cand = obj.get("argv")
        if isinstance(cand, list | tuple) and cand:
            return [str(x) for x in cand]

    return None


def _extract_raw_args(
    ctx: object = None,
    args: Sequence[str] | None = None,
) -> list[str]:
    """Extract raw argument string list from sequence, context, or sys.argv.

    Args:
        ctx: Click/Typer context, if available.
        args: Optional explicit sequence of argument strings.

    Returns:
        List of raw command-line argument strings.
    """
    if args is not None:
        return list(args)

    cand = _extract_from_context(ctx)
    if cand is not None:
        return cand

    return list(sys.argv[1:])


def resolve_pager_flag(
    ctx: object = None,
    *,
    args: Sequence[str] | None = None,
) -> bool | None:
    """Resolve explicit pager request from Click/Typer context or CLI arguments.

    Args:
        ctx: Click/Typer context, if available.
        args: Optional explicit sequence of argument strings.

    Returns:
        True if --pager requested, False if --no-pager requested, None for auto.
    """
    if ctx is not None:
        params = getattr(ctx, "params", {})
        if "pager" in params and params["pager"] is not None:
            return bool(params["pager"])

    raw_args = _extract_raw_args(ctx, args)
    result: bool | None = None
    for flag in _iter_option_flags(raw_args):
        if flag == "--no-pager":
            result = False
        elif flag == "--pager":
            result = True

    return result


def resolve_color_flag(
    ctx: object = None,
    *,
    args: Sequence[str] | None = None,
) -> bool | None:
    """Resolve explicit color output request from Click/Typer context or CLI arguments.

    Args:
        ctx: Click/Typer context, if available.
        args: Optional explicit sequence of argument strings.

    Returns:
        True if --color/-C requested, False if --no-color/-n requested, None for auto.
    """
    if ctx is not None:
        params = getattr(ctx, "params", {})
        if "color" in params and params["color"] is not None:
            return bool(params["color"])

    raw_args = _extract_raw_args(ctx, args)
    result: bool | None = None
    for flag in _iter_option_flags(raw_args):
        if flag in ("--no-color", "-n"):
            result = False
        elif flag in ("--color", "-C"):
            result = True

    return result


@contextlib.contextmanager
def _help_color_env(*, color_on: bool) -> Generator[None]:
    """Configure environment variables for Rich help color rendering without global mutation."""
    keys = ("TTY_COMPATIBLE", "FORCE_COLOR", "NO_COLOR", "TERM")
    saved = {key: os.environ.get(key) for key in keys}
    os.environ["TTY_COMPATIBLE"] = "1" if color_on else "0"
    os.environ["FORCE_COLOR"] = "1" if color_on else ""
    os.environ["NO_COLOR"] = "" if color_on else "1"
    if color_on and os.environ.get("TERM", "").strip().lower() in (
        "",
        "dumb",
        "unknown",
    ):
        os.environ["TERM"] = "ansi"

    try:
        yield
    finally:
        for key, val in saved.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


def _extract_locale_arg(args: Sequence[str]) -> str | None:
    """Extract the last explicit ``--locale`` or ``--lang`` value before ``--``."""
    selected: str | None = None
    index = 0
    total = len(args)
    while index < total:
        arg = args[index]
        if arg == "--":
            break

        if arg in ("--locale", "--lang"):
            if index + 1 < total:
                selected = args[index + 1]
                index += 2
                continue
        elif arg.startswith(("--locale=", "--lang=")):
            selected = arg.split("=", 1)[1]

        index += 1

    return selected


@runtime_checkable
class _HelpParam(Protocol):
    """Protocol for Click/Typer parameter objects exposing a mutable ``help`` string."""

    help: str | None


@runtime_checkable
class _PanelParam(Protocol):
    """Protocol for Typer parameter objects exposing a mutable ``rich_help_panel`` title."""

    rich_help_panel: str | None


def _localize_param(
    param: _click.Parameter,
    translate: Callable[[str], str],
    *,
    default_help: str | None = None,
) -> _click.Parameter:
    """Return a shallow copy of a Click/Typer parameter with localized help metadata."""
    localized = copy.copy(param)
    if isinstance(localized, _HelpParam):
        raw_help = localized.help if localized.help is not None else default_help
        if raw_help is not None:
            localized.help = translate(raw_help)

    if isinstance(localized, _PanelParam) and localized.rich_help_panel is not None:
        localized.rich_help_panel = translate(localized.rich_help_panel)

    return localized


def _localize_command_for_help(
    cmd: typer.core.TyperCommand,
    ctx: _click.Context,
) -> typer.core.TyperCommand:
    """Return a shallow copy of a Typer command with translated help text and panels."""
    localized = copy.copy(cmd)
    if localized.help is not None:
        localized.help = _(localized.help)

    if localized.epilog is not None:
        localized.epilog = _(localized.epilog)

    localized.params = [_localize_param(param, _) for param in cmd.params]
    help_opt = cmd.get_help_option(ctx)
    if help_opt is not None:
        localized.add_help_option = False
        localized.params.append(
            _localize_param(help_opt, _, default_help=_CLICK_DEFAULT_HELP),
        )

    return localized


def _capture_help_output(
    cmd: typer.core.TyperCommand,
    ctx: _click.Context,
    formatter: _click.HelpFormatter,
) -> str:
    """Capture formatted command help while preserving terminal ANSI color sequences.

    Args:
        cmd: Typer command instance to format help for.
        ctx: Active Click context.
        formatter: Click help formatter.

    Returns:
        Rendered help string.
    """
    color_flag = resolve_color_flag(ctx)
    color_on = is_color_enabled(sys.stdout, force_color=color_flag)
    localized_cmd = _localize_command_for_help(cmd, ctx)
    buf = io.StringIO()
    with _help_color_env(color_on=color_on), contextlib.redirect_stdout(buf):
        typer.core.TyperCommand.format_help(localized_cmd, ctx, formatter)

    content = buf.getvalue()
    if not content and formatter.getvalue():
        return formatter.getvalue()

    return content
