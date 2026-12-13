"""CLI runner, pager, and entrypoint integration tests for signal and pipe handling."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, TextIO, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import typer
import typer.core
from typer.testing import CliRunner

from findfmt.cli import (
    FindfmtCommand,
    app,
    display_with_pager,
    execute_findfmt,
)
from findfmt.cli.entrypoints import _invoke_with_defaults
from findfmt.cli.runner import _deliver_output
from findfmt.cli.terminal import PagerController
from findfmt.formatters import OutputFormat, get_formatter

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from findfmt.models import FileInfo, TraversalConfig


@pytest.fixture(autouse=True)
def _protect_pytest_stdout() -> Iterator[MagicMock | AsyncMock]:
    """Safely mock os.dup2 during in-process tests to protect pytest."""
    with patch("os.dup2") as mock_dup2:
        yield mock_dup2


def test_deliver_output_broken_pipe() -> None:
    """Verify _deliver_output traps BrokenPipeError and exits cleanly."""
    formatter = get_formatter(OutputFormat.TEXT)
    pager_ctrl = PagerController()

    class BrokenStream:
        def isatty(self) -> bool:
            return False

        def write(self, _s: str) -> int:
            raise BrokenPipeError

        def writelines(self, _lines: object) -> None:
            raise BrokenPipeError

        def flush(self) -> None:
            raise BrokenPipeError

    with pytest.raises(typer.Exit) as exc:
        _deliver_output(
            formatter,
            [],
            pager_ctrl,
            cast("TextIO", BrokenStream()),
            pager=False,
            custom_controller=False,
        )

    assert exc.value.exit_code == 0


def test_execute_findfmt_keyboard_interrupt(tmp_path: Path) -> None:
    """Verify execute_findfmt catches KeyboardInterrupt, closes sink, and leaves no partial file."""
    out_file = tmp_path / "out.txt"

    def _interrupted_find(_config: TraversalConfig) -> Iterable[FileInfo]:
        raise KeyboardInterrupt

    with pytest.raises(typer.Exit) as exc:
        execute_findfmt(
            paths=[tmp_path],
            tags=None,
            exclude_tags=None,
            all_tags=False,
            shebang=None,
            no_ignore=False,
            hidden=False,
            follow_symlinks=False,
            output_format=OutputFormat.TEXT,
            output=out_file,
            print0=False,
            list_tags=False,
            summary=False,
            find_files_func=_interrupted_find,
        )

    assert exc.value.exit_code == 130
    assert not out_file.exists()
    assert list(tmp_path.iterdir()) == []


def test_execute_findfmt_summary_broken_pipe(tmp_path: Path) -> None:
    """Verify execute_findfmt catches BrokenPipeError during summary reporting."""
    with patch("findfmt.cli.runner.write_summary", side_effect=BrokenPipeError):
        with pytest.raises(typer.Exit) as exc:
            execute_findfmt(
                paths=[tmp_path],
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
                summary=True,
                find_files_func=lambda _cfg: [],
            )

        assert exc.value.exit_code == 0


def test_display_with_pager_broken_pipe() -> None:
    """Verify display_with_pager catches BrokenPipeError and exits cleanly."""
    mock_ctrl = MagicMock()
    mock_ctrl.display.side_effect = BrokenPipeError("Closed pipe")
    with patch("findfmt.cli.pager.PagerController", return_value=mock_ctrl):
        with pytest.raises(typer.Exit) as exc:
            display_with_pager("Sample Help Content")

        assert exc.value.exit_code == 0


def test_pager_controller_display_pager_broken_pipe() -> None:
    """Verify PagerController.display swallows BrokenPipeError during paging."""
    controller = PagerController(pager=True, stream=sys.stdout)
    mock_pager = MagicMock()
    mock_pager.show.side_effect = BrokenPipeError("Closed pager")
    controller.pager_impl = mock_pager
    with patch.object(controller, "should_page", return_value=True):
        controller.display("Test content\nLine 2\n")


def test_entrypoints_invoke_with_defaults_broken_pipe() -> None:
    """Verify _invoke_with_defaults catches BrokenPipeError and returns 0."""
    with patch("findfmt.cli.runner.execute_findfmt", side_effect=BrokenPipeError):
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 0


def test_entrypoints_invoke_with_defaults_keyboard_interrupt() -> None:
    """Verify _invoke_with_defaults catches KeyboardInterrupt and returns 130."""
    with patch("findfmt.cli.runner.execute_findfmt", side_effect=KeyboardInterrupt):
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 130


def test_cli_runner_invoke_broken_pipe() -> None:
    """Verify CliRunner invocation handles BrokenPipeError cleanly."""
    runner = CliRunner()
    with patch("findfmt.cli.runner.execute_findfmt", side_effect=BrokenPipeError):
        result = runner.invoke(app, ["."])
        assert result.exit_code == 0


def test_cli_runner_invoke_keyboard_interrupt() -> None:
    """Verify CliRunner invocation handles KeyboardInterrupt cleanly."""
    runner = CliRunner()
    with patch("findfmt.cli.runner.execute_findfmt", side_effect=KeyboardInterrupt):
        result = runner.invoke(app, ["."])
        assert result.exit_code == 130


def test_entrypoints_invoke_with_defaults_typer_exit() -> None:
    """Verify _invoke_with_defaults returns exit_code when cmd raises typer.Exit."""
    with patch("typer.main.get_command") as mock_get_cmd:
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = typer.Exit(code=42)
        mock_get_cmd.return_value = mock_cmd
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 42


class _PacifyFlushWrapper:
    """Mock stream wrapper simulating Click/Typer's internal PacifyFlushWrapper naming."""

    def __init__(self, stream: object) -> None:
        self.stream = stream


def test_findfmt_command_main_click_pacify_flush_standalone() -> None:
    """Verify FindfmtCommand.main exits 0 when Click raises SystemExit(1) on broken pipe."""
    cmd = FindfmtCommand(name="test")
    wrapped_stdout = _PacifyFlushWrapper(sys.stdout)
    with (
        patch.object(typer.core.TyperCommand, "main", side_effect=SystemExit(1)),
        patch("sys.stdout", wrapped_stdout),
        pytest.raises(SystemExit) as exc,
    ):
        cmd.main(args=["."], standalone_mode=True)

    assert exc.value.code == 0


def test_findfmt_command_main_click_pacify_flush_non_standalone() -> None:
    """Verify FindfmtCommand.main returns 0 when Click raises SystemExit(1) non-standalone."""
    cmd = FindfmtCommand(name="test")
    wrapped_stdout = _PacifyFlushWrapper(sys.stdout)
    with (
        patch.object(typer.core.TyperCommand, "main", side_effect=SystemExit(1)),
        patch("sys.stdout", wrapped_stdout),
    ):
        code = cmd.main(args=["."], standalone_mode=False)
        assert code == 0


def test_findfmt_command_main_reraises_other_system_exit() -> None:
    """Verify FindfmtCommand.main re-raises regular SystemExit error."""
    cmd = FindfmtCommand(name="test")
    with (
        patch.object(typer.core.TyperCommand, "main", side_effect=SystemExit(2)),
        pytest.raises(SystemExit) as exc,
    ):
        cmd.main(args=["."], standalone_mode=True)

    assert exc.value.code == 2


def test_entrypoints_invoke_with_defaults_click_pacify_flush() -> None:
    """Verify _invoke_with_defaults returns 0 when Click raises SystemExit(1) on broken pipe."""
    wrapped_stdout = _PacifyFlushWrapper(sys.stdout)
    with (
        patch("typer.main.get_command") as mock_get_cmd,
        patch("sys.stdout", wrapped_stdout),
    ):
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = SystemExit(1)
        mock_get_cmd.return_value = mock_cmd
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 0


def test_entrypoints_invoke_with_defaults_reraises_other_system_exit() -> None:
    """Verify _invoke_with_defaults returns non-zero code on other SystemExit."""
    with patch("typer.main.get_command") as mock_get_cmd:
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = SystemExit(2)
        mock_get_cmd.return_value = mock_cmd
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 2


def test_entrypoints_invoke_with_defaults_system_exit_1_regular() -> None:
    """Verify _invoke_with_defaults returns 1 when SystemExit(1) is not from broken pipe."""
    with patch("typer.main.get_command") as mock_get_cmd:
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = SystemExit(1)
        mock_get_cmd.return_value = mock_cmd
        code = _invoke_with_defaults("findfmt", {}, argv=["."])
        assert code == 1
