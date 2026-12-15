"""Tests for streaming I/O, fast-path sanitizers, locale caches, and --from-file batching (#912)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, TextIO, cast
from unittest.mock import MagicMock

import pytest

from findfmt import core
from findfmt._i18n_numbers import get_numeric_conventions
from findfmt.formatters.delimited import CsvFormatter, TsvFormatter, escape_tsv_cell
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.markup import (
    MarkdownFormatter,
    RstFormatter,
    escape_markdown_cell,
    escape_rst_cell,
)
from findfmt.formatters.structured import (
    JsonFormatter,
    JsonlFormatter,
    YamlFormatter,
    escape_surrogates,
)
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.i18n import format_number, override_locale
from findfmt.models import FileInfo, SortKey, TraversalConfig
from findfmt.parsers.engine import ingest_from_file
from findfmt.sizes import format_size_binary, format_size_bytes, format_size_si
from findfmt.utils.strings import (
    cell_width,
    mask_control_characters,
    resolve_time_format,
)


class _CountingStream(io.StringIO):
    """StringIO wrapper counting reconfigure() invocations."""

    def __init__(self) -> None:
        super().__init__()
        self.reconfigure_calls = 0

    def reconfigure(self, **_kwargs: Any) -> None:
        """Record a stream.reconfigure() call."""
        self.reconfigure_calls += 1


def _sample_files(count: int = 5) -> list[FileInfo]:
    """Build deterministic FileInfo records spanning directories, symlinks, and metadata."""
    items: list[FileInfo] = []
    for idx in range(count):
        rel = Path("dir") / f"file_{idx}.py"
        items.append(
            FileInfo(
                path=Path("/root") / rel,
                relative_path=rel,
                tags=frozenset({"file", "python", "text"}),
                shebang="#!/usr/bin/env python3" if idx == 0 else None,
                mime_type="text/x-python",
                is_executable=(idx == 0),
                is_symlink=False,
                size_bytes=1024 * (idx + 1),
                mtime=1700000000.0 + idx,
                ctime=1700000100.0 + idx,
            ),
        )

    return items


def test_streaming_formatters_reconfigure_once_and_match_format() -> None:
    """Every streaming formatter calls reconfigure() at most once and matches format() byte-for-byte."""
    files = _sample_files(6)
    formatters = [
        TextFormatter(),
        TextFormatter(show_tags=True),
        CsvFormatter(lineterminator="\n"),
        CsvFormatter(lineterminator="\r\n"),
        TsvFormatter(),
        JsonlFormatter(),
        JsonFormatter(indent=2),
        JsonFormatter(indent=0),
        JsonFormatter(no_indent=True),
        YamlFormatter(indent=2),
        YamlFormatter(no_indent=True),
        MarkdownFormatter(no_indent=True),
        MarkdownFormatter(no_indent=False),
        RstFormatter(table_style="grid"),
        RstFormatter(table_style="simple"),
        HtmlFormatter(),
        HtmlFormatter(accumulate_size=True),
        XmlFormatter(),
    ]
    for fmt in formatters:
        expected = fmt.format(files)
        buf = _CountingStream()
        fmt.stream(iter(files), cast("TextIO", buf))
        assert buf.getvalue() == expected, f"Mismatch for {type(fmt).__name__}"
        assert buf.reconfigure_calls == 1, f"{type(fmt).__name__} reconfigured {buf.reconfigure_calls} times"


def test_streaming_formatters_empty_input_match_format() -> None:
    """Streaming formatters emit byte-identical output for empty iterables."""
    for fmt in (
        JsonFormatter(indent=2),
        JsonFormatter(no_indent=True),
        YamlFormatter(indent=2),
        MarkdownFormatter(no_indent=True),
        HtmlFormatter(),
        XmlFormatter(),
        RichTreeFormatter(accumulate_size=False),
        RichTreeFormatter(accumulate_size=True),
    ):
        expected = fmt.format([])
        buf = _CountingStream()
        fmt.stream(iter(()), cast("TextIO", buf))
        assert buf.getvalue() == expected, f"Empty mismatch for {type(fmt).__name__}"


def test_sanitizer_fast_paths_and_crlf_escaping() -> None:
    """Fast-path sanitizers handle ASCII, non-ASCII, surrogates, and CRLF cells identically."""
    assert escape_surrogates("plain/ascii.py") == "plain/ascii.py"
    assert escape_surrogates("café/日本語.py") == "café/日本語.py"
    assert escape_surrogates("bad\udcffname") == "bad\\udcffname"
    assert mask_control_characters("clean_path.py") == "clean_path.py"
    assert mask_control_characters("a\x00b\x7fc") == "a?b?c"
    assert mask_control_characters("café\u202e\x85end") == "café??end"
    assert escape_tsv_cell("a\\b\tc\r\nd") == "a\\\\b\\tc\\r\\nd"
    assert escape_markdown_cell("a\r\nb|c`d<e>&f") == "a b\\|c\\`d&lt;e&gt;&amp;f"
    assert escape_rst_cell("a\r\nb|c`d") == "a b\\|c\\`d"
    assert cell_width("plain_ascii") == len("plain_ascii")
    assert cell_width("日本語") == 6


def test_locale_caches_handle_direct_calls_and_invalidation() -> None:
    """Numeric conventions, unit suffixes, and time formats cache cleanly and invalidate on locale change."""
    direct = get_numeric_conventions("C")
    assert isinstance(direct[2], list)
    with override_locale("C"):
        assert format_number(-0.0, decimals=1, grouping=False) == "-0.0"
        assert format_number(12.5, decimals=1, grouping=True) == "12.5"
        assert format_number(1234.0, decimals=0, grouping=True) in ("1,234", "1234")
        assert format_size_bytes(512) == "512 B"
        assert format_size_binary(2048) == "2.0 KiB"
        assert format_size_si(2000) == "2.0 kB"
        fmt_c_1 = resolve_time_format()
        fmt_c_2 = resolve_time_format()
        assert fmt_c_1 == fmt_c_2

    with override_locale("de"):
        assert format_number(1234.0, decimals=0, grouping=True) == "1.234"
        assert format_number(12.5, decimals=1, grouping=False) == "12,5"
        assert format_size_binary(2048) == "2,0 KiB"


def test_from_file_large_chunk_batching_and_streaming_order(tmp_path: Path) -> None:
    """--from-file batches >256 entries, streams under SortKey.NONE, and partitions O(N) when sorted."""
    total = 270
    sub = tmp_path / "subdir"
    sub.mkdir()
    listing_lines = ["subdir/"]
    for idx in range(total):
        fname = f"item_{idx:03d}.txt"
        (tmp_path / fname).write_text(f"payload {idx}\n", encoding="utf-8")
        listing_lines.append(fname)

    listing = tmp_path / "list.txt"
    listing.write_text("\n".join(listing_lines) + "\n", encoding="utf-8")
    unsorted_cfg = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(listing),
        sort_by=SortKey.NONE,
    )
    unsorted_items = list(ingest_from_file(unsorted_cfg))
    assert len(unsorted_items) == total
    assert unsorted_items[0].relative_path == Path("item_000.txt")
    assert unsorted_items[-1].relative_path == Path(f"item_{total - 1:03d}.txt")
    sorted_cfg = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(listing),
        sort_by=SortKey.MTIME,
        dirs_first=True,
    )
    sorted_items = list(ingest_from_file(sorted_cfg))
    assert len(sorted_items) == total


def test_classify_paths_batch_fallback_and_panic_handling(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """classify_paths_batch returns None on missing extension or Rust panic and re-raises normal errors."""
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n", encoding="utf-8")
    # Disabled extension returns None
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    assert (
        core.classify_paths_batch(
            [target],
            root_path=tmp_path,
            classifiers=("identify",),
        )
        is None
    )
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS")

    # Synthetic Rust panic returns None cleanly

    class _FakePanic(BaseException):
        pass

    _FakePanic.__module__ = "pyo3_runtime"
    _FakePanic.__name__ = "PanicException"
    fake_ext_panic = MagicMock()
    fake_ext_panic.classify_batch_rs.side_effect = _FakePanic("boom")
    monkeypatch.setattr(
        core,
        "_get_rust_ext_for_chain",
        lambda *_a, **_kw: fake_ext_panic,
    )
    assert (
        core.classify_paths_batch(
            [target],
            root_path=tmp_path,
            classifiers=("identify",),
        )
        is None
    )
    # Non-panic exception propagates unchanged
    fake_ext_err = MagicMock()
    fake_ext_err.classify_batch_rs.side_effect = RuntimeError("unexpected")
    monkeypatch.setattr(
        core,
        "_get_rust_ext_for_chain",
        lambda *_a, **_kw: fake_ext_err,
    )
    with pytest.raises(RuntimeError, match="unexpected"):
        core.classify_paths_batch(
            [target],
            root_path=tmp_path,
            classifiers=("identify",),
        )
    # Exercise batched-hit path in ingest_from_file even when findfmt._rust_ext is absent
    listing = tmp_path / "batch_hit.txt"
    listing.write_text("sample.py\n", encoding="utf-8")
    synthetic_info = FileInfo(
        path=target.resolve(),
        relative_path=Path("sample.py"),
        tags=frozenset({"file", "python", "text"}),
    )
    monkeypatch.setattr(
        core,
        "classify_paths_batch",
        lambda *_a, **_kw: [synthetic_info],
    )
    batched_items = list(
        ingest_from_file(
            TraversalConfig(root_paths=(tmp_path,), from_file=str(listing)),
        ),
    )
    assert batched_items == [synthetic_info]
