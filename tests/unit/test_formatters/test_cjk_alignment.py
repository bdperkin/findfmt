"""Unit and regression tests for CJK double-width character cell alignment across formatters."""

from __future__ import annotations

import pathlib

import pytest
from rich.cells import cell_len

from findfmt.formatters.markup import MarkdownFormatter, RstFormatter
from findfmt.models import FileInfo
from findfmt.utils.strings import cell_width, pad_to_cell_width


def _make_cjk_file_sample() -> list[FileInfo]:
    """Build a diverse sample of FileInfo records containing CJK and full-width text."""
    return [
        FileInfo(
            path=pathlib.Path("日本語/テスト.py"),
            relative_path=pathlib.Path("日本語/テスト.py"),
            tags=frozenset(["パイソン", "スクリプト"]),
            mime_type="text/x-python",
            size_bytes=1024,
            is_executable=True,
            shebang="#!/usr/bin/env python3",
        ),
        FileInfo(
            path=pathlib.Path("中文目录/数据_报告.json"),
            relative_path=pathlib.Path("中文目录/数据_报告.json"),
            tags=frozenset(["配置", "数据"]),
            mime_type="application/json",
            size_bytes=2048,
            is_executable=False,
        ),
        FileInfo(
            path=pathlib.Path("繁體目錄/檔案_備份.txt"),
            relative_path=pathlib.Path("繁體目錄/檔案_備份.txt"),
            tags=frozenset(["文件"]),
            mime_type="text/plain",
            size_bytes=4096,
            is_executable=False,
            is_symlink=True,
        ),
        FileInfo(
            path=pathlib.Path("한국어/문서_프로젝트.md"),
            relative_path=pathlib.Path("한국어/문서_프로젝트.md"),
            tags=frozenset(["마크다운"]),
            mime_type="text/markdown",
            size_bytes=8192,
            is_executable=False,
        ),
        FileInfo(
            path=pathlib.Path("mixed_混合/ascii_and_全角.txt"),
            relative_path=pathlib.Path("mixed_混合/ascii_and_全角.txt"),
            tags=frozenset(["text"]),
            mime_type="text/plain",
            size_bytes=512,
            is_executable=False,
        ),
    ]


@pytest.fixture
def cjk_file_sample() -> list[FileInfo]:
    """Provide a diverse sample of FileInfo records containing CJK and full-width text."""
    return _make_cjk_file_sample()


# ---------------------------------------------------------------------------
# Utility function tests: cell_width & pad_to_cell_width
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("input_text", "expected_width"),
    [
        ("", 0),
        ("hello", 5),
        ("日本語", 6),
        ("中文", 4),
        ("한국어", 6),
        ("全角：１２３", 12),  # noqa: RUF001 - intentional fullwidth CJK test
        ("\x1b[31mhello\x1b[0m", 5),
        ("\x1b[1;34m日本語\x1b[0m", 6),
        ("abc 日本語 def", 14),
    ],
)
def test_cell_width_measurement(input_text: str, expected_width: int) -> None:
    """Verify that cell_width accurately measures monospace cells across character sets."""
    assert cell_width(input_text) == expected_width


@pytest.mark.parametrize(
    ("text", "width", "align", "expected"),
    [
        ("hello", 10, "left", "hello     "),
        ("hello", 10, "right", "     hello"),
        ("hello", 10, "center", "  hello   "),
        ("hello", 11, "center", "   hello   "),
        ("日本語", 10, "left", "日本語    "),
        ("日本語", 10, "right", "    日本語"),
        ("日本語", 10, "center", "  日本語  "),
        ("日本語", 11, "center", "  日本語   "),
        ("toolongstring", 5, "left", "toolongstring"),
        ("toolongstring", 5, "right", "toolongstring"),
        ("toolongstring", 5, "center", "toolongstring"),
    ],
)
def test_pad_to_cell_width_alignments(
    text: str,
    width: int,
    align: str,
    expected: str,
) -> None:
    """Verify padding respects display width and alignment options."""
    result = pad_to_cell_width(text, width, align=align)
    assert result == expected
    if cell_width(text) < width:
        assert cell_width(result) == width


def test_pad_to_cell_width_custom_fillchar() -> None:
    """Verify pad_to_cell_width supports custom single-width fill characters."""
    assert pad_to_cell_width("CJK", 7, align="center", fillchar="-") == "--CJK--"
    assert pad_to_cell_width("日本語", 8, align="left", fillchar="-") == "日本語--"
    assert pad_to_cell_width("日本語", 8, align="right", fillchar="-") == "--日本語"


# ---------------------------------------------------------------------------
# MarkdownFormatter alignment tests
# ---------------------------------------------------------------------------


def test_markdown_formatter_cjk_line_widths(cjk_file_sample: list[FileInfo]) -> None:
    """Verify that all lines in Markdown table output maintain identical cell display width."""
    formatter = MarkdownFormatter(absolute=False)
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]
    assert len(lines) >= len(cjk_file_sample) + 2  # header, separator, rows
    expected_width = cell_width(lines[0])
    for idx, line in enumerate(lines):
        actual_width = cell_width(line)
        assert actual_width == expected_width, (
            f"Line {idx} width mismatch: expected {expected_width}, got {actual_width}.\nContent: {line!r}"
        )


def test_markdown_formatter_cjk_pipe_alignment(cjk_file_sample: list[FileInfo]) -> None:
    """Verify that vertical column separator pipes '|' align at the same cell positions."""
    formatter = MarkdownFormatter(absolute=False)
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]

    def get_pipe_cell_positions(line_str: str) -> list[int]:
        positions: list[int] = []
        current_w = 0
        for char in line_str:
            if char == "|":
                positions.append(current_w)

            current_w += cell_len(char)

        return positions

    reference_positions = get_pipe_cell_positions(lines[0])
    for idx, line in enumerate(lines[1:], start=1):
        actual_positions = get_pipe_cell_positions(line)
        assert actual_positions == reference_positions, (
            f"Line {idx} pipe positions mismatch:\n"
            f"Expected: {reference_positions}\n"
            f"Actual:   {actual_positions}\n"
            f"Line: {line!r}"
        )


def test_markdown_formatter_cjk_no_indent(cjk_file_sample: list[FileInfo]) -> None:
    """Verify MarkdownFormatter correctly renders compact unpadded table in no-indent mode."""
    formatter = MarkdownFormatter(no_indent=True)
    output = formatter.format(cjk_file_sample)
    lines = output.splitlines()
    assert lines[0].startswith("|path|relative_path|")
    assert any("日本語" in line and "テスト.py" in line for line in lines)


# ---------------------------------------------------------------------------
# RstFormatter grid and simple table alignment tests
# ---------------------------------------------------------------------------


def test_rst_grid_formatter_cjk_line_widths(cjk_file_sample: list[FileInfo]) -> None:
    """Verify that all lines in reStructuredText grid table output have identical cell width."""
    formatter = RstFormatter(table_style="grid")
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]
    expected_width = cell_width(lines[0])
    for idx, line in enumerate(lines):
        actual_width = cell_width(line)
        assert actual_width == expected_width, (
            f"RST Grid line {idx} width mismatch: expected {expected_width}, got {actual_width}.\n"
            f"Content: {line!r}"
        )


def test_rst_grid_formatter_cjk_border_intersection_alignment(
    cjk_file_sample: list[FileInfo],
) -> None:
    """Verify that RST grid borders '+' and column separators '|' align at identical cells."""
    formatter = RstFormatter(table_style="grid")
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]

    def get_junction_cell_positions(line_str: str) -> list[int]:
        positions: list[int] = []
        current_w = 0
        for char in line_str:
            if char in ("+", "|"):
                positions.append(current_w)

            current_w += cell_len(char)

        return positions

    reference_positions = get_junction_cell_positions(lines[0])
    for idx, line in enumerate(lines[1:], start=1):
        actual_positions = get_junction_cell_positions(line)
        assert actual_positions == reference_positions, (
            f"RST Grid line {idx} boundary mismatch:\n"
            f"Expected: {reference_positions}\n"
            f"Actual:   {actual_positions}\n"
            f"Line: {line!r}"
        )


def test_rst_simple_formatter_cjk_line_widths(cjk_file_sample: list[FileInfo]) -> None:
    """Verify that all lines in reStructuredText simple table output have identical cell width."""
    formatter = RstFormatter(table_style="simple")
    output = formatter.format(cjk_file_sample)
    lines = [line for line in output.splitlines() if line.strip()]
    expected_width = cell_width(lines[0])
    for idx, line in enumerate(lines):
        actual_width = cell_width(line)
        assert actual_width == expected_width, (
            f"RST Simple line {idx} width mismatch: "
            f"expected {expected_width}, got {actual_width}.\n"
            f"Content: {line!r}"
        )
