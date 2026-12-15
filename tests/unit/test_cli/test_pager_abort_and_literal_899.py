"""Streaming pager stdout routing, abort termination, and --literal/--print0 tests (#899)."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from findfmt.cli._pager_stream import _resolve_subprocess_stdout, _StreamingPagerStream
from findfmt.cli.runner import execute_findfmt
from findfmt.cli.terminal import PagerController
from findfmt.formatters import OutputFormat
from findfmt.models import FileInfo
from tests.unit.test_cli.test_pager import MockCapturePager, MockInteractiveStream
from tests.unit.test_cli.test_pager_streaming_899 import _sample_files


def test_streaming_pager_stdout_routing_and_abort_termination(tmp_path: Path) -> None:
    """Pager routes stdout for distinct OS streams and terminates/kills child on abort (#899)."""
    assert _resolve_subprocess_stdout(sys.stdout) is None
    assert _resolve_subprocess_stdout(MockInteractiveStream()) is None
    real_file = tmp_path / "tty_sink.txt"
    with real_file.open("w", encoding="utf-8") as handle:
        assert _resolve_subprocess_stdout(handle) is handle

    tty_abort = MockInteractiveStream()
    ctrl_abort = PagerController(
        pager=True,
        stream=tty_abort,
        env={"PAGER": f"{shlex.quote(sys.executable)} -c pass"},
    )
    abort_proc = MagicMock(spec=subprocess.Popen)
    abort_proc.stdin = MagicMock()
    with patch("subprocess.Popen", return_value=abort_proc):
        buf_abort = _StreamingPagerStream(ctrl_abort)
        buf_abort.write("hello\n")
        buf_abort.close()

    abort_proc.terminate.assert_called_once()
    abort_proc.wait.assert_called_once()
    timeout_proc = MagicMock(spec=subprocess.Popen)
    timeout_proc.stdin = MagicMock()
    timeout_proc.wait.side_effect = [
        subprocess.TimeoutExpired(cmd=["less"], timeout=1.0),
        0,
    ]
    with patch("subprocess.Popen", return_value=timeout_proc):
        buf_timeout = _StreamingPagerStream(ctrl_abort)
        buf_timeout.write("hello\n")
        buf_timeout.close()

    timeout_proc.terminate.assert_called_once()
    timeout_proc.kill.assert_called_once()
    oserr_proc = MagicMock(spec=subprocess.Popen)
    oserr_proc.stdin = MagicMock()
    oserr_proc.wait.side_effect = OSError("already reaped")
    with patch("subprocess.Popen", return_value=oserr_proc):
        buf_oserr = _StreamingPagerStream(ctrl_abort)
        buf_oserr.write("hello\n")
        buf_oserr.close()

    oserr_proc.terminate.assert_called_once()


def test_tty_literal_and_print0_preserved_under_no_color() -> None:
    """--literal and --print0 preserve raw bytes under NO_COLOR=1, and --print0 skips auto-paging ([A-18])."""
    ansi_file = FileInfo(
        path=Path("/workspace/\x1b[31mraw.txt"),
        relative_path=Path("\x1b[31mraw.txt"),
        tags=frozenset({"text"}),
        size_bytes=5,
    )
    tty_lit = MockInteractiveStream()
    pager_lit = MockCapturePager()
    ctrl_lit = PagerController(
        pager=True,
        stream=tty_lit,
        pager_impl=pager_lit,
        env={"NO_COLOR": "1"},
    )
    execute_findfmt(
        paths=[Path()],
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        hidden=False,
        follow_symlinks=False,
        output_format=OutputFormat.TEXT,
        print0=False,
        list_tags=False,
        summary=False,
        literal=True,
        find_files_func=lambda _: [ansi_file],
        pager=True,
        stream=tty_lit,
        pager_controller=ctrl_lit,
    )
    assert len(pager_lit.contents) == 1
    assert "\x1b[31mraw.txt" in pager_lit.contents[0]
    tty_nul = MockInteractiveStream()
    pager_nul = MockCapturePager()
    ctrl_nul = PagerController(
        pager=None,
        stream=tty_nul,
        term_height=1,
        pager_impl=pager_nul,
        env={"NO_COLOR": "1"},
    )
    execute_findfmt(
        paths=[Path()],
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        hidden=False,
        follow_symlinks=False,
        output_format=OutputFormat.TEXT,
        print0=True,
        list_tags=False,
        summary=False,
        find_files_func=lambda _: [ansi_file, *_sample_files(5)],
        stream=tty_nul,
        pager_controller=ctrl_nul,
    )
    assert pager_nul.contents == []
    assert "\x1b[31mraw.txt\0" in tty_nul.getvalue()
