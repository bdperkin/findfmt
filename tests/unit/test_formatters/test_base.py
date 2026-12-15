"""Unit tests for base formatter and TextFormatter."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest

from findfmt.formatters import (
    CsvFormatter,
    CsvTableFormatter,
    Formatter,
    HtmlFormatter,
    IpynbFormatter,
    JsonFormatter,
    JsonlFormatter,
    MarkdownFormatter,
    OutputFormat,
    RichTableFormatter,
    RichTreeFormatter,
    RstFormatter,
    TextFormatter,
    TsvFormatter,
    UnsupportedFormatError,
    XmlFormatter,
    YamlFormatter,
    get_formatter,
)
from findfmt.models import FileInfo

if TYPE_CHECKING:
    from collections.abc import Iterable


@pytest.fixture
def sample_files() -> list[FileInfo]:
    """Provide sample FileInfo objects for testing."""
    return [
        FileInfo(
            path=Path("/workspace/project/main.py"),
            relative_path=Path("main.py"),
            tags=frozenset({"python", "text"}),
            shebang="#!/usr/bin/env python3",
            mime_type="text/x-python",
            is_executable=True,
            is_symlink=False,
            size_bytes=1024,
        ),
        FileInfo(
            path=Path("/workspace/project/data.json"),
            relative_path=Path("data.json"),
            tags=frozenset({"json", "text"}),
            shebang=None,
            mime_type="application/json",
            is_executable=False,
            is_symlink=True,
            size_bytes=256,
        ),
    ]


def test_get_formatter_supported_types() -> None:
    """Verify get_formatter resolves all supported format types."""
    assert isinstance(get_formatter(OutputFormat.TEXT), TextFormatter)
    assert isinstance(get_formatter(OutputFormat.JSON), JsonFormatter)
    assert isinstance(get_formatter(OutputFormat.JSONL), JsonlFormatter)
    assert isinstance(get_formatter(OutputFormat.YAML), YamlFormatter)
    assert isinstance(get_formatter(OutputFormat.IPYNB), IpynbFormatter)
    assert isinstance(get_formatter(OutputFormat.CSV), CsvFormatter)
    assert isinstance(get_formatter(OutputFormat.TSV), TsvFormatter)
    assert isinstance(get_formatter(OutputFormat.MARKDOWN), MarkdownFormatter)
    assert isinstance(get_formatter(OutputFormat.MD), MarkdownFormatter)
    assert isinstance(get_formatter(OutputFormat.RST), RstFormatter)
    assert isinstance(get_formatter(OutputFormat.CSV_TABLE), CsvTableFormatter)
    assert isinstance(get_formatter(OutputFormat.NDJSON), JsonlFormatter)
    assert isinstance(get_formatter(OutputFormat.XML), XmlFormatter)
    assert isinstance(get_formatter(OutputFormat.HTML), HtmlFormatter)
    assert isinstance(get_formatter("text"), TextFormatter)
    assert isinstance(get_formatter("JSON"), JsonFormatter)
    assert isinstance(get_formatter("jsonl"), JsonlFormatter)
    assert isinstance(get_formatter("YAML"), YamlFormatter)
    assert isinstance(get_formatter("ipynb"), IpynbFormatter)
    assert isinstance(get_formatter("csv"), CsvFormatter)
    assert isinstance(get_formatter("TSV"), TsvFormatter)
    assert isinstance(get_formatter("markdown"), MarkdownFormatter)
    assert isinstance(get_formatter("md"), MarkdownFormatter)
    assert isinstance(get_formatter("rst"), RstFormatter)
    assert isinstance(get_formatter("table"), RichTableFormatter)
    assert isinstance(get_formatter("TABLE"), RichTableFormatter)
    assert isinstance(get_formatter("tree"), RichTreeFormatter)
    assert isinstance(get_formatter("TREE"), RichTreeFormatter)
    assert isinstance(get_formatter("csv-table"), CsvTableFormatter)
    assert isinstance(get_formatter("CSV-TABLE"), CsvTableFormatter)
    assert isinstance(get_formatter("ndjson"), JsonlFormatter)
    assert isinstance(get_formatter("NDJSON"), JsonlFormatter)
    assert isinstance(get_formatter("xml"), XmlFormatter)
    assert isinstance(get_formatter("XML"), XmlFormatter)
    assert isinstance(get_formatter("html"), HtmlFormatter)
    assert isinstance(get_formatter("HTML"), HtmlFormatter)


def test_get_formatter_with_options() -> None:
    """Verify get_formatter passes custom configuration parameters."""
    table_fmt = get_formatter("table", table_style="minimal", absolute=True)
    assert isinstance(table_fmt, RichTableFormatter)
    assert table_fmt.absolute is True
    assert table_fmt.table_style == "minimal"
    fmt = get_formatter("json", absolute=True, indent=4)
    assert isinstance(fmt, JsonFormatter)
    assert fmt.absolute is True
    assert fmt.indent == 4
    yaml_fmt = get_formatter("yaml", absolute=True, indent=4)
    assert isinstance(yaml_fmt, YamlFormatter)
    assert yaml_fmt.absolute is True
    assert yaml_fmt.indent == 4
    text_fmt = get_formatter("text", absolute=True, show_tags=True, delimiter="\0")
    assert isinstance(text_fmt, TextFormatter)
    assert text_fmt.absolute is True
    assert text_fmt.show_tags is True
    assert text_fmt.delimiter == "\0"
    csv_fmt = get_formatter("csv", csv_safe=True)
    assert isinstance(csv_fmt, CsvFormatter)
    assert csv_fmt.csv_safe is True
    tsv_fmt = get_formatter("tsv", csv_safe=True)
    assert isinstance(tsv_fmt, TsvFormatter)
    assert tsv_fmt.csv_safe is True


def test_get_formatter_invalid() -> None:
    """Verify get_formatter raises UnsupportedFormatError on unsupported format."""
    with pytest.raises(
        UnsupportedFormatError,
        match="Unsupported output format: 'unknown'",
    ):
        get_formatter("unknown")


def test_base_formatter_default_stream(sample_files: list[FileInfo]) -> None:
    """Verify default stream implementation on Formatter base class."""

    class SimpleFormatter(Formatter):
        @override
        def format(self, files: Iterable[FileInfo]) -> str:
            return f"count={len(list(files))}\n"

    fmt = SimpleFormatter(absolute=False)
    buf = io.StringIO()
    fmt.stream(sample_files, buf)
    assert buf.getvalue() == "count=2\n"


def test_text_formatter_empty() -> None:
    """Verify TextFormatter behavior on empty file sequence."""
    fmt = TextFormatter()
    assert fmt.format([]) == ""
    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == ""


def test_text_formatter_with_tags_and_absolute(sample_files: list[FileInfo]) -> None:
    """Verify TextFormatter with absolute paths, tag listing, and NUL delimiter."""
    fmt = TextFormatter(absolute=True, show_tags=True, delimiter="\n")
    output = fmt.format(sample_files)
    lines = output.strip().split("\n")
    assert len(lines) == 2
    main_p = str(sample_files[0].path)
    data_p = str(sample_files[1].path)
    assert lines[0] == f"{main_p} [python, text]"
    assert lines[1] == f"{data_p} [json, text]"
    stream_buf = io.StringIO()
    fmt.stream(sample_files, stream_buf)
    assert stream_buf.getvalue() == output


def test_text_formatter_relative_no_tags(sample_files: list[FileInfo]) -> None:
    """Verify TextFormatter with relative paths and no tags."""
    fmt = TextFormatter(absolute=False, show_tags=False)
    output = fmt.format(sample_files)
    assert output == "main.py\ndata.json\n"


def test_text_formatter_with_metadata() -> None:
    """Verify TextFormatter formats metadata prefixes and handles None values."""
    files_with_meta = [
        FileInfo(
            path=Path("/workspace/project/main.py"),
            relative_path=Path("main.py"),
            tags=frozenset({"python"}),
            permissions_str="-rwxr-xr-x",
            owner_user="alice",
            owner_group="developers",
            inode=12345,
            device=42,
        ),
        FileInfo(
            path=Path("/workspace/project/data.json"),
            relative_path=Path("data.json"),
            tags=frozenset({"json"}),
            permissions_str=None,
            owner_user=None,
            owner_group=None,
            inode=None,
            device=None,
        ),
    ]
    fmt = TextFormatter(
        show_inodes=True,
        show_device=True,
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_tags=True,
    )
    output = fmt.format(files_with_meta)
    lines = output.strip().split("\n")
    assert lines[0] == "[12345 42 -rwxr-xr-x alice developers] main.py [python]"
    assert lines[1] == "[- - - - -] data.json [json]"
    fmt_no_tags = TextFormatter(
        show_permissions=True,
        show_user=True,
    )
    output_no_tags = fmt_no_tags.format(files_with_meta)
    lines_no_tags = output_no_tags.strip().split("\n")
    assert lines_no_tags[0] == "[-rwxr-xr-x alice] main.py"
    assert lines_no_tags[1] == "[- -] data.json"


def test_stat_parts_excludes_all_size_formats_when_include_size_false(
    sample_files: list[FileInfo],
) -> None:
    """Verify RichTableFormatter and HtmlFormatter exclude binary/SI size from stat prefixes."""
    file_with_perms = FileInfo(
        path=sample_files[0].path,
        relative_path=sample_files[0].relative_path,
        tags=sample_files[0].tags,
        size_bytes=2048,
        permissions_str="-rw-r--r--",
    )
    html_out = HtmlFormatter(
        show_permissions=True,
        human_readable=True,
        show_si=True,
    ).format([file_with_perms])
    assert '<span class="meta">[-rw-r--r--]</span>' in html_out
    assert '<span class="size">2.0 kB</span>' in html_out
    table_fmt = RichTableFormatter(
        show_permissions=True,
        human_readable=True,
        show_si=True,
    )
    row = table_fmt._format_row(  # noqa: SLF001 - white-box row column alignment check
        file_with_perms,
    )
    assert len(row) == 8
    assert row[0] == "-rw-r--r--"
    assert row[1] == "main.py"
    assert row[4] == "2.0 kB"
    text_out = TextFormatter(show_permissions=True, human_readable=True).format(
        [file_with_perms],
    )
    assert text_out == "[-rw-r--r-- 2.0 KiB] main.py\n"
