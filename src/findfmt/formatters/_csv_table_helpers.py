"""Internal Rich table presentation helpers for CsvTableFormatter."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING, TextIO

from rich.table import Table

from findfmt.cli.terminal import get_console
from findfmt.exceptions import UnsupportedBoxStyleError
from findfmt.formatters.base import TABLE_FIELD_NAMES
from findfmt.formatters.visual import RICH_BOX_STYLES
from findfmt.i18n import _
from findfmt.utils._bidi import isolate_bidi_text
from findfmt.utils.strings import _sanitize_rich_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from rich.box import Box

    from findfmt.models import FileInfo

__all__: list[str] = []


def resolve_csv_table_box_style(table_style: str) -> tuple[str, Box]:
    """Validate and resolve a named ``rich.box`` style for CSV tables."""
    normalized = table_style.lower().strip()
    if normalized not in RICH_BOX_STYLES:
        valid_styles = ", ".join(sorted(RICH_BOX_STYLES.keys()))
        raise UnsupportedBoxStyleError(table_style, valid_styles)

    return normalized, RICH_BOX_STYLES[normalized]


def build_csv_rich_table(
    files: Iterable[FileInfo],
    *,
    box_style: Box,
    record_builder: Callable[[FileInfo], tuple[str, ...]],
) -> Table:
    """Construct a sanitized Rich Table populated with CSV record rows."""
    table = Table(
        box=box_style,
        show_header=True,
        header_style="bold cyan",
        title=isolate_bidi_text(_("findfmt CSV Table")),
    )
    for field_name in TABLE_FIELD_NAMES:
        table.add_column(
            field_name,
            no_wrap=field_name in {"path", "relative_path"},
        )

    for file_info in files:
        rec = record_builder(file_info)
        table.add_row(*(isolate_bidi_text(_sanitize_rich_text(c)) for c in rec))

    return table


def render_csv_table_str(
    table: Table,
    *,
    console_width: int | None,
    force_color: bool | None,
) -> str:
    """Render a Rich CSV Table into an aligned string."""
    buf = io.StringIO()
    width = console_width if console_width is not None else 120
    get_console(buf, width=width, force_color=force_color).print(table)
    return buf.getvalue()


def stream_csv_table(
    table: Table,
    stream: TextIO,
    *,
    console_width: int | None,
    force_color: bool | None,
) -> None:
    """Stream a Rich CSV Table directly to ``stream`` with surrogateescape enabled."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(errors="surrogateescape")

    get_console(
        stream,
        width=console_width,
        force_color=force_color,
    ).print(table)
