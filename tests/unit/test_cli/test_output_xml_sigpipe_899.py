"""Hardening tests for atomic --output, XML 1.0 --literal, and SIGPIPE fd guard (#899)."""

from __future__ import annotations

import io
import os
import stat
import sys
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest
import typer

from findfmt.cli.output_sink import _read_process_umask, open_output_sink
from findfmt.cli.signals import handle_broken_pipe
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.models import FileInfo

POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32",
    reason="POSIX FIFO/symlink semantics required",
)


def test_read_process_umask_variants(tmp_path: Path) -> None:
    """_read_process_umask parses /proc/self/status cleanly and returns None when unavailable ([A-09])."""
    status_ok = tmp_path / "status_ok"
    status_ok.write_text("Name:\tpython\nUmask:\t0077\nState:\tR\n", encoding="utf-8")
    assert _read_process_umask(status_ok) == 0o077
    status_missing_field = tmp_path / "status_nofield"
    status_missing_field.write_text("Name:\tpython\nState:\tR\n", encoding="utf-8")
    assert _read_process_umask(status_missing_field) is None
    status_bad = tmp_path / "status_bad"
    status_bad.write_text("Umask:\tnot_octal\n", encoding="utf-8")
    assert _read_process_umask(status_bad) is None
    assert _read_process_umask(tmp_path / "does_not_exist") is None
    # When umask detection returns None, staging permissions are not widened
    target_none = tmp_path / "restricted.txt"
    with (
        patch("findfmt.cli.output_sink._read_process_umask", return_value=None),
        patch.object(Path, "chmod") as mock_chmod,
        open_output_sink(target_none) as sink,
    ):
        sink.stream.write("keep restrictive\n")

    mock_chmod.assert_not_called()
    assert target_none.read_text(encoding="utf-8") == "keep restrictive\n"
    # When umask detection returns an explicit mask, chmod applies (0o666 & ~mask) and tolerates OSError
    target_mask = tmp_path / "masked.txt"
    with (
        patch("findfmt.cli.output_sink._read_process_umask", return_value=0o022),
        patch.object(
            Path,
            "chmod",
            side_effect=OSError("chmod denied"),
        ) as mock_chmod_err,
        open_output_sink(target_mask) as sink_mask,
    ):
        sink_mask.stream.write("with mask\n")

    mock_chmod_err.assert_called_once_with(0o644)
    assert target_mask.read_text(encoding="utf-8") == "with mask\n"


def test_output_sink_devnull_opens_directly_without_staging() -> None:
    """Opening os.devnull writes directly without temp staging or os.replace ([A-09])."""
    with patch("os.replace") as mock_replace:
        with open_output_sink(os.devnull) as sink:
            assert sink.temp_path is None
            assert sink.target_path == Path(os.devnull)
            sink.stream.write("discarded output\n")

        mock_replace.assert_not_called()

    assert sink.stream.closed
    if sys.platform != "win32":
        assert stat.S_ISCHR(Path(os.devnull).stat().st_mode)


@POSIX_ONLY
def test_output_sink_fifo_and_symlinks(tmp_path: Path) -> None:
    """OutputSink writes directly to FIFOs, preserves symlinks, and rejects cyclic links ([A-09])."""
    fifo_path = tmp_path / "out.fifo"
    os.mkfifo(fifo_path)
    received: list[str] = []

    def _reader() -> None:
        received.append(fifo_path.read_text(encoding="utf-8"))

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()
    with open_output_sink(fifo_path) as sink:
        assert sink.temp_path is None
        sink.stream.write("fifo payload\n")

    thread.join(timeout=5.0)
    assert received == ["fifo payload\n"]
    assert stat.S_ISFIFO(fifo_path.stat().st_mode)
    real_file = tmp_path / "dest.txt"
    real_file.write_text("old\n", encoding="utf-8")
    link_file = tmp_path / "link.txt"
    link_file.symlink_to(real_file)
    with open_output_sink(link_file) as sink:
        assert sink.target_path == real_file.resolve()
        sink.stream.write("new content\n")

    assert link_file.is_symlink()
    assert real_file.read_text(encoding="utf-8") == "new content\n"
    other_dir = tmp_path / "other_dir"
    other_dir.mkdir()
    outside_file = other_dir / "outside.txt"
    outside_file.write_text("protected\n", encoding="utf-8")
    cross_dir_link = tmp_path / "escape.txt"
    cross_dir_link.symlink_to(outside_file)
    with pytest.raises(typer.Exit) as cross_exc:
        open_output_sink(cross_dir_link)

    assert cross_exc.value.exit_code == 2
    assert outside_file.read_text(encoding="utf-8") == "protected\n"
    dangling_target = tmp_path / "missing.txt"
    dangling_link = tmp_path / "dangling.txt"
    dangling_link.symlink_to(dangling_target)
    with pytest.raises(typer.Exit) as dangling_exc:
        open_output_sink(dangling_link)

    assert dangling_exc.value.exit_code == 2
    assert not dangling_target.exists()
    loop_a = tmp_path / "loop_a"
    loop_b = tmp_path / "loop_b"
    loop_a.symlink_to(loop_b)
    loop_b.symlink_to(loop_a)
    with pytest.raises(typer.Exit) as exc:
        open_output_sink(loop_a)

    assert exc.value.exit_code == 2


def test_xml_formatter_literal_is_always_well_formed_xml_1_0() -> None:
    """XmlFormatter(literal=True) masks all illegal XML 1.0 C0 controls so ET.fromstring succeeds ([A-26])."""
    illegal_c0 = "".join(chr(c) for c in range(0x20) if c not in (0x9, 0xA, 0xD))
    hostile = FileInfo(
        path=Path(f"dir_{illegal_c0}/file_{illegal_c0}\x7f\u202e.txt"),
        relative_path=Path(f"dir_{illegal_c0}/file_{illegal_c0}\x7f\u202e.txt"),
        tags=frozenset({"text", f"tag_{illegal_c0}"}),
        symlink_target=f"target_{illegal_c0}",
        shebang=f"#!/bin/sh \x1b[32m{illegal_c0}",
        mime_type=f"text/plain{illegal_c0}",
    )
    xml_out = XmlFormatter(literal=True).format([hostile])
    parsed = ET.fromstring(xml_out)
    assert parsed.tag == "tree"
    assert "\u202e" in xml_out
    assert "[32m" in xml_out
    for ch in illegal_c0:
        assert ch not in xml_out


def test_handle_broken_pipe_only_redirects_process_stdout() -> None:
    """handle_broken_pipe guards os.dup2 to sys.stdout only ([A-27])."""
    custom = io.StringIO()
    with patch("os.dup2") as mock_dup2:
        with pytest.raises(typer.Exit) as exc:
            handle_broken_pipe(custom)

        assert exc.value.exit_code == 0
        mock_dup2.assert_not_called()
