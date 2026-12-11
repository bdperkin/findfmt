"""CLI interactive pager dispatching, eager flag resolution, and help formatting."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any, TextIO

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import typer
import typer.core

from findfmt.cli._entrypoints_argv import _has_option
from findfmt.cli._pager_helpers import (
    _capture_help_output,
    _ensure_utf8_output,
    _extract_from_context,
    _extract_raw_args,
    _help_color_env,
    _is_utf8,
    resolve_color_flag,
    resolve_pager_flag,
)
from findfmt.cli.diagnostics import show_config_callback
from findfmt.cli.env_config import _canonical_target_key
from findfmt.cli.file_config import (
    extract_config_args,
    get_active_config_data,
    get_active_config_sources,
    reset_active_config,
    resolve_and_load_config,
)
from findfmt.cli.signals import (
    handle_broken_pipe,
    install_signal_handlers,
    is_broken_pipe_wrapper,
    trap_cli_signals,
)
from findfmt.cli.terminal import PagerController
from findfmt.i18n import set_locale

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from rich.pager import Pager
    from typer.core import _click

__all__ = [
    "FindfmtCommand",
    "display_with_pager",
    "resolve_color_flag",
    "resolve_pager_flag",
]

_INTERNAL_REEXPORTS = (
    _extract_from_context,
    _extract_raw_args,
    _help_color_env,
    _is_utf8,
)
_HELP_BYPASS_FLAGS: frozenset[str] = frozenset({"--help", "--help-all", "--generate-config"})


def display_with_pager(  # noqa: PLR0913 - wide CLI/config signature
    content: str,
    *,
    ctx: object = None,
    stream: TextIO | None = None,
    term_height: int | None = None,
    pager_impl: Pager | None = None,
    force_color: bool | None = None,
) -> None:
    """Display informational text via PagerController, honoring CLI flags and TTY.

    Args:
        content: Formatted multi-line text to display.
        ctx: Click/Typer context, if available.
        stream: Target output text stream (defaults to sys.stdout).
        term_height: Terminal height override for testing.
        pager_impl: Optional custom Rich Pager instance.
        force_color: Explicit color enable override flag.
    """
    pager_flag = resolve_pager_flag(ctx)
    color_flag = force_color if force_color is not None else resolve_color_flag(ctx)
    target_stream = stream if stream is not None else sys.stdout
    controller = PagerController(
        pager=pager_flag,
        stream=target_stream,
        term_height=term_height,
        pager_impl=pager_impl,
        force_color=color_flag,
    )
    try:
        controller.display(content)
    except BrokenPipeError:
        handle_broken_pipe(target_stream)


def _load_context_config(args: list[str]) -> tuple[Path | None, dict[str, Any]]:
    """Resolve configuration defaults for ``FindfmtCommand.make_context``."""
    config_path, no_config, _ = extract_config_args(args)
    if not _has_option(args, _HELP_BYPASS_FLAGS):
        return resolve_and_load_config(explicit_path=config_path, no_config=no_config)

    try:
        return resolve_and_load_config(explicit_path=config_path, no_config=no_config)
    except typer.Exit:
        reset_active_config()
        return None, {}


class FindfmtCommand(typer.core.TyperCommand):
    """Custom TyperCommand routing help output through interactive pager on TTY."""

    @override
    def make_context(
        self,
        info_name: str | None,
        args: list[str],
        parent: _click.Context | None = None,
        **extra: Any,
    ) -> _click.Context:
        """Create Click execution context with injected configuration defaults.

        Applies precedence: config file defaults < wrapper defaults < env < explicit CLI flags (#898).

        Args:
            info_name: Invoked command name.
            args: Command-line arguments.
            parent: Optional parent Click context.
            **extra: Extra keyword arguments for Context creation.

        Returns:
            Configured Click Context instance.
        """
        set_locale()
        path, defaults = _load_context_config(args)

        active_sources = get_active_config_sources()
        env_targets = {
            _canonical_target_key(raw_key)
            for raw_key, source_label in active_sources.items()
            if source_label == "env"
        }
        existing_defaults = extra.get("default_map")
        wrapper_defaults = dict(existing_defaults) if isinstance(existing_defaults, dict) else {}
        effective_wrapper_defaults = {
            key: val for key, val in wrapper_defaults.items() if key not in env_targets
        }
        merged_defaults = {**defaults, **effective_wrapper_defaults}

        extra["obj"] = {"argv": list(args)}
        extra["default_map"] = merged_defaults
        ctx = super().make_context(info_name, args, parent=parent, **extra)
        for key in effective_wrapper_defaults:
            source = ctx.get_parameter_source(key)
            if source is not None and source.name == "DEFAULT_MAP":
                ctx.set_parameter_source(key, type(source)["DEFAULT"])

        ctx.meta["findfmt_config_path"] = path
        ctx.meta["findfmt_config_data"] = get_active_config_data()
        ctx.meta["findfmt_config_sources"] = active_sources
        ctx.meta["findfmt_wrapper_defaults"] = wrapper_defaults
        if ctx.params.get("show_config"):
            show_config_callback(ctx=ctx, value=True)

        return ctx

    @override
    def format_help(self, ctx: _click.Context, formatter: _click.HelpFormatter) -> None:
        """Format and page command help text when appropriate.

        Args:
            ctx: Active Click context.
            formatter: Click help formatter.
        """
        content = _capture_help_output(self, ctx, formatter)
        if content:
            display_with_pager(content, ctx=ctx)

    @override
    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        """Execute command with graceful Unix signal and broken pipe handling."""
        _ensure_utf8_output()
        install_signal_handlers()
        try:
            with trap_cli_signals(standalone_mode=standalone_mode):
                return super().main(
                    args=args,
                    prog_name=prog_name,
                    complete_var=complete_var,
                    standalone_mode=standalone_mode,
                    windows_expand_args=windows_expand_args,
                    **extra,
                )
        except SystemExit as exc:
            if exc.code == 1 and (is_broken_pipe_wrapper(sys.stdout) or is_broken_pipe_wrapper(sys.stderr)):
                if standalone_mode:
                    sys.exit(0)

                return 0

            raise
