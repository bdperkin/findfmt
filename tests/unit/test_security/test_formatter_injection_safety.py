"""Security tests for formatter markup injection, delimiter escaping, XML, and XSS prevention."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import docutils.core
import docutils.writers

from findfmt.formatters import (
    CsvTableFormatter,
    HtmlFormatter,
    MarkdownFormatter,
    RstFormatter,
    TextFormatter,
    XmlFormatter,
)
from findfmt.formatters.badges import format_tag_badge
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter
from findfmt.models import FileInfo


def test_text_formatter_terminal_safety() -> None:
    """Verify TextFormatter sanitizes paths, tags, and metadata unless literal=True."""
    hostile_file = FileInfo(
        path=Path("/tmp/\x1b[31mhostile\x1b[0m.sh"),
        relative_path=Path("\x1b[31mhostile\x1b[0m.sh"),
        tags=frozenset({"\x1b[32mtag\x1b[0m", "shell"}),
        shebang="#!/bin/sh \x1b]0;Evil\x07",
    )

    fmt_default = TextFormatter(show_tags=True)
    out_default = fmt_default.format([hostile_file])
    assert "\x1b" not in out_default
    assert "\x07" not in out_default
    assert "hostile.sh" in out_default
    assert "tag" in out_default

    fmt_literal = TextFormatter(show_tags=True, literal=True)
    out_literal = fmt_literal.format([hostile_file])
    assert "\x1b[31m" in out_literal
    assert "\x1b[32m" in out_literal


def test_rich_table_formatter_markup_injection() -> None:
    """Verify RichTableFormatter escapes filenames and metadata, preventing markup execution."""
    file_markup = FileInfo(
        path=Path("/tmp/[bold red]malicious[/bold red].py"),
        relative_path=Path("[bold red]malicious[/bold red].py"),
        tags=frozenset({"[yellow]custom_tag[/yellow]"}),
        mime_type="text/[malicious]",
        shebang="#!/bin/sh [danger]",
    )

    formatter = RichTableFormatter(absolute=False, console_width=200)
    output = formatter.format([file_markup])
    # The literal tag string must appear in the rendered table without being stripped
    assert str(file_markup.relative_path) in output
    assert "text/[malicious]" in output
    assert "#!/bin/sh [danger]" in output


def test_rich_tree_formatter_markup_injection() -> None:
    """Verify RichTreeFormatter escapes directory branch and leaf node labels."""
    file_markup = FileInfo(
        path=Path("[blue_dir]/[green_leaf].txt"),
        relative_path=Path("[blue_dir]/[green_leaf].txt"),
        tags=frozenset({"tag"}),
        mime_type="text/[mime]",
    )

    formatter = RichTreeFormatter(absolute=False, console_width=200)
    output = formatter.format([file_markup])
    # Both branch directory and leaf file must preserve their brackets literally
    assert "[blue_dir]" in output
    assert "[green_leaf].txt" in output
    assert "text/[mime]" in output


def test_csv_table_formatter_markup_injection() -> None:
    """Verify CsvTableFormatter escapes CSV record cells before adding to Rich table."""
    file_markup = FileInfo(
        path=Path("/tmp/[red]test[/red].txt"),
        relative_path=Path("[red]test[/red].txt"),
        tags=frozenset({"[cyan]tag[/cyan]"}),
        mime_type="text/[custom]",
        shebang="#!/bin/bash [opt]",
    )

    formatter = CsvTableFormatter(absolute=False, console_width=200)
    output = formatter.format([file_markup])
    assert str(file_markup.relative_path) in output
    assert "[cyan]tag[/cyan]" in output


def test_markdown_formatter_special_delimiters() -> None:
    """Verify MarkdownFormatter escapes pipes and backticks in filenames."""
    file_delims = FileInfo(
        path=Path("table|delimited`code`name.md"),
        relative_path=Path("table|delimited`code`name.md"),
        tags=frozenset({"tag"}),
    )

    formatter = MarkdownFormatter(absolute=False)
    output = formatter.format([file_delims])
    # Pipes and backticks must be backslash-escaped
    assert r"table\|delimited\`code\`name.md" in output


def test_rst_formatter_special_delimiters() -> None:
    """Verify RstFormatter escapes pipes and backticks and produces valid docutils output."""
    file_delims = FileInfo(
        path=Path("rst|pipe`tick`file.txt"),
        relative_path=Path("rst|pipe`tick`file.txt"),
        tags=frozenset({"rst"}),
    )

    formatter = RstFormatter(absolute=False)
    output = formatter.format([file_delims])
    assert r"rst\|pipe\`tick\`file.txt" in output

    # Docutils parser should parse the generated RST table without warnings or syntax errors
    writer = docutils.writers.get_writer_class("html")()
    parsed_html = docutils.core.publish_string(
        output,
        writer=writer,
        settings_overrides={"halt_level": 2, "report_level": 2},
    )
    assert parsed_html is not None


def test_xml_formatter_injection_and_control_chars() -> None:
    """Verify XmlFormatter masks invalid control characters and produces well-formed XML 1.0."""
    hostile_file = FileInfo(
        path=Path("dir\x01\x07sub/file\x00\x08<script>alert(1)</script>.xml"),
        relative_path=Path("dir\x01\x07sub/file\x00\x08<script>alert(1)</script>.xml"),
        tags=frozenset({"xml", "tag\x02"}),
        symlink_target="target\x03link",
        shebang="#!/bin/sh \x1b[31mred\x1b[0m",
        mime_type="text/xml\x1b[0m",
    )

    formatter = XmlFormatter(absolute=False)
    xml_output = formatter.format([hostile_file])

    # ElementTree must successfully parse the serialized document without ParseError
    parsed_tree = ET.fromstring(xml_output)
    assert parsed_tree.tag == "tree"
    # Verify XML entities were properly escaped (no unescaped <script>)
    assert "<script>" not in xml_output
    assert "&lt;script&gt;" in xml_output

    # Literal mode keeps XML 1.0 well-formed while retaining printable ANSI fragments (#899)
    fmt_literal = XmlFormatter(absolute=False, literal=True)
    xml_literal = fmt_literal.format([hostile_file])
    parsed_literal = ET.fromstring(xml_literal)
    assert parsed_literal.tag == "tree"
    assert "target?link" in xml_literal
    assert "[31mred" in xml_literal


def test_html_formatter_xss_prevention() -> None:
    """Verify HtmlFormatter strictly escapes HTML delimiters preventing XSS."""
    xss_file = FileInfo(
        path=Path("safe_dir/<script>alert(1).html"),
        relative_path=Path("safe_dir/<script>alert(1).html"),
        tags=frozenset({"html", '<b style="color:red">tag</b>'}),
        mime_type='text/html"><script>alert(2)</script>',
    )

    formatter = HtmlFormatter(absolute=False, title='<script>alert("title")</script>')
    html_output = formatter.format([xss_file])

    # Raw script or img injection tags must not be present
    assert '<script>alert("title")</script>' not in html_output
    assert "&lt;script&gt;alert(&quot;title&quot;)&lt;/script&gt;" in html_output
    assert "<script>alert(1).html" not in html_output
    assert "&lt;script&gt;alert(1).html" in html_output


def test_tag_badge_markup_safety() -> None:
    """Verify format_tag_badge escapes Rich markup characters in custom tags."""
    badge = format_tag_badge("[bold red]injected[/bold red]")
    assert r"\[bold red]injected\[/bold red]" in badge
