"""Unit and subprocess tests for Unix signal handlers and broken pipe recovery."""

from __future__ import annotations

import io
import os
import signal
import subprocess
import sys
import threading
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import typer

from findfmt.cli import (
    handle_broken_pipe,
    handle_keyboard_interrupt,
    install_signal_handlers,
    is_broken_pipe_wrapper,
    trap_cli_signals,
)
from findfmt.cli.signals import _sigint_handler
from findfmt.formatters import OutputFormat

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture(autouse=True)
def _protect_pytest_stdout() -> Iterator[MagicMock | AsyncMock]:
    """Safely mock os.dup2 during in-process tests to protect pytest."""
    with patch("os.dup2") as mock_dup2:
        yield mock_dup2


def test_handle_broken_pipe_default() -> None:
    """Verify handle_broken_pipe flushes and exits cleanly with code 0."""
    with pytest.raises(typer.Exit) as exc:
        handle_broken_pipe()

    assert exc.value.exit_code == 0


def test_handle_broken_pipe_real_dup2() -> None:
    """Verify handle_broken_pipe executes real os.dup2 without error."""
    orig_fd = os.dup(1)
    try:
        with patch("os.dup2", side_effect=os.dup2):
            with pytest.raises(typer.Exit) as exc:
                handle_broken_pipe()

            assert exc.value.exit_code == 0
    finally:
        os.dup2(orig_fd, 1)
        os.close(orig_fd)


def test_handle_broken_pipe_with_stream() -> None:
    """Verify handle_broken_pipe flushes custom stream without redirecting process stdout (#899)."""
    mock_stream = MagicMock()
    with patch("os.dup2") as mock_dup2:
        with pytest.raises(typer.Exit) as exc:
            handle_broken_pipe(mock_stream)

        mock_stream.flush.assert_called_once()
        mock_dup2.assert_not_called()
        assert exc.value.exit_code == 0


def test_handle_broken_pipe_stream_flush_raises() -> None:
    """Verify handle_broken_pipe ignores flush errors on broken streams."""
    mock_stream = MagicMock()
    mock_stream.flush.side_effect = BrokenPipeError("Pipe broken")
    with pytest.raises(typer.Exit) as exc:
        handle_broken_pipe(mock_stream)

    assert exc.value.exit_code == 0


def test_handle_broken_pipe_os_dup_error() -> None:
    """Verify handle_broken_pipe gracefully handles os.dup2 failures."""
    with patch("os.dup2", side_effect=OSError("dup2 failed")):
        with pytest.raises(typer.Exit) as exc:
            handle_broken_pipe()

        assert exc.value.exit_code == 0


def test_handle_broken_pipe_no_fileno() -> None:
    """Verify handle_broken_pipe handles streams without fileno."""
    with patch("sys.stdout", io.StringIO()):
        with pytest.raises(typer.Exit) as exc:
            handle_broken_pipe()

        assert exc.value.exit_code == 0


def test_handle_keyboard_interrupt() -> None:
    """Verify handle_keyboard_interrupt exits cleanly with status 130."""
    with pytest.raises(typer.Exit) as exc:
        handle_keyboard_interrupt()

    assert exc.value.exit_code == 130


def test_trap_cli_signals_normal() -> None:
    """Verify trap_cli_signals allows normal execution without exception."""
    executed = False
    with trap_cli_signals():
        executed = True

    assert executed is True


def test_trap_cli_signals_broken_pipe_non_standalone() -> None:
    """Verify trap_cli_signals raises typer.Exit(0) when not standalone."""
    with pytest.raises(typer.Exit) as exc, trap_cli_signals():
        raise BrokenPipeError

    assert exc.value.exit_code == 0


def test_trap_cli_signals_broken_pipe_standalone() -> None:
    """Verify trap_cli_signals exits via sys.exit(0) when in standalone mode."""
    with pytest.raises(SystemExit) as exc, trap_cli_signals(standalone_mode=True):
        raise BrokenPipeError

    assert exc.value.code == 0


def test_trap_cli_signals_keyboard_interrupt_non_standalone() -> None:
    """Verify trap_cli_signals raises typer.Exit(130) when not standalone."""
    with pytest.raises(typer.Exit) as exc, trap_cli_signals():
        raise KeyboardInterrupt

    assert exc.value.exit_code == 130


def test_trap_cli_signals_keyboard_interrupt_standalone() -> None:
    """Verify trap_cli_signals exits via sys.exit(130) when in standalone mode."""
    with pytest.raises(SystemExit) as exc, trap_cli_signals(standalone_mode=True):
        raise KeyboardInterrupt

    assert exc.value.code == 130


def test_sigint_handler() -> None:
    """Verify _sigint_handler exits with Unix status 130."""
    with pytest.raises(SystemExit) as exc:
        _sigint_handler(signal.SIGINT, None)

    assert exc.value.code == 130


def test_install_signal_handlers_worker_thread() -> None:
    """Verify install_signal_handlers is skipped outside main thread."""
    result: list[None] = []
    thread = threading.Thread(target=lambda: result.append(install_signal_handlers()))
    thread.start()
    thread.join()
    assert result == [None]


def test_install_signal_handlers_value_error() -> None:
    """Verify install_signal_handlers gracefully handles ValueError."""
    with patch("signal.signal", side_effect=ValueError("Invalid signal")):
        install_signal_handlers()


def test_is_broken_pipe_wrapper() -> None:
    """Verify is_broken_pipe_wrapper detects wrapper classes and ignores normal streams."""
    assert not is_broken_pipe_wrapper(None)
    assert not is_broken_pipe_wrapper(io.StringIO())

    class FakePacifyFlushWrapper:
        pass

    assert is_broken_pipe_wrapper(FakePacifyFlushWrapper())


@pytest.fixture(scope="module")
def broken_pipe_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create a directory tree large enough to exceed OS pipe buffers across all formats."""
    root = tmp_path_factory.mktemp("pipe_tree")
    for i in range(350):
        (root / f"entry_{i:04d}_{'x' * 180}.txt").write_text("data\n")

    return root


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal tests")
def test_subprocess_pipeline_head_truncation(tmp_path: Path) -> None:
    """Verify findfmt piped to closed reader exits with code 0 and no traceback."""
    for i in range(50):
        (tmp_path / f"file_{i}.txt").write_text("content\n")

    cmd = [sys.executable, "-m", "findfmt", str(tmp_path)]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None
    first_line = proc.stdout.readline()
    assert len(first_line) > 0
    proc.stdout.close()
    _, err = proc.communicate(timeout=5)
    assert proc.returncode == 0
    assert b"BrokenPipeError" not in err
    assert b"Traceback" not in err


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal tests")
def test_subprocess_sigint_clean_exit(broken_pipe_tree: Path) -> None:
    """Verify findfmt interrupted by SIGINT exits with code 130 and no traceback."""
    cmd = [
        sys.executable,
        "-m",
        "findfmt",
        str(broken_pipe_tree),
        str(broken_pipe_tree),
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None
    first_line = proc.stdout.readline()
    assert len(first_line) > 0
    proc.send_signal(signal.SIGINT)
    _, err = proc.communicate(timeout=10)
    assert proc.returncode == 130
    assert b"KeyboardInterrupt" not in err
    assert b"Traceback" not in err


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal tests")
def test_subprocess_help_pipeline_truncation() -> None:
    """Verify findfmt --help piped to closed reader exits with code 0."""
    cmd = [sys.executable, "-m", "findfmt", "--help"]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None
    first_line = proc.stdout.readline()
    assert len(first_line) > 0
    proc.stdout.close()
    _, err = proc.communicate(timeout=5)
    assert proc.returncode == 0, f"Error: {err.decode()}"
    assert b"BrokenPipeError" not in err
    assert b"Traceback" not in err


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal tests")
@pytest.mark.parametrize("fmt", [f.value for f in OutputFormat])
def test_broken_pipe_exit_code_consistent(broken_pipe_tree: Path, fmt: str) -> None:
    """Verify every output format exits with code 0 and empty stderr on broken pipe."""
    cmd = [sys.executable, "-m", "findfmt", "-f", fmt, str(broken_pipe_tree)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    assert len(proc.stdout.read(1)) == 1
    proc.stdout.close()
    _, err = proc.communicate(timeout=10)
    assert proc.returncode == 0
    assert err == b""
