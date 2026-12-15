"""CLI execution and orchestration engine for findfmt."""

from __future__ import annotations

import sys
from pathlib import Path  # noqa: TC003 - runtime signature introspection
from typing import TYPE_CHECKING, TextIO

import typer

from findfmt.cli._runner_formatting import (
    FormatterRenderOptions,
    get_cli_format_flags,
    prepare_formatter,
    prepare_output_sink,
    resolve_effective_format,
    run_delivery_stage,
)
from findfmt.cli._tree_magic_diagnostics import emit_optional_backend_warnings
from findfmt.cli._validation import _validate_format_conflicts
from findfmt.cli.config import build_traversal_config
from findfmt.cli.diagnostics import _extract_os_error_reason, emit_cli_error
from findfmt.cli.signals import handle_broken_pipe, install_signal_handlers
from findfmt.cli.summary import write_summary
from findfmt.cli.terminal import PagerController, _StreamingPagerStream
from findfmt.core import find_files
from findfmt.exceptions import FindFmtError
from findfmt.formatters import get_formatter
from findfmt.i18n import set_locale

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from findfmt.formatters.base import Formatter, OutputFormat
    from findfmt.models import FileInfo, TraversalConfig

__all__ = ["execute_findfmt"]
_SIGINT_EXIT_CODE = 130


def _is_stream_tty(stream: TextIO) -> bool:
    """Determine whether stream behaves as an interactive terminal."""
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def _format_output_os_error(err: OSError) -> str:
    """Format a localized reason string for a stream-delivery OSError."""
    reason = _extract_os_error_reason(err)
    filename = err.filename
    if filename is not None and str(filename) != "":
        return f"{filename}: {reason}"

    return reason


def _stream_via_pager(
    formatter: Formatter,
    files: Iterable[FileInfo],
    pager_ctrl: PagerController,
    *,
    preserve_raw: bool,
) -> None:
    """Stream formatted output through ``_StreamingPagerStream`` with SIGINT flush support."""
    buf = _StreamingPagerStream(pager_ctrl, preserve_raw=preserve_raw)
    try:
        formatter.stream(files, buf)
        buf.finish()
    except KeyboardInterrupt:
        buf.close(flush_unpaged=True)
        raise
    except SystemExit as exc:
        buf.close(flush_unpaged=(exc.code == _SIGINT_EXIT_CODE))
        raise
    except BaseException:
        buf.close()
        raise


def _deliver_output(  # noqa: PLR0913 - wide CLI/config signature
    formatter: Formatter,
    files: Iterable[FileInfo],
    pager_ctrl: PagerController,
    target_stream: TextIO,
    *,
    pager: bool | None,
    custom_controller: bool,
    null_delimited: bool = False,
    preserve_raw: bool = False,
) -> None:
    """Deliver formatted output directly or via interactive pager controller.

    Args:
        formatter: Configured output formatter.
        files: Iterable of matched file objects.
        pager_ctrl: Active PagerController instance.
        target_stream: Destination text stream.
        pager: Explicit pager override flag.
        custom_controller: Whether a custom controller was injected.
        null_delimited: Whether output is NUL-delimited (--print0).
        preserve_raw: Whether raw literal/NUL bytes must not be ANSI-stripped.
    """
    try:
        is_tty = _is_stream_tty(target_stream)
        allow_auto_page = not null_delimited or pager is True
        if (custom_controller or (is_tty and pager is not False)) and allow_auto_page:
            _stream_via_pager(formatter, files, pager_ctrl, preserve_raw=preserve_raw)
        else:
            formatter.stream(files, target_stream)
    except BrokenPipeError:
        handle_broken_pipe(target_stream)
    except OSError as err:
        emit_cli_error(_format_output_os_error(err))
        raise typer.Exit(code=1) from err
    except (FindFmtError, OverflowError) as err:
        emit_cli_error(err)
        raise typer.Exit(code=2) from err


def execute_findfmt(  # noqa: PLR0913 - wide CLI/config signature
    *,
    paths: list[Path] | None,
    tags: list[str] | None,
    exclude_tags: list[str] | None,
    all_tags: bool,
    classifier: list[str] | None = None,
    shebang: str | None,
    no_ignore: bool,
    gitignore_file: Path | None = None,
    ignore_types: list[str] | None = None,
    ignore_files: list[Path] | None = None,
    hidden: bool,
    follow_symlinks: bool,
    dirs_only: bool = False,
    one_file_system: bool = False,
    max_depth: int | None = None,
    file_limit: int | None = None,
    prune: bool = False,
    pattern: list[str] | None = None,
    exclude_pattern: list[str] | None = None,
    ignore_case: bool = False,
    match_dirs: bool = False,
    output_format: OutputFormat,
    output: Path | None = None,
    tree: bool = False,
    xml: bool = False,
    html: str | None = None,
    json: bool = False,
    intro: Path | None = None,
    outro: Path | None = None,
    title: str | None = None,
    no_links: bool = False,
    hyperlink: bool = False,
    hyperlink_schema: str = "file://",
    hyperlink_authority: str | None = None,
    table_style: str | None = None,
    csv_safe: bool = False,
    absolute: bool = False,
    relative: bool = False,
    print0: bool,
    list_tags: bool,
    summary: bool,
    exit_status: bool = False,
    sort: str | None = None,
    reverse: bool = False,
    unsorted: bool = False,
    dirs_first: bool = False,
    files_first: bool = False,
    from_file: str | None = None,
    offline: bool = False,
    allow_outside_root: bool = False,
    permissions: bool = False,
    user: bool = False,
    group: bool = False,
    size: bool = False,
    human_readable: bool = False,
    si: bool = False,
    du: bool = False,
    inodes: bool = False,
    device: bool = False,
    mtime: bool = False,
    ctime: bool = False,
    time_format: str | None = None,
    classify: bool = False,
    hide_control_chars: bool = False,
    literal: bool = False,
    quote_name: bool = False,
    find_files_func: Callable[[TraversalConfig], Iterable[FileInfo]] | None = None,
    pager: bool | None = None,
    stream: TextIO | None = None,
    pager_controller: PagerController | None = None,
    no_indent: bool = False,
    ansi_lines: bool = False,
    cp437: bool = False,
    color: bool | None = None,
    locale: str | None = None,
) -> None:
    """Execute file discovery, classification, formatting, and summary reporting."""
    install_signal_handlers()
    if locale is not None:
        set_locale(locale)

    cli_format_flags = get_cli_format_flags()
    _validate_format_conflicts(
        tree=tree,
        xml=xml,
        html=html,
        json=json,
        output_format=output_format,
        cli_format_flags=cli_format_flags,
    )
    effective_format = resolve_effective_format(
        output_format,
        xml=xml,
        html=html,
        tree=tree,
        json=json,
    )
    try:
        config = build_traversal_config(
            paths,
            tags,
            exclude_tags,
            all_tags=all_tags,
            shebang=shebang,
            no_ignore=no_ignore,
            gitignore_file=gitignore_file,
            ignore_types=ignore_types,
            ignore_files=ignore_files,
            hidden=hidden,
            follow_symlinks=follow_symlinks,
            dirs_only=dirs_only,
            one_file_system=one_file_system,
            max_depth=max_depth,
            file_limit=file_limit,
            prune=prune,
            pattern=pattern,
            exclude_pattern=exclude_pattern,
            ignore_case=ignore_case,
            match_dirs=match_dirs,
            absolute=absolute,
            relative=relative,
            print0=print0,
            list_tags=list_tags,
            summary=summary,
            output_format=effective_format,
            sort=sort,
            reverse=reverse,
            unsorted=unsorted,
            dirs_first=dirs_first,
            files_first=files_first,
            from_file=from_file,
            offline=offline,
            allow_outside_root=allow_outside_root,
            permissions=permissions,
            user=user,
            group=group,
            inodes=inodes,
            device=device,
            size=size,
            human_readable=human_readable,
            si=si,
            du=du,
            mtime=mtime,
            ctime=ctime,
            time_format=time_format,
            classify=classify,
            hide_control_chars=hide_control_chars,
            literal=literal,
            quote_name=quote_name,
            tree=tree,
            xml=xml,
            html=html,
            json=json,
            intro=intro,
            outro=outro,
            title=title,
            no_links=no_links,
            hyperlink=hyperlink,
            hyperlink_schema=hyperlink_schema,
            hyperlink_authority=hyperlink_authority,
            csv_safe=csv_safe,
            locale=locale,
            classifier=classifier,
        )
    except (FindFmtError, OverflowError) as err:
        emit_cli_error(err)
        raise typer.Exit(code=2) from err

    if not offline:
        emit_optional_backend_warnings(config.classifiers)

    render_opts = FormatterRenderOptions(
        effective_format=effective_format,
        no_indent=no_indent,
        ansi_lines=ansi_lines,
        cp437=cp437,
        table_style=table_style,
        color=color,
        html=html,
        title=title,
        intro=intro,
        outro=outro,
        no_links=no_links,
    )
    sink = prepare_output_sink(
        sys.stdout,
        output,
        stream,
        opts=render_opts,
    )
    target_stream = sink.stream
    pager_ctrl = pager_controller or PagerController(
        pager=pager,
        stream=target_stream,
        force_color=color,
    )
    formatter = prepare_formatter(
        config,
        render_opts,
        sink,
        is_tty=_is_stream_tty(target_stream),
        formatter_factory=get_formatter,
    )
    run_delivery_stage(
        config,
        formatter,
        sink,
        pager_ctrl,
        find_files_func=find_files_func,
        default_find_files=find_files,
        deliver_fn=_deliver_output,
        write_summary_fn=write_summary,
        pager=pager,
        custom_controller=pager_controller is not None,
        color=color,
        exit_status=exit_status,
    )
