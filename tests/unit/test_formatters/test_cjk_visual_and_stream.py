"""Unit tests for CJK visual tables, trees, delimited, and streaming formatters."""

from __future__ import annotations

import io
import pathlib
from typing import TYPE_CHECKING

import pytest

from findfmt.formatters.delimited import (
    CsvFormatter,
    CsvTableFormatter,
    TsvFormatter,
    escape_tsv_cell,
)
from findfmt.formatters.markup import MarkdownFormatter, RstFormatter
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter
from findfmt.utils.strings import cell_width
from tests.unit.test_formatters.test_cjk_alignment import _make_cjk_file_sample

if TYPE_CHECKING:
    from findfmt.models import FileInfo


@pytest.fixture
def cjk_file_sample() -> list[FileInfo]:
    """Provide a diverse sample of FileInfo records containing CJK and full-width text."""
    return _make_cjk_file_sample()


@pytest.mark.parametrize("style", ["rounded", "ascii", "double", "grid"])
def test_rich_table_formatter_cjk_border_alignment(
    cjk_file_sample: list[FileInfo],
    style: str,
) -> None:
    """Verify RichTableFormatter box borders maintain vertical alignment with CJK records."""
    formatter = RichTableFormatter(table_style=style)
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]
    # Skip header title line (e.g. 'findfmt Files') and inspect box lines
    box_lines = [line for line in lines if any(c in line for c in "─-═━╭┌┏╔╰└┗╚")]
    assert box_lines, "Expected box border lines"
    expected_width = cell_width(box_lines[0])
    for idx, line in enumerate(box_lines):
        actual_width = cell_width(line)
        assert actual_width == expected_width, (
            f"Rich table ({style}) border {idx} width mismatch: expected {expected_width}, got {actual_width}"
        )


def test_csv_table_formatter_cjk_border_alignment(
    cjk_file_sample: list[FileInfo],
) -> None:
    """Verify CsvTableFormatter maintains strict cell alignment with CJK records."""
    formatter = CsvTableFormatter(table_style="grid")
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]
    box_lines = [line for line in lines if any(c in line for c in "─-═━┌┏╔└┗╚")]
    assert box_lines
    expected_width = cell_width(box_lines[0])
    for line in box_lines:
        assert cell_width(line) == expected_width


def test_rich_tree_formatter_cjk_rendering(cjk_file_sample: list[FileInfo]) -> None:
    """Verify RichTreeFormatter renders hierarchical tree nodes for CJK directory paths."""
    formatter = RichTreeFormatter()
    output = formatter.format(cjk_file_sample)
    lines = output.splitlines()
    # Check that directory nodes and files render cleanly
    assert any("📁 日本語" in line for line in lines)
    assert any("📁 中文目录" in line for line in lines)
    assert any("📁 繁體目錄" in line for line in lines)
    assert any("📁 한국어" in line for line in lines)
    assert any("📄 テスト.py" in line for line in lines)
    assert any("📄 数据_报告.json" in line for line in lines)
    # Check tree guide connectors exist
    assert any(line.startswith(("├──", "└──", "│")) for line in lines[1:])


def test_text_formatter_cjk_paths(cjk_file_sample: list[FileInfo]) -> None:
    """Verify TextFormatter outputs CJK paths and tags without corruption."""
    formatter = TextFormatter(show_tags=True)
    output = formatter.format(cjk_file_sample)
    ja_path = str(pathlib.Path("日本語/テスト.py"))
    zh_path = str(pathlib.Path("中文目录/数据_报告.json"))
    ko_path = str(pathlib.Path("한국어/문서_프로젝트.md"))
    assert f"{ja_path} [スクリプト, パイソン]" in output
    assert f"{zh_path} [数据, 配置]" in output
    assert f"{ko_path} [마크다운]" in output


def test_delimited_formatters_cjk(cjk_file_sample: list[FileInfo]) -> None:
    """Verify CSV and TSV formatters handle CJK text without encoding or escaping issues."""
    ja_path = str(pathlib.Path("日本語/テスト.py"))
    csv_fmt = CsvFormatter()
    csv_out = csv_fmt.format(cjk_file_sample)
    assert ja_path in csv_out
    assert "パイソン, スクリプト" in csv_out or "パイソン" in csv_out
    tsv_fmt = TsvFormatter()
    tsv_out = tsv_fmt.format(cjk_file_sample)
    assert escape_tsv_cell(ja_path) in tsv_out


def test_formatters_stream_cjk(cjk_file_sample: list[FileInfo]) -> None:
    """Verify streaming formatters output identical content with CJK entries."""
    buf_md = io.StringIO()
    md_formatter = MarkdownFormatter()
    md_formatter.stream(cjk_file_sample, buf_md)
    assert buf_md.getvalue() == md_formatter.format(cjk_file_sample)
    buf_rst = io.StringIO()
    rst_formatter = RstFormatter(table_style="grid")
    rst_formatter.stream(cjk_file_sample, buf_rst)
    assert buf_rst.getvalue() == rst_formatter.format(cjk_file_sample)
