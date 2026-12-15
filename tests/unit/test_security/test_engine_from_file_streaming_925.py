"""Security regression tests for bounded non-blocking --from-file and streaming stdin reads (#925)."""

from __future__ import annotations

import io
import os
import stat
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt.exceptions import ParserError
from findfmt.parsers._input_reader import (
    _is_outline_line,
    _iter_delimited_records,
    _stream_binary_entries,
    open_regular_input_file,
    read_bounded_bytes,
    read_bounded_source_text,
    read_bounded_text,
    stream_parsed_entries,
)


def test_from_file_fifo_nonregular_bounded_reads_and_streaming_edges(
    tmp_path: Path,
) -> None:
    """Verify --from-file rejects FIFOs/non-regular files, caps buffered/record sizes, and streams."""
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "list.fifo"
        os.mkfifo(fifo)
        with pytest.raises(ParserError, match="not a regular file"):
            open_regular_input_file(str(fifo))

    sample = tmp_path / "list.txt"
    sample.write_text("a.py\nb.py\n", encoding="utf-8")
    fifo_stat = os.stat_result((stat.S_IFIFO | 0o600, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    with (
        patch("os.fstat", return_value=fifo_stat),
        pytest.raises(ParserError, match="not a regular file"),
    ):
        open_regular_input_file(str(sample))

    with (
        patch("os.fstat", side_effect=OSError("fstat fail")),
        pytest.raises(ParserError, match="fstat fail"),
    ):
        open_regular_input_file(str(sample))

    with (
        patch("os.fdopen", side_effect=OSError("fdopen fail")),
        pytest.raises(ParserError, match="fdopen fail"),
    ):
        open_regular_input_file(str(sample))

    with pytest.raises(ParserError, match="exceeds maximum size"):
        read_bounded_bytes(io.BytesIO(b"12345"), max_bytes=4, source_desc="test")

    with pytest.raises(ParserError, match="exceeds maximum size"):
        read_bounded_text(io.StringIO("12345"), max_chars=4, source_desc="test")

    bad_fh = MagicMock()
    bad_fh.__enter__.return_value = bad_fh
    bad_fh.__exit__.return_value = None
    bad_fh.read.side_effect = OSError("disk fail")
    with (
        patch(
            "findfmt.parsers._input_reader.open_regular_input_file",
            return_value=bad_fh,
        ),
        pytest.raises(ParserError, match="disk fail"),
    ):
        read_bounded_source_text(str(sample))

    with (
        patch(
            "findfmt.parsers._input_reader.open_regular_input_file",
            return_value=bad_fh,
        ),
        pytest.raises(ParserError, match="disk fail"),
    ):
        list(stream_parsed_entries(str(sample)))

    assert not _is_outline_line("   ")
    assert not _is_outline_line("# comment")
    assert _is_outline_line("  child.py")


def test_from_file_streaming_delimited_and_stdin_edges() -> None:
    """Verify streaming record caps, late >65 KiB outline transition, and text/binary stdin."""
    with pytest.raises(ParserError, match="exceeds maximum size"):
        list(
            _iter_delimited_records(
                b"123456\n",
                io.BytesIO(b""),
                delim=b"\n",
                max_record_bytes=4,
                source_desc="test",
            ),
        )

    with pytest.raises(ParserError, match="exceeds maximum size"):
        list(
            _iter_delimited_records(
                b"123456",
                io.BytesIO(b""),
                delim=b"\n",
                max_record_bytes=4,
                source_desc="test",
            ),
        )

    recs = list(
        _iter_delimited_records(
            b"\nfirst",
            io.BytesIO(b"_part\r\nlast_no_eol"),
            delim=b"\n",
            max_record_bytes=64,
            source_desc="test",
        ),
    )
    assert recs == ["first_part", "last_no_eol"]
    assert (
        list(
            _stream_binary_entries(
                io.BytesIO(b""),
                source_desc="test",
                max_record_bytes=64,
            ),
        )
        == []
    )
    late_outline = b"# " + (b"x" * 70_000) + b"\npkg/\n\tchild.py\n"
    outline_entries = list(
        _stream_binary_entries(
            io.BytesIO(late_outline),
            source_desc="test",
            max_record_bytes=80_000,
        ),
    )
    assert [e.path_str for e in outline_entries] == ["pkg", "pkg/child.py"]
    bad_stdin = MagicMock()
    bad_stdin.buffer.read.side_effect = OSError("stdin boom")
    with pytest.raises(ParserError, match="stdin boom"):
        list(stream_parsed_entries("-", stream=bad_stdin))

    assert list(stream_parsed_entries("-", stream=io.StringIO(""))) == []
    assert list(stream_parsed_entries("-", stream=io.StringIO("# only comments\n"))) == []
    assert [e.path_str for e in stream_parsed_entries("-", stream=io.StringIO("a.py\0b.py\0"))] == [
        "a.py",
        "b.py",
    ]
    assert [e.path_str for e in stream_parsed_entries("-", stream=io.StringIO("dir/\n\tinner.py\n"))] == [
        "dir",
        "dir/inner.py",
    ]
    assert [e.path_str for e in stream_parsed_entries("-", stream=io.StringIO("  orphan.py\n"))] == [
        "orphan.py",
    ]
    assert [e.path_str for e in stream_parsed_entries("-", stream=io.StringIO("# c\na.py\nb.py\n"))] == [
        "a.py",
        "b.py",
    ]
    with pytest.raises(ParserError, match="exceeds maximum size"):
        list(
            stream_parsed_entries(
                "-",
                stream=io.StringIO("abcdef\n"),
                max_record_bytes=4,
            ),
        )

    assert list(stream_parsed_entries(None)) == []
