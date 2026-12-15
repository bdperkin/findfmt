"""Streaming TTY pager unit tests for _StreamingPagerStream and --literal/--print0 (#899)."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
import typer

from findfmt.cli._pager_stream import (
    _resolve_pager_command,
    _split_pager_tokens,
    _StreamingPagerStream,
)
from findfmt.cli.runner import _deliver_output
from findfmt.cli.terminal import PagerController
from findfmt.exceptions import FindFmtError
from findfmt.formatters import OutputFormat, get_formatter
from findfmt.models import FileInfo
from tests.unit.test_cli.test_pager import MockCapturePager, MockInteractiveStream

if TYPE_CHECKING:
    from collections.abc import Iterable


def _sample_files(count: int, *, name_prefix: str = "file") -> list[FileInfo]:
    """Build synthetic FileInfo records for streaming pager tests."""
    return [
        FileInfo(
            path=Path(f"/workspace/{name_prefix}_{idx}.py"),
            relative_path=Path(f"{name_prefix}_{idx}.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=10 + idx,
        )
        for idx in range(count)
    ]


def test_resolve_pager_command_variants() -> None:
    """_resolve_pager_command handles PAGER overrides, invalid quoting, and fallbacks ([A-18])."""
    assert _resolve_pager_command({"PAGER": ""}) is None
    assert _resolve_pager_command({"PAGER": "   "}) is None
    assert _resolve_pager_command({"PAGER": "'unclosed"}) is None
    assert _resolve_pager_command({"PAGER": "definitely_nonexistent_pager_bin_xyz"}) is None
    assert _split_pager_tokens('"C:\\Program Files\\less.exe" -R', posix=False) == [
        "C:\\Program Files\\less.exe",
        "-R",
    ]
    assert _split_pager_tokens("'/usr/bin/less' -R", posix=True) == [
        "/usr/bin/less",
        "-R",
    ]
    py_cmd = f"{shlex.quote(sys.executable)} -c pass"
    resolved = _resolve_pager_command({"PAGER": py_cmd})
    assert resolved is not None
    assert resolved[1:] == ["-c", "pass"]
    target = "findfmt.cli._pager_stream.safe_which"
    with patch(
        target,
        side_effect=lambda name, **_kw: "/usr/bin/less" if name == "less" else None,
    ):
        assert _resolve_pager_command({}) == ["/usr/bin/less", "-R"]

    with patch(
        target,
        side_effect=lambda name, **_kw: "/usr/bin/more" if name == "more" else None,
    ):
        assert _resolve_pager_command({}) == ["/usr/bin/more"]

    with patch(target, return_value=None):
        assert _resolve_pager_command({}) is None


def test_streaming_pager_no_duplicate_lines_and_subprocess_streaming(
    tmp_path: Path,
) -> None:
    """_StreamingPagerStream avoids duplicating lines 1..H and streams directly to subprocess ([A-18])."""
    tty_impl = MockInteractiveStream()
    cap_pager = MockCapturePager()
    ctrl_impl = PagerController(
        pager=None,
        stream=tty_impl,
        term_height=3,
        pager_impl=cap_pager,
    )
    buf_impl = _StreamingPagerStream(ctrl_impl)
    buf_impl.write("")
    buf_impl.write("partial")
    buf_impl.write("_end\n")
    buf_impl.write("line2\n")
    buf_impl.write("line3\n")
    buf_impl.flush()
    assert tty_impl.getvalue() == ""
    buf_impl.write("line4\n")
    buf_impl.finish()
    assert tty_impl.getvalue() == ""
    assert cap_pager.contents == ["partial_end\nline2\nline3\nline4\n"]
    sink_file = tmp_path / "paged.out"
    capture_script = tmp_path / "cap_pager.py"
    capture_script.write_text(
        f"import pathlib, sys\npathlib.Path({str(sink_file)!r}).write_text(sys.stdin.read(), 'utf-8')\n",
        encoding="utf-8",
    )
    pager_cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(capture_script))}"
    tty_sub = MockInteractiveStream()
    ctrl_sub = PagerController(
        pager=None,
        stream=tty_sub,
        term_height=2,
        env={"PAGER": pager_cmd},
    )
    buf_sub = _StreamingPagerStream(ctrl_sub)
    buf_sub.write("row1\n")
    buf_sub.write("row2\n")
    assert tty_sub.getvalue() == ""
    buf_sub.write("row3\n")
    buf_sub.flush()
    buf_sub.write("row4\n")
    buf_sub.finish()
    assert tty_sub.getvalue() == ""
    assert sink_file.read_text(encoding="utf-8") == "row1\nrow2\nrow3\nrow4\n"
    sink_forced = tmp_path / "forced.out"
    capture_forced = tmp_path / "cap_forced.py"
    capture_forced.write_text(
        f"import pathlib, sys\npathlib.Path({str(sink_forced)!r}).write_text(sys.stdin.read(), 'utf-8')\n",
        encoding="utf-8",
    )
    forced_cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(capture_forced))}"
    tty_forced = MockInteractiveStream()
    ctrl_forced = PagerController(
        pager=True,
        stream=tty_forced,
        env={"PAGER": forced_cmd},
    )
    buf_forced = _StreamingPagerStream(ctrl_forced)
    buf_forced.write("only_one\n")
    buf_forced.finish()
    assert tty_forced.getvalue() == ""
    assert sink_forced.read_text(encoding="utf-8") == "only_one\n"


def test_streaming_pager_direct_fallbacks_and_empty_finish() -> None:
    """_StreamingPagerStream handles missing/failing pager and empty streams ([A-18])."""
    tty_empty = MockInteractiveStream()
    ctrl_empty = PagerController(pager=None, stream=tty_empty, term_height=5)
    buf_empty = _StreamingPagerStream(ctrl_empty)
    buf_empty.finish()
    assert tty_empty.getvalue() == ""
    tty_direct = MockInteractiveStream()
    ctrl_direct = PagerController(
        pager=None,
        stream=tty_direct,
        term_height=1,
        env={"PAGER": ""},
    )
    buf_direct = _StreamingPagerStream(ctrl_direct)
    buf_direct.write("a\n")
    buf_direct.write("b\n")
    buf_direct.write("c\n")
    buf_direct.flush()
    buf_direct.finish()
    assert tty_direct.getvalue() == "a\nb\nc\n"
    tty_oserr = MockInteractiveStream()
    ctrl_oserr = PagerController(
        pager=None,
        stream=tty_oserr,
        term_height=1,
        env={"PAGER": f"{shlex.quote(sys.executable)} -c pass"},
    )
    with patch("subprocess.Popen", side_effect=OSError("spawn failed")):
        buf_oserr = _StreamingPagerStream(ctrl_oserr)
        buf_oserr.write("x\n")
        buf_oserr.write("y\n")
        buf_oserr.finish()

    assert tty_oserr.getvalue() == "x\ny\n"
    tty_nostdin = MockInteractiveStream()
    ctrl_nostdin = PagerController(
        pager=None,
        stream=tty_nostdin,
        term_height=1,
        env={"PAGER": f"{shlex.quote(sys.executable)} -c pass"},
    )
    fake_proc = MagicMock(spec=subprocess.Popen)
    fake_proc.stdin = None
    with patch("subprocess.Popen", return_value=fake_proc):
        buf_nostdin = _StreamingPagerStream(ctrl_nostdin)
        buf_nostdin.write("m\n")
        buf_nostdin.write("n\n")
        buf_nostdin.finish()

    assert tty_nostdin.getvalue() == "m\nn\n"
    fake_proc.wait.assert_called_once()


def test_streaming_pager_broken_pipe_and_midstream_error() -> None:
    """_StreamingPagerStream reaps child on BrokenPipeError and mid-stream FindFmtError ([A-18])."""
    tty_bp = MockInteractiveStream()
    ctrl_bp = PagerController(
        pager=None,
        stream=tty_bp,
        term_height=1,
        env={"PAGER": f"{shlex.quote(sys.executable)} -c pass"},
    )
    bp_proc = MagicMock(spec=subprocess.Popen)
    bp_stdin = MagicMock()
    bp_stdin.write.side_effect = OSError("broken pipe")
    bp_proc.stdin = bp_stdin
    with patch("subprocess.Popen", return_value=bp_proc):
        buf_bp = _StreamingPagerStream(ctrl_bp)
        buf_bp.write("first\n")
        with pytest.raises(BrokenPipeError):
            buf_bp.write("second\n")

    bp_proc.wait.assert_called_once()
    formatter = get_formatter(OutputFormat.TEXT)
    tty_err = MockInteractiveStream()
    ctrl_err = PagerController(
        pager=True,
        stream=tty_err,
        env={"PAGER": f"{shlex.quote(sys.executable)} -c pass"},
    )
    err_proc = MagicMock(spec=subprocess.Popen)
    err_proc.stdin = MagicMock()
    midstream_err = FindFmtError("mid-stream failure")

    def _boom_files() -> Iterable[FileInfo]:
        yield _sample_files(1)[0]
        raise midstream_err

    with (
        patch("subprocess.Popen", return_value=err_proc),
        pytest.raises(typer.Exit) as exc,
    ):
        _deliver_output(
            formatter,
            _boom_files(),
            ctrl_err,
            tty_err,
            pager=True,
            custom_controller=True,
        )

    assert exc.value.exit_code == 2
    err_proc.terminate.assert_called_once()
    err_proc.wait.assert_called_once()
