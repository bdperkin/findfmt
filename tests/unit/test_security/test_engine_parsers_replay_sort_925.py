"""Security regression tests for puremagic ZIP bounds, parsers, panic replay, and sort (#925)."""

from __future__ import annotations

import io
import os
import stat
import struct
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt._panic_replay import _SkipTracker, stream_rust_find
from findfmt.classifiers._puremagic_scan import (
    _MAX_SPOOL_BYTES,
    _MAX_ZIP_ENTRIES,
    _is_zip_eocd_bounded,
    _is_zip_safe_for_deep_scan,
    bound_deep_scan_path,
)
from findfmt.exceptions import ParserError
from findfmt.models import FileInfo, SortKey, TraversalConfig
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
from findfmt.parsers.engine import ingest_from_file
from findfmt.traversal.sorting import _SortChunk, natural_sort_key
from tests.test_parity_assertions import assert_traversal_parity


def _make_dummy_file_info(name: str) -> FileInfo:
    """Create a minimal FileInfo for skip-tracker and sorting unit tests."""
    p = Path(f"/virtual/{name}")
    return FileInfo(path=p, relative_path=Path(name))


def test_puremagic_unconditional_size_cap_and_zip_eocd_guards(tmp_path: Path) -> None:
    """Verify puremagic enforces _MAX_SPOOL_BYTES on Linux and pre-checks ZIP EOCD bounds."""
    sample = tmp_path / "huge.zip"
    sample.write_bytes(b"PK\x03\x04dummy")
    huge_stat = os.stat_result(
        (stat.S_IFREG | 0o644, 1, 1, 1, 0, 0, _MAX_SPOOL_BYTES + 1, 0, 0, 0),
    )
    with (
        sample.open("rb") as fh,
        patch(
            "findfmt.classifiers._puremagic_scan._resolve_proc_fd_path",
            return_value=sample,
        ),
        bound_deep_scan_path(fh.fileno(), huge_stat, sample, b"PK\x03\x04", fh) as scan_path,
    ):
        assert scan_path is None

    # EOCD pre-checks: too short, seek OSError, missing signature, oversized central directory
    assert not _is_zip_eocd_bounded(io.BytesIO(b"PK\x03\x04short"))
    bad_stream = MagicMock()
    bad_stream.seek.side_effect = OSError("seek failed")
    assert not _is_zip_eocd_bounded(bad_stream)
    assert not _is_zip_eocd_bounded(io.BytesIO(b"A" * 64))

    bad_eocd = bytearray(22)
    bad_eocd[0:4] = b"PK\x05\x06"
    struct.pack_into("<HI", bad_eocd, 10, 1, 10 * 1024 * 1024)
    assert not _is_zip_eocd_bounded(io.BytesIO(bad_eocd))
    assert not _is_zip_safe_for_deep_scan(io.BytesIO(bad_eocd))

    # Valid small ZIP whose infolist length exceeds _MAX_ZIP_ENTRIES is rejected
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.txt", b"ok")

    buf.seek(0)
    fake_infos = [MagicMock(file_size=1, filename="x")] * (_MAX_ZIP_ENTRIES + 1)
    with patch.object(zipfile.ZipFile, "infolist", return_value=fake_infos):
        assert not _is_zip_safe_for_deep_scan(buf)

    # ZIP64 preflight: reject huge/truncated/corrupt ZIP64 EOCD before zipfile.ZipFile()
    z64_eocd = bytearray(56)
    z64_eocd[0:4] = b"PK\x06\x06"
    struct.pack_into("<QQ", z64_eocd, 32, 1, 10 * 1024 * 1024)
    z64_loc = bytearray(20)
    z64_loc[0:4] = b"PK\x06\x07"
    struct.pack_into("<Q", z64_loc, 8, 0)
    classic_eocd = bytearray(22)
    classic_eocd[0:4] = b"PK\x05\x06"
    struct.pack_into("<HI", classic_eocd, 10, 1, 64)
    assert not _is_zip_eocd_bounded(io.BytesIO(bytes(z64_eocd + z64_loc + classic_eocd)))

    sentinel = bytearray(22)
    sentinel[0:4] = b"PK\x05\x06"
    struct.pack_into("<HI", sentinel, 10, 0xFFFF, 64)
    assert not _is_zip_eocd_bounded(io.BytesIO(bytes(sentinel)))
    assert not _is_zip_eocd_bounded(io.BytesIO(b"\x00" * 20 + bytes(sentinel)))
    assert not _is_zip_eocd_bounded(io.BytesIO(b"BAD!" + b"\x00" * 52 + bytes(z64_loc) + bytes(classic_eocd)))
    z64_err = MagicMock()
    z64_err.seek.side_effect = [76, 0, 0, OSError("z64 seek fail")]
    z64_err.read.return_value = bytes(z64_eocd + z64_loc + classic_eocd)
    assert not _is_zip_eocd_bounded(z64_err)


def test_panic_replay_unsorted_skip_tracker_watermark_bounds_ram() -> None:
    """Verify _SkipTracker releases Counter and degrades to O(1) count after watermark."""
    tracker = _SkipTracker(sorted_walk=False, max_seen_entries=2)
    items = [_make_dummy_file_info(f"f{i}.py") for i in range(4)]
    tracker.record(items[0])
    tracker.record(items[1])
    assert tracker.seen is not None
    assert len(tracker.seen) == 2

    # 3rd unique item crosses watermark -> seen released, count preserved at 3
    tracker.record(items[2])
    assert tracker.seen is None
    assert tracker.count == 3

    # O(1) count-based skipping skips exactly 3 replayed items then yields the 4th
    assert tracker.should_skip(items[0]) is True
    assert tracker.should_skip(items[1]) is True
    assert tracker.should_skip(items[2]) is True
    assert tracker.should_skip(items[3]) is False

    # End-to-end stream_rust_find with unsorted walk
    cfg = TraversalConfig(sort_by=SortKey.NONE)
    yielded = list(
        stream_rust_find(
            lambda _cfg, **_kw: iter(items[:2]),
            cfg,
            None,
            MagicMock(),
        ),
    )
    assert len(yielded) == 2


def test_offline_sorting_zero_disk_io_and_online_abs_single_resolve(tmp_path: Path) -> None:
    """Verify --offline sorting avoids stat()/is_dir() and online absolute paths resolve once."""
    listing = tmp_path / "offline.txt"
    listing.write_text("z.py\na.py\n", encoding="utf-8")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(listing),
        offline=True,
        sort_by=SortKey.TIME,
    )
    with patch.object(Path, "stat", side_effect=AssertionError("offline must not stat")):
        results = list(ingest_from_file(cfg))

    assert [r.relative_path.as_posix() for r in results] == ["z.py", "a.py"]

    # Online absolute path inside root reuses pre_resolved without redundant resolve()
    real_file = tmp_path / "abs_hit.py"
    real_file.write_text("print(1)\n", encoding="utf-8")
    abs_list = tmp_path / "abs.txt"
    abs_list.write_text(f"{real_file}\n", encoding="utf-8")
    cfg_abs = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(abs_list),
        offline=False,
        sort_by=SortKey.NONE,
    )
    abs_results = list(ingest_from_file(cfg_abs))
    assert [r.path for r in abs_results] == [real_file.resolve()]

    # In-root symlink preserves symlink identity instead of classifying target as regular file
    data_bin = tmp_path / "data.bin"
    data_bin.write_bytes(b"\x00\x01\x02")
    in_root_link = tmp_path / "link.py"
    try:
        in_root_link.symlink_to(data_bin)
        sym_list = tmp_path / "sym.txt"
        sym_list.write_text(f"{in_root_link}\n", encoding="utf-8")
        sym_res = list(
            ingest_from_file(
                TraversalConfig(root_paths=(tmp_path,), from_file=str(sym_list), sort_by=SortKey.NONE),
            ),
        )
        assert len(sym_res) == 1
        assert sym_res[0].relative_path == Path("link.py")
        assert sym_res[0].is_symlink is True
    except OSError:
        pass

    with patch.object(Path, "is_symlink", return_value=True):
        assert len(list(ingest_from_file(cfg_abs))) == 1

    with patch.object(Path, "is_symlink", side_effect=OSError("lstat err")):
        assert len(list(ingest_from_file(cfg_abs))) == 1


def test_from_file_fifo_nonregular_bounded_reads_and_streaming_edges(tmp_path: Path) -> None:
    """Verify --from-file rejects FIFOs/non-regular files, caps buffered/record sizes, and streams."""
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "list.fifo"
        os.mkfifo(fifo)
        with pytest.raises(ParserError, match="not a regular file"):
            open_regular_input_file(str(fifo))

    # Directory is non-regular -> ParserError
    with pytest.raises(ParserError, match="not a regular file"):
        open_regular_input_file(str(tmp_path))

    sample = tmp_path / "list.txt"
    sample.write_text("a.py\nb.py\n", encoding="utf-8")

    # fstat and fdopen OSError branches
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

    # Buffered byte/text caps
    with pytest.raises(ParserError, match="exceeds maximum size"):
        read_bounded_bytes(io.BytesIO(b"12345"), max_bytes=4, source_desc="test")

    with pytest.raises(ParserError, match="exceeds maximum size"):
        read_bounded_text(io.StringIO("12345"), max_chars=4, source_desc="test")

    # OSError during file read in read_bounded_source_text & stream_parsed_entries
    bad_fh = MagicMock()
    bad_fh.__enter__.return_value = bad_fh
    bad_fh.__exit__.return_value = None
    bad_fh.read.side_effect = OSError("disk fail")
    with (
        patch("findfmt.parsers._input_reader.open_regular_input_file", return_value=bad_fh),
        pytest.raises(ParserError, match="disk fail"),
    ):
        read_bounded_source_text(str(sample))

    with (
        patch("findfmt.parsers._input_reader.open_regular_input_file", return_value=bad_fh),
        pytest.raises(ParserError, match="disk fail"),
    ):
        list(stream_parsed_entries(str(sample)))

    # _is_outline_line ignores empty/comment lines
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

    # _stream_binary_entries: empty stream and late >65 KiB outline transition
    assert list(_stream_binary_entries(io.BytesIO(b""), source_desc="test", max_record_bytes=64)) == []
    late_outline = b"# " + (b"x" * 70_000) + b"\npkg/\n\tchild.py\n"
    outline_entries = list(
        _stream_binary_entries(io.BytesIO(late_outline), source_desc="test", max_record_bytes=80_000),
    )
    assert [e.path_str for e in outline_entries] == ["pkg", "pkg/child.py"]

    # stream_parsed_entries: binary stdin OSError, text-only stdin (empty, NUL, outline, limit)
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
        list(stream_parsed_entries("-", stream=io.StringIO("abcdef\n"), max_record_bytes=4))

    assert list(stream_parsed_entries(None)) == []


def test_version_sort_handles_5000_digit_and_unicode_decimal_filenames(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SortKey.VERSION handles 5000+ digit runs without ValueError and matches Rust."""
    huge_a = "9" * 5000
    huge_b = "1" + "0" * 5000
    huge_a_padded = "000" + huge_a
    assert _SortChunk(huge_a) == _SortChunk(huge_a_padded)
    assert _SortChunk(huge_a) < _SortChunk(huge_b)
    assert _SortChunk("\u0661\u0660") == _SortChunk("10")
    assert natural_sort_key(f"f_{huge_a}") < natural_sort_key(f"f_{huge_b}")

    # Cross-backend parity with long digit filenames on disk (within 255-byte POSIX name limit)
    (tmp_path / ("f_" + "9" * 200)).write_text("a\n", encoding="utf-8")
    (tmp_path / ("f_" + "1" + "0" * 200)).write_text("b\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,), sort_by=SortKey.VERSION)
    items = assert_traversal_parity(cfg, monkeypatch)
    assert [it.path.name for it in items] == ["f_" + "9" * 200, "f_" + "1" + "0" * 200]
