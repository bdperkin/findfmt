"""Deterministic adversarial fuzz and sanitization tests for markup, XML, HTML, and text formatters (#791)."""

from __future__ import annotations

import io
import random
import xml.etree.ElementTree as ET
from pathlib import Path

import docutils.core
import docutils.writers.html5_polyglot
import pytest

from findfmt.formatters.base import Formatter
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.markup import MarkdownFormatter, RstFormatter
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.models import FileInfo

_HOSTILE_MARKUP_NAMES: tuple[str, ...] = (
    "\x1b[31mred\x1b[0m.py",
    "\x1b]8;;https://evil.example\x07click\x1b]8;;\x07.txt",
    "safe\u202egnp.exe",
    "bidi\u2066override\u2069.md",
    "bad\udc80\udcffbytes.bin",
    "ctrl\x00\x01\x07\x0b\x0c\x1f\x7f\x9b.dat",
    "<script>alert(1)</script>.html",
    "cdata]]>end&xxe;&#x00;.xml",
    ".. include:: secret.txt",
    "=====",
    "-----",
    "|pipe|cell|break|",
    "`role`:`payload` trailing_",
    "__dunder__ *star* [link](https://evil.example) ![img](x)",
    "[bold red]markup[/] [/",
    "[link=https://evil.example]trap[/link]",
    "quote\"single'tab\tcr\rlf\n.txt",
)
_FUZZ_TOKENS: tuple[str, ...] = (
    "a",
    "doc",
    ".rst",
    " ",
    "\t",
    "\r",
    "\n",
    "<",
    ">",
    "&",
    '"',
    "'",
    "`",
    "|",
    "\\",
    ":",
    "*",
    "_",
    "=",
    "-",
    ".",
    "!",
    "[",
    "]",
    "(",
    ")",
    "]]>",
    "..",
    "\x00",
    "\x0b",
    "\x0c",
    "\x1b[31m",
    "\x1b]0;title\x07",
    "\u202e",
    "\u2066",
    "\udc80",
    "\udcff",
)


def _build_markup_corpus(seed: int, random_count: int = 24) -> list[FileInfo]:
    """Generate deterministic curated + randomized hostile FileInfo records with full metadata."""
    rng = random.Random(seed)
    infos: list[FileInfo] = []
    for idx, name in enumerate(_HOSTILE_MARKUP_NAMES):
        rel = Path(name) if name and name != "." else Path("fallback.txt")
        infos.append(
            FileInfo(
                path=Path("root") / rel,
                relative_path=rel,
                tags=frozenset({f"\x1b[32m\u202e<script>t{idx}</script>", "text"}),
                mime_type=f"text/html; \x1b[31m\u202e<script>{idx}</script>",
                shebang=(f"#!/usr/bin/env \x1b[33m\u202e<script>{idx}</script>" if idx % 2 == 0 else None),
                is_executable=(idx % 2 == 0),
                is_symlink=(idx % 4 == 0),
                size_bytes=idx * 31,
                permissions_str="-rwxr-xr-x\x1b[31m",
                owner_user=f"alice\x1b[31m\u202e<script>{idx}</script>",
                owner_group=f"staff\x1b[32m\u202e{idx}",
                mtime=1_700_000_000.0 + idx,
            ),
        )

    for idx in range(random_count):
        raw_name = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 14)))
        clean_name = raw_name.replace("/", "_").replace("\\", "_").strip(".") or f"item_{idx}"
        rel = Path(clean_name)
        tag_val = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 8))) or "tag"
        mime_val = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 10)))
        infos.append(
            FileInfo(
                path=Path("root") / rel,
                relative_path=rel,
                tags=frozenset({tag_val, "fuzz"}),
                mime_type=mime_val,
                shebang=f"#!{tag_val}" if rng.random() < 0.5 else None,
                is_executable=rng.random() < 0.5,
                is_symlink=rng.random() < 0.25,
                size_bytes=rng.randint(0, 10**8),
                permissions_str="-rw-r--r--",
                owner_user=f"u{idx}\u202e",
                owner_group=f"g{idx}\x1b[31m",
                mtime=1_700_000_000.0 + idx,
            ),
        )

    return infos


def _stream_raw_bytes(formatter: Formatter, infos: list[FileInfo]) -> bytes:
    """Stream formatted output into an initially strict UTF-8 TextIOWrapper and return raw bytes."""
    raw = io.BytesIO()
    wrapper = io.TextIOWrapper(raw, encoding="utf-8", errors="strict", newline="")
    formatter.stream(infos, wrapper)
    wrapper.flush()
    return raw.getvalue()


@pytest.mark.parametrize("literal", [False, True])
def test_fuzz_xml_well_formed_and_stream_parity(*, literal: bool) -> None:
    """XmlFormatter always emits well-formed XML 1.0 even with illegal controls, CDATA, and surrogates."""
    infos = _build_markup_corpus(seed=791_101)
    fmt = XmlFormatter(
        literal=literal,
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_size=True,
        show_mtime=True,
    )
    rendered = fmt.format(infos)
    assert rendered.encode("utf-8")
    root = ET.fromstring(rendered)
    assert root.tag == "tree"
    buf = io.StringIO()
    fmt.stream(infos, buf)
    assert buf.getvalue() == rendered
    streamed = _stream_raw_bytes(fmt, infos).decode("utf-8", errors="strict")
    assert ET.fromstring(streamed).tag == "tree"
    assert streamed == rendered


@pytest.mark.parametrize("no_links", [False, True])
def test_fuzz_html_escapes_xss_ansi_and_bidi_in_paths_and_metadata(
    *,
    no_links: bool,
) -> None:
    """HtmlFormatter neutralizes XSS, ANSI, and BiDi across filenames, titles, badges, and metadata."""
    infos = _build_markup_corpus(seed=791_102)
    fmt = HtmlFormatter(
        title="<script>alert(1)</script>\x1b[31m\u202eTitle",
        no_links=no_links,
        hide_control_chars=True,
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_size=True,
        show_mtime=True,
    )
    rendered = fmt.format(infos)
    assert "Content-Security-Policy" in rendered
    assert "<script>" not in rendered
    assert "\x1b" not in rendered
    assert "\u202e" not in rendered
    assert "\u2066" not in rendered
    buf = io.StringIO()
    fmt.stream(infos, buf)
    assert buf.getvalue() == rendered
    html_bytes = _stream_raw_bytes(fmt, infos)
    assert html_bytes.decode("utf-8", errors="surrogateescape") == rendered


@pytest.mark.parametrize("no_indent", [False, True])
def test_fuzz_markdown_escapes_html_ansi_and_streams_safely(*, no_indent: bool) -> None:
    """MarkdownFormatter neutralizes raw HTML tags, ANSI, and BiDi and matches stream()."""
    infos = _build_markup_corpus(seed=791_103)
    fmt = MarkdownFormatter(no_indent=no_indent)
    rendered = fmt.format(infos)
    assert len(rendered) > 0
    assert "<script>" not in rendered
    assert "\x1b" not in rendered
    assert "\u202e" not in rendered
    assert "\u2066" not in rendered
    buf = io.StringIO()
    fmt.stream(infos, buf)
    assert buf.getvalue() == rendered
    md_bytes = _stream_raw_bytes(fmt, infos)
    assert b"\x80\xff" in md_bytes
    assert md_bytes.decode("utf-8", errors="surrogateescape") == rendered


@pytest.mark.parametrize("table_style", ["grid", "simple"])
def test_fuzz_rst_neutralizes_directives_and_parses_cleanly_in_docutils(
    *,
    table_style: str,
) -> None:
    """RstFormatter escapes directives/markup and parses cleanly with docutils halt_level=2."""
    infos = _build_markup_corpus(seed=791_104)
    fmt = RstFormatter(table_style=table_style)
    rendered = fmt.format(infos)
    assert "\x1b" not in rendered
    assert "\u202e" not in rendered
    assert "\u2066" not in rendered
    assert r"\.. include\:\: secret.txt" in rendered
    parts = docutils.core.publish_parts(
        source=rendered,
        writer=docutils.writers.html5_polyglot.Writer(),
        settings_overrides={
            "halt_level": 2,
            "report_level": 5,
            "file_insertion_enabled": False,
            "raw_enabled": False,
        },
    )
    assert "<table" in parts["html_body"]
    rst_bytes = _stream_raw_bytes(fmt, infos)
    assert b"\x80\xff" in rst_bytes
    assert rst_bytes.decode("utf-8", errors="surrogateescape") == rendered


def test_fuzz_text_table_and_tree_sanitization_and_stream_roundtrip() -> None:
    """Text, Table, and Tree formatters avoid MarkupError, strip ANSI/BiDi, and round-trip stream bytes."""
    infos = _build_markup_corpus(seed=791_105)
    text_safe = TextFormatter(
        hide_control_chars=True,
        quote_name=True,
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_size=True,
        show_mtime=True,
    )
    text_out = text_safe.format(infos)
    assert "\x1b" not in text_out
    assert "\u202e" not in text_out
    assert "\u2066" not in text_out
    assert _stream_raw_bytes(text_safe, infos).decode("utf-8", errors="surrogateescape") == text_out
    text_print0 = TextFormatter(delimiter="\x00")
    print0_out = text_print0.format(infos)
    assert print0_out.endswith("\x00")
    print0_bytes = _stream_raw_bytes(text_print0, infos)
    assert b"\x80\xff" in print0_bytes
    assert print0_bytes.decode("utf-8", errors="surrogateescape") == print0_out
    text_links = TextFormatter(hyperlink=True, hide_control_chars=True)
    links_out = text_links.format(infos)
    assert "\x1b]8;;" in links_out
    assert "\x1b[31m" not in links_out
    assert "\u202e" not in links_out
    assert "\u2066" not in links_out
    assert _stream_raw_bytes(text_links, infos).decode("utf-8", errors="surrogateescape") == links_out
    table_fmt = RichTableFormatter(force_color=False, console_width=120)
    table_out = table_fmt.format(infos)
    assert len(table_out) > 0
    assert "\x1b" not in table_out
    assert "\u202e" not in table_out
    assert "\u2066" not in table_out
    table_bytes = _stream_raw_bytes(table_fmt, infos)
    assert b"\x80\xff" in table_bytes
    assert table_bytes.decode("utf-8", errors="surrogateescape") == table_out
    tree_fmt = RichTreeFormatter(
        force_color=False,
        console_width=120,
        hide_control_chars=True,
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_size=True,
        show_mtime=True,
        time_format="[%Y-%m-%d]",
    )
    tree_out = tree_fmt.format(infos)
    assert len(tree_out) > 0
    assert "\x1b" not in tree_out
    assert "\u202e" not in tree_out
    assert "\u2066" not in tree_out
    assert _stream_raw_bytes(tree_fmt, infos).decode("utf-8", errors="surrogateescape") == tree_out
