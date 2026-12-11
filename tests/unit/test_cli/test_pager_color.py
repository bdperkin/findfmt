"""Unit tests for CLI help output color preservation and pager styling."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
import typer
import typer.core
from rich.pager import Pager

from findfmt.cli import app
from findfmt.cli.file_config import reset_active_config
from findfmt.cli.pager import (
    FindfmtCommand,
    _capture_help_output,
    _extract_raw_args,
    _help_color_env,
    resolve_color_flag,
)
from findfmt.cli.terminal import PagerController, strip_ansi


class MockInteractiveStream(io.StringIO):
    """Simulated interactive TTY stream."""

    @override
    def isatty(self) -> bool:
        """Report stream as interactive terminal."""
        return True


class MockCapturePager(Pager):
    """Capture pager output for assertions."""

    def __init__(self) -> None:
        """Initialize capture buffer."""
        self.contents: list[str] = []

    @override
    def show(self, content: str) -> None:
        """Record paged content."""
        self.contents.append(content)


def test_extract_raw_args_from_ctx_args() -> None:
    """Verify _extract_raw_args resolves argument list directly from ctx.args."""
    cmd = FindfmtCommand(name="findfmt", help="test command")
    ctx = typer.Context(cmd, info_name="findfmt")
    ctx.args = ["--no-color", "--pager"]

    extracted = _extract_raw_args(ctx)
    assert extracted == ["--no-color", "--pager"]
    assert resolve_color_flag(ctx) is False


def test_help_pager_preserves_ansi_color_on_tty() -> None:
    """Verify FindfmtCommand preserves Rich ANSI color escapes when paged on TTY."""
    cmd = FindfmtCommand(name="findfmt", help="findfmt command help description")
    ctx = typer.Context(cmd, info_name="findfmt")
    formatter = ctx.make_formatter()

    tty_stream = MockInteractiveStream()
    mock_pager = MockCapturePager()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, "stdout", tty_stream)
        mp.setenv("TERM", "xterm-256color")
        original_init = PagerController.__init__

        def custom_init(self: PagerController, *args: Any, **kwargs: Any) -> None:
            kwargs["term_height"] = 5
            kwargs["pager_impl"] = mock_pager
            original_init(self, *args, **kwargs)

        mp.setattr(PagerController, "__init__", custom_init)
        cmd.format_help(ctx, formatter)

    assert len(mock_pager.contents) == 1
    # Paged content must retain Rich ANSI escape sequences
    assert "\x1b[" in mock_pager.contents[0]
    assert "Usage: findfmt" in strip_ansi(mock_pager.contents[0])


def test_help_pager_strips_color_when_no_color_flag() -> None:
    """Verify FindfmtCommand suppresses ANSI colors when --no-color flag is passed."""
    cmd = FindfmtCommand(name="findfmt", help="findfmt command help description")
    ctx = typer.Context(cmd, info_name="findfmt")
    ctx.args = ["--no-color"]
    formatter = ctx.make_formatter()

    tty_stream = MockInteractiveStream()
    mock_pager = MockCapturePager()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, "stdout", tty_stream)
        original_init = PagerController.__init__

        def custom_init(self: PagerController, *args: Any, **kwargs: Any) -> None:
            kwargs["term_height"] = 5
            kwargs["pager_impl"] = mock_pager
            original_init(self, *args, **kwargs)

        mp.setattr(PagerController, "__init__", custom_init)
        cmd.format_help(ctx, formatter)

    assert len(mock_pager.contents) == 1
    assert "\x1b[" not in mock_pager.contents[0]
    assert "Usage: findfmt" in mock_pager.contents[0]


def test_help_pager_honors_no_color_env() -> None:
    """Verify FindfmtCommand suppresses ANSI colors when NO_COLOR is set."""
    cmd = FindfmtCommand(name="findfmt", help="findfmt command help description")
    ctx = typer.Context(cmd, info_name="findfmt")
    formatter = ctx.make_formatter()

    tty_stream = MockInteractiveStream()
    mock_pager = MockCapturePager()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, "stdout", tty_stream)
        mp.setenv("NO_COLOR", "1")
        original_init = PagerController.__init__

        def custom_init(self: PagerController, *args: Any, **kwargs: Any) -> None:
            kwargs["term_height"] = 5
            kwargs["pager_impl"] = mock_pager
            original_init(self, *args, **kwargs)

        mp.setattr(PagerController, "__init__", custom_init)
        cmd.format_help(ctx, formatter)

    assert len(mock_pager.contents) == 1
    assert "\x1b[" not in mock_pager.contents[0]
    assert "Usage: findfmt" in mock_pager.contents[0]


def test_help_capture_fallback_to_formatter() -> None:
    """Verify _capture_help_output falls back to formatter content if super is empty."""
    cmd = FindfmtCommand(name="findfmt", help="test fallback")
    ctx = typer.Context(cmd, info_name="findfmt")
    formatter = ctx.make_formatter()
    formatter.write("custom formatter output\n")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(typer.core.TyperCommand, "format_help", lambda _s, _c, _f: None)
        captured = _capture_help_output(cmd, ctx, formatter)

    assert "custom formatter output" in captured


def test_help_capture_empty_when_no_content() -> None:
    """Verify _capture_help_output returns empty string when neither super nor formatter write."""
    cmd = FindfmtCommand(name="findfmt", help="test empty")
    ctx = typer.Context(cmd, info_name="findfmt")
    formatter = ctx.make_formatter()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(typer.core.TyperCommand, "format_help", lambda _s, _c, _f: None)
        captured = _capture_help_output(cmd, ctx, formatter)

    assert captured == ""


def test_help_pager_preserves_color_on_dumb_term_when_forced() -> None:
    """Verify FindfmtCommand falls back to standard color system on dumb terminal."""
    cmd = FindfmtCommand(name="findfmt", help="findfmt command help description")
    ctx = typer.Context(cmd, info_name="findfmt")
    ctx.args = ["--color"]
    formatter = ctx.make_formatter()

    tty_stream = MockInteractiveStream()
    mock_pager = MockCapturePager()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, "stdout", tty_stream)
        mp.setenv("TERM", "dumb")
        original_init = PagerController.__init__

        def custom_init(self: PagerController, *args: Any, **kwargs: Any) -> None:
            kwargs["term_height"] = 5
            kwargs["pager_impl"] = mock_pager
            original_init(self, *args, **kwargs)

        mp.setattr(PagerController, "__init__", custom_init)
        cmd.format_help(ctx, formatter)

    assert len(mock_pager.contents) == 1
    assert "\x1b[" in mock_pager.contents[0]
    assert "Usage: findfmt" in strip_ansi(mock_pager.contents[0])


def test_make_context_parameter_source_tracking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify make_context sets ParameterSource for config < wrapper < env < CLI (#898)."""
    reset_active_config()
    cfg = tmp_path / "c.toml"
    cfg.write_text("hidden = false\nmax_depth = 2\n", encoding="utf-8")
    cmd = typer.main.get_command(app)

    ctx_cfg = cmd.make_context(
        "findfiles",
        ["--config", str(cfg)],
        default_map={"hidden": True, "list_tags": True},
    )
    assert ctx_cfg.params["hidden"] is True
    assert getattr(ctx_cfg.get_parameter_source("hidden"), "name", None) == "DEFAULT"
    assert ctx_cfg.params["list_tags"] is True
    assert getattr(ctx_cfg.get_parameter_source("list_tags"), "name", None) == "DEFAULT"
    assert ctx_cfg.params["max_depth"] == 2
    assert getattr(ctx_cfg.get_parameter_source("max_depth"), "name", None) == "DEFAULT_MAP"

    monkeypatch.setenv("FINDFMT_HIDDEN", "false")
    ctx_env = cmd.make_context(
        "findfiles",
        ["--config", str(cfg)],
        default_map={"hidden": True, "list_tags": True},
    )
    assert ctx_env.params["hidden"] is False
    assert getattr(ctx_env.get_parameter_source("hidden"), "name", None) == "DEFAULT_MAP"
    monkeypatch.delenv("FINDFMT_HIDDEN")

    ctx_cli = cmd.make_context(
        "findfiles",
        ["--config", str(cfg), "--no-hidden", "--no-list-tags"],
        default_map={"hidden": True, "list_tags": True},
    )
    assert ctx_cli.params["hidden"] is False
    assert getattr(ctx_cli.get_parameter_source("hidden"), "name", None) == "COMMANDLINE"
    assert ctx_cli.params["list_tags"] is False
    assert getattr(ctx_cli.get_parameter_source("list_tags"), "name", None) == "COMMANDLINE"
    reset_active_config()


def test_help_color_env_sets_and_restores_force_color(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify _help_color_env sets FORCE_COLOR for rich>=13.8 parity and restores prior state."""
    monkeypatch.setenv("FORCE_COLOR", "prior")
    with _help_color_env(color_on=True):
        assert os.environ["FORCE_COLOR"] == "1"
        assert os.environ["TTY_COMPATIBLE"] == "1"
        assert os.environ["NO_COLOR"] == ""

    assert os.environ["FORCE_COLOR"] == "prior"

    monkeypatch.delenv("FORCE_COLOR", raising=False)
    with _help_color_env(color_on=False):
        assert os.environ["FORCE_COLOR"] == ""
        assert os.environ["TTY_COMPATIBLE"] == "0"
        assert os.environ["NO_COLOR"] == "1"

    assert "FORCE_COLOR" not in os.environ
