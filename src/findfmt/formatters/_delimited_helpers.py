"""Internal streaming helpers for delimited CSV output."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, TextIO, cast

from findfmt.formatters.base import (
    TABLE_FIELD_NAMES,
    _configure_stream_surrogateescape,
    _write_text_safe,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from findfmt.models import FileInfo

_QuotingType = Literal[0, 1, 2, 3]
__all__: list[str] = []


@dataclass(frozen=True, slots=True)
class CsvStreamDialect:
    """Dialect parameters controlling CSV streaming output."""

    delimiter: str
    quoting: int
    lineterminator: str


def stream_csv_records(
    files: Iterable[FileInfo],
    stream: TextIO,
    *,
    dialect: CsvStreamDialect,
    record_builder: Callable[[FileInfo], tuple[str, ...]],
) -> None:
    """Stream RFC 4180 CSV header and records directly to ``stream``."""
    _configure_stream_surrogateescape(stream, skip_cp437=False)
    if dialect.lineterminator == "\r\n":
        writer = csv.writer(
            stream,
            delimiter=dialect.delimiter,
            quoting=cast("_QuotingType", dialect.quoting),
            lineterminator=dialect.lineterminator,
        )
        writer.writerow(TABLE_FIELD_NAMES)
        for file_info in files:
            writer.writerow(record_builder(file_info))
    else:
        row_buf = io.StringIO()
        writer = csv.writer(
            row_buf,
            delimiter=dialect.delimiter,
            quoting=cast("_QuotingType", dialect.quoting),
            lineterminator="\r\n",
        )
        writer.writerow(TABLE_FIELD_NAMES)
        _write_text_safe(stream, row_buf.getvalue()[:-2] + dialect.lineterminator)
        for file_info in files:
            row_buf.seek(0)
            row_buf.truncate(0)
            writer.writerow(record_builder(file_info))
            _write_text_safe(stream, row_buf.getvalue()[:-2] + dialect.lineterminator)

    stream.flush()
