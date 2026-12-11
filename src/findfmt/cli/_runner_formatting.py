"""Format precedence resolution and formatter option assembly for `findfmt.cli.runner`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, TextIO

import typer

from findfmt.cli.diagnostics import emit_cli_error
from findfmt.cli.output_sink import OutputSink, open_output_sink, reconfigure_surrogateescape
from findfmt.cli.terminal import _reconfigure_cp437, is_color_enabled
from findfmt.exceptions import FindFmtError
from findfmt.formatters import OutputFormat

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from findfmt.formatters.base import Formatter
    from findfmt.models import TraversalConfig

__all__ = [
    "FormatterRenderOptions",
    "build_formatter_kwargs",
    "create_formatter",
    "prepare_output_sink",
    "resolve_effective_format",
]


@dataclass(frozen=True)
class FormatterRenderOptions:
    """Presentation and markup options forwarded to output formatters."""

    effective_format: OutputFormat
    no_indent: bool
    ansi_lines: bool
    cp437: bool
    table_style: str | None
    color: bool | None
    html: str | None
    title: str | None
    intro: Path | None
    outro: Path | None
    no_links: bool


def resolve_effective_format(
    output_format: OutputFormat,
    *,
    xml: bool,
    html: str | None,
    tree: bool,
    json: bool = False,
) -> OutputFormat:
    """Resolve effective serialization format taking precedence rules into account."""
    if xml:
        return OutputFormat.XML

    if html is not None:
        return OutputFormat.HTML

    if json:
        return OutputFormat.JSON

    if tree:
        return OutputFormat.TREE

    return output_format


def _append_html_kwargs(
    kwargs: dict[str, object],
    config: TraversalConfig,
    opts: FormatterRenderOptions,
) -> None:
    """Populate HTML-specific template and hyperlink arguments."""
    kwargs["base_href"] = opts.html if opts.html is not None else config.base_href
    kwargs["title"] = opts.title if opts.title is not None else config.html_title
    kwargs["intro_file"] = opts.intro if opts.intro is not None else config.intro_file
    kwargs["outro_file"] = opts.outro if opts.outro is not None else config.outro_file
    kwargs["no_links"] = opts.no_links or config.no_links


def build_formatter_kwargs(
    config: TraversalConfig,
    opts: FormatterRenderOptions,
    target_stream: TextIO,
    *,
    is_tty: bool,
) -> dict[str, object]:
    """Assemble keyword arguments dictionary for target output formatter."""
    effective_format = opts.effective_format
    if config.null_delimited or (effective_format == OutputFormat.TEXT and config.literal):
        effective_literal, effective_hide_control_chars = True, False
    elif effective_format == OutputFormat.TEXT and config.hide_control_chars:
        effective_literal, effective_hide_control_chars = False, True
    elif effective_format == OutputFormat.TEXT:
        effective_literal, effective_hide_control_chars = not is_tty, is_tty
    else:
        effective_literal, effective_hide_control_chars = config.literal, config.hide_control_chars

    kwargs: dict[str, object] = {
        "no_indent": opts.no_indent,
        "ansi_lines": opts.ansi_lines,
        "cp437": opts.cp437,
        "show_permissions": config.show_permissions,
        "show_user": config.show_user,
        "show_group": config.show_group,
        "show_inodes": config.show_inodes,
        "show_device": config.show_device,
        "show_size": config.show_size,
        "human_readable": config.human_readable,
        "show_si": config.show_si,
        "accumulate_size": config.accumulate_size,
        "show_mtime": config.show_mtime,
        "show_ctime": config.show_ctime,
        "time_format": config.time_format,
        "classify": config.classify,
        "hide_control_chars": effective_hide_control_chars,
        "literal": effective_literal,
        "quote_name": config.quote_name,
        "hyperlink": config.hyperlink,
        "hyperlink_schema": config.hyperlink_schema,
        "hyperlink_authority": config.hyperlink_authority,
        "csv_safe": config.csv_safe,
    }
    if effective_format == OutputFormat.HTML:
        _append_html_kwargs(kwargs, config, opts)

    if opts.table_style is not None:
        kwargs["table_style"] = opts.table_style

    color_on = is_color_enabled(target_stream, force_color=opts.color)
    if effective_format in (OutputFormat.TABLE, OutputFormat.TREE, OutputFormat.CSV_TABLE):
        kwargs["force_color"] = color_on

    return kwargs


def prepare_output_sink(
    stdout_stream: TextIO,
    output: Path | None,
    stream: TextIO | None,
    *,
    cp437: bool,
    table_style: str | None,
) -> OutputSink:
    """Configure stdout encoding, open the output sink, and apply CP437 when requested."""
    reconfigure_surrogateescape(stdout_stream)
    sink = open_output_sink(output, stream)
    if cp437 or table_style == "cp437":
        _reconfigure_cp437(sink.stream)

    return sink


def create_formatter(
    effective_format: OutputFormat,
    config: TraversalConfig,
    sink: OutputSink,
    formatter_kwargs: dict[str, object],
    *,
    formatter_factory: Callable[..., Formatter],
) -> Formatter:
    """Instantiate output formatter, exiting with code 2 on domain errors."""
    try:
        return formatter_factory(
            effective_format,
            absolute=not config.relative_paths,
            show_tags=config.show_tags,
            delimiter="\0" if config.null_delimited else "\n",
            **formatter_kwargs,
        )
    except FindFmtError as err:
        sink.close()
        emit_cli_error(err)
        raise typer.Exit(code=2) from err
