"""Tests for tab-outline lookahead, surrogate fallback proxies, and --from-file edges (#912)."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any, TextIO, cast

import pytest

from findfmt import core
from findfmt.formatters.delimited import CsvFormatter
from findfmt.formatters.markup import MarkdownFormatter
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers.engine import ingest_from_file
from findfmt.parsers.tab_parser import parse_tab_outline
from findfmt.traversal._dockerignore import load_dockerignore_file
from findfmt.traversal._ignore_loader import load_spec_file


def test_parse_tab_outline_streams_with_one_item_lookahead() -> None:
    """parse_tab_outline yields earlier entries before consuming the entire input generator."""
    yielded_lines = 0

    def _line_gen() -> Any:
        nonlocal yielded_lines
        for line in ("dir_a/", "  a.py", "  b.py", "dir_b/", "  c.py"):
            yielded_lines += 1
            yield line

    it = parse_tab_outline(_line_gen())
    first = next(it)
    assert first.path_str == "dir_a"
    assert first.is_dir is True
    assert yielded_lines == 2
    rest = [entry.path_str for entry in it]
    assert rest == ["dir_a/a.py", "dir_a/b.py", "dir_b", "dir_b/c.py"]


def test_buffered_proxy_flushes_before_surrogate_fallback_and_csv_cp437() -> None:
    """Streaming flushes buffered text before raw-buffer fallback and configures cp437 for CSV."""
    raw_buf = io.BytesIO()
    strict_wrapper = io.TextIOWrapper(
        raw_buf,
        encoding="utf-8",
        errors="strict",
        newline="\n",
    )

    class _NoReconfigureProxy:
        """Buffered stream proxy lacking reconfigure()."""

        def __init__(self, inner: io.TextIOWrapper) -> None:
            self._inner = inner
            self.buffer = inner.buffer
            self.encoding = inner.encoding

        def write(self, text: str) -> int:
            """Forward write to underlying buffered wrapper."""
            return self._inner.write(text)

        def flush(self) -> None:
            """Flush underlying buffered wrapper."""
            self._inner.flush()

    bad_file = FileInfo(
        path=Path("/root/bad\udcff.py"),
        relative_path=Path("bad\udcff.py"),
        tags=frozenset({"file"}),
    )
    proxy = _NoReconfigureProxy(strict_wrapper)
    MarkdownFormatter(no_indent=True).stream([bad_file], cast("TextIO", proxy))
    raw_bytes = raw_buf.getvalue()
    assert raw_bytes.startswith(b"|path|relative_path|")
    assert b"bad\xff.py" in raw_bytes
    cp437_buf = io.BytesIO()
    cp437_stream = io.TextIOWrapper(
        cp437_buf,
        encoding="cp437",
        errors="strict",
        newline="\n",
    )
    CsvFormatter(lineterminator="\r\n").stream([bad_file], cast("TextIO", cp437_stream))
    assert b"bad\xff.py" in cp437_buf.getvalue()


def test_ignore_loaders_reject_fifo_and_directories_without_blocking(
    tmp_path: Path,
) -> None:
    """Ignore file loaders reject directories and FIFOs via single is_file() guard without blocking."""
    subdir = tmp_path / ".gitignore"
    subdir.mkdir()
    assert load_spec_file(subdir) is None
    assert load_dockerignore_file(subdir) is None
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / ".dockerignore"
        os.mkfifo(fifo)
        assert load_spec_file(fifo) is None
        assert load_dockerignore_file(fifo) is None


def test_from_file_symlink_dotdot_and_short_batch_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--from-file resolves symlink/.. before normalizing and falls back if batch length mismatches."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_c = dir_b / "c"
    dir_a.mkdir()
    dir_c.mkdir(parents=True)
    (dir_a / "file.txt").write_text("from a\n", encoding="utf-8")
    (dir_b / "file.txt").write_text("from b\n", encoding="utf-8")
    try:
        (dir_a / "link").symlink_to(dir_c, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")

    expected_path = (tmp_path / "a/link/../file.txt").resolve()
    if os.name == "posix":
        assert expected_path == (dir_b / "file.txt").resolve()

    listing = tmp_path / "paths.txt"
    listing.write_text("a/link/../file.txt\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,), from_file=str(listing))
    items = list(ingest_from_file(cfg))
    assert len(items) == 1
    assert items[0].path == expected_path
    monkeypatch.setattr(core, "classify_paths_batch", lambda *_a, **_kw: [])
    items_fallback = list(ingest_from_file(cfg))
    assert len(items_fallback) == 1
    assert items_fallback[0].path == expected_path
