"""Format precedence resolution and formatter option assembly for `findfmt.cli.runner`."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, TextIO

import typer

from findfmt.cli._format_provenance import get_cli_format_flags
from findfmt.cli.diagnostics import emit_cli_error, emit_traversal_error
from findfmt.cli.output_sink import (
    OutputSink,
    open_output_sink,
    reconfigure_surrogateescape,
)
from findfmt.cli.signals import trap_cli_signals
from findfmt.cli.terminal import PagerController, _reconfigure_cp437, is_color_enabled
from findfmt.exceptions import FindFmtError
from findfmt.formatters.base import OutputFormat

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from findfmt.formatters.base import Formatter
    from findfmt.models import FileInfo, TraversalConfig

__all__ = [
    "FormatterRenderOptions",
    "build_formatter_kwargs",
    "create_formatter",
    "get_cli_format_flags",
    "prepare_formatter",
    "prepare_output_sink",
    "resolve_effective_format",
    "run_delivery_stage",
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


def _first_active_shortcut(
    *,
    xml: bool,
    html: str | None,
    json: bool,
    tree: bool,
    allowed: frozenset[str] | None = None,
) -> OutputFormat | None:
    """Return the highest-precedence active format shortcut filtered by ``allowed``."""
    candidates: tuple[tuple[str, bool, OutputFormat], ...] = (
        ("xml", xml, OutputFormat.XML),
        ("html", html is not None, OutputFormat.HTML),
        ("json", json, OutputFormat.JSON),
        ("tree", tree, OutputFormat.TREE),
    )
    for key, active, fmt in candidates:
        if active and (allowed is None or key in allowed):
            return fmt

    return None


def resolve_effective_format(
    output_format: OutputFormat,
    *,
    xml: bool,
    html: str | None,
    tree: bool,
    json: bool = False,
) -> OutputFormat:
    """Resolve effective serialization format taking CLI provenance and precedence into account."""
    cli_format_flags = get_cli_format_flags()
    if cli_format_flags:
        cli_shortcut = _first_active_shortcut(
            xml=xml,
            html=html,
            json=json,
            tree=tree,
            allowed=cli_format_flags,
        )
        if cli_shortcut is not None:
            return cli_shortcut

        if "output_format" in cli_format_flags:
            return output_format

    fallback = _first_active_shortcut(xml=xml, html=html, json=json, tree=tree)
    return fallback if fallback is not None else output_format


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
        effective_literal, effective_hide_control_chars = (
            config.literal,
            config.hide_control_chars,
        )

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
    if effective_format in (
        OutputFormat.TABLE,
        OutputFormat.TREE,
        OutputFormat.CSV_TABLE,
    ):
        kwargs["force_color"] = color_on

    return kwargs


_CP437_TEXT_FORMATS: frozenset[OutputFormat] = frozenset(
    {
        OutputFormat.TEXT,
        OutputFormat.TABLE,
        OutputFormat.TREE,
        OutputFormat.CSV_TABLE,
    },
)
_MACHINE_READABLE_FORMATS: frozenset[OutputFormat] = frozenset(
    {
        OutputFormat.JSON,
        OutputFormat.JSONL,
        OutputFormat.NDJSON,
        OutputFormat.YAML,
        OutputFormat.CSV,
        OutputFormat.TSV,
        OutputFormat.XML,
        OutputFormat.IPYNB,
    },
)


def prepare_output_sink(
    stdout_stream: TextIO,
    output: Path | None,
    stream: TextIO | None,
    *,
    opts: FormatterRenderOptions,
) -> OutputSink:
    """Configure stdout encoding, open the output sink, and apply CP437 for text/visual formats."""
    reconfigure_surrogateescape(stdout_stream)
    sink = open_output_sink(output, stream)
    if (opts.cp437 or opts.table_style == "cp437") and opts.effective_format in _CP437_TEXT_FORMATS:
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


def prepare_formatter(
    config: TraversalConfig,
    opts: FormatterRenderOptions,
    sink: OutputSink,
    *,
    is_tty: bool,
    formatter_factory: Callable[..., Formatter],
) -> Formatter:
    """Build formatter kwargs and instantiate the active formatter for ``sink``."""
    formatter_kwargs = build_formatter_kwargs(config, opts, sink.stream, is_tty=is_tty)
    return create_formatter(
        opts.effective_format,
        config,
        sink,
        formatter_kwargs,
        formatter_factory=formatter_factory,
    )


def run_delivery_stage(  # noqa: PLR0913 - wide CLI/config signature
    config: TraversalConfig,
    formatter: Formatter,
    sink: OutputSink,
    pager_ctrl: PagerController,
    *,
    find_files_func: Callable[[TraversalConfig], Iterable[FileInfo]] | None,
    default_find_files: Callable[..., Iterable[FileInfo]],
    deliver_fn: Callable[..., None],
    write_summary_fn: Callable[..., None],
    pager: bool | None,
    custom_controller: bool,
    color: bool | None,
    exit_status: bool,
) -> None:
    """Stream matched files through formatter/sink, emit summary, and enforce exit status."""
    tag_counter: Counter[str] = Counter()
    match_count = total_bytes = 0
    had_traversal_error = False

    def _on_traversal_error(err: OSError) -> None:
        """Report missing or unreadable path to stderr and mark traversal failure."""
        nonlocal had_traversal_error
        had_traversal_error = True
        emit_traversal_error(err)

    def _matched_files() -> Iterable[FileInfo]:
        """Yield matched files while accumulating frequency statistics."""
        nonlocal match_count, total_bytes
        file_iter = (
            find_files_func(config)
            if find_files_func is not None
            else default_find_files(config, on_error=_on_traversal_error)
        )
        for file_info in file_iter:
            match_count += 1
            if config.show_summary:
                tag_counter.update(file_info.tags)
                total_bytes += file_info.size_bytes

            yield file_info

    with trap_cli_signals(sink.stream):
        try:
            deliver_fn(
                formatter,
                _matched_files(),
                pager_ctrl,
                sink.stream,
                pager=pager,
                custom_controller=custom_controller,
                null_delimited=config.null_delimited,
                preserve_raw=(
                    config.literal
                    or config.null_delimited
                    or config.output_format in _MACHINE_READABLE_FORMATS
                ),
            )
            sink.commit()
        finally:
            sink.close()

        if config.show_summary:
            write_summary_fn(
                match_count,
                tag_counter,
                total_bytes=total_bytes,
                force_color=color,
            )

        if had_traversal_error or (exit_status and match_count == 0):
            raise typer.Exit(code=1)
