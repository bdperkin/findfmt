"""Regression tests for Issue #949 CLI entry points, signals, and delivery (C-08, C-09, C-10, C-12)."""

from __future__ import annotations

import errno
import io
import sys
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO
from unittest.mock import patch

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli import entrypoints
from findfmt.cli._runner_formatting import FormatterRenderOptions, prepare_output_sink
from findfmt.cli.diagnostics import get_diagnostics
from findfmt.cli.help import get_help_all
from findfmt.cli.main import app
from findfmt.cli.runner import _deliver_output, execute_findfmt
from findfmt.cli.terminal import PagerController
from findfmt.formatters.base import Formatter, OutputFormat
from findfmt.models import FileInfo
from tests.unit.conftest import REPO_ROOT

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


class _BrokenPipeWriter:
    """Stream double that raises BrokenPipeError on write."""

    def write(self, _text: str) -> int:
        raise BrokenPipeError

    def flush(self) -> None:
        return None


@pytest.mark.parametrize(
    "entry_fn",
    [
        entrypoints.main,
        entrypoints.main_findfiles,
        entrypoints.main_findfilemime,
        entrypoints.main_findfilefmt,
        entrypoints.main_findshebang,
        entrypoints.main_findfmt0,
        entrypoints.main_findsummary,
    ],
)
def test_all_entrypoints_version_broken_pipe_exits_zero(
    entry_fn: Callable[[list[str] | None], int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All 7 entry points handle BrokenPipeError on --version without leaking typer.Exit (C-08)."""
    monkeypatch.setattr(sys, "stdout", _BrokenPipeWriter())
    assert entry_fn(["--version"]) == 0


def test_pyproject_findfmt_script_uses_cli_main() -> None:
    """pyproject.toml binds the primary findfmt script to findfmt.cli:main for parity (C-08)."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["scripts"]["findfmt"] == "findfmt.cli:main"


@pytest.mark.parametrize(
    ("entry_fn", "expected_prog"),
    [
        (entrypoints.main, "findfmt"),
        (entrypoints.main_findfiles, "findfiles"),
        (entrypoints.main_findfilemime, "findfilemime"),
        (entrypoints.main_findfilefmt, "findfilefmt"),
        (entrypoints.main_findshebang, "findshebang"),
        (entrypoints.main_findfmt0, "findfmt0"),
        (entrypoints.main_findsummary, "findsummary"),
    ],
)
def test_wrapper_help_all_displays_active_command_name(
    entry_fn: Callable[[list[str] | None], int],
    expected_prog: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--help-all displays the active wrapper command name in its Usage line (C-09)."""
    assert f"Usage: {expected_prog} [OPTIONS] [paths]..." in get_help_all(prog_name=expected_prog)
    assert entry_fn(["--help-all", "--no-pager"]) == 0
    out = capsys.readouterr().out
    assert f"Usage: {expected_prog} [OPTIONS] [paths]..." in out


def test_broken_config_does_not_block_known_tags_or_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--known-tags and --diagnostics still succeed when an auto-discovered config is invalid (C-09)."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    bad_cfg = repo / ".findfmt.toml"
    bad_cfg.write_text("hidden = [unclosed\n", encoding="utf-8")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)

    runner = CliRunner()
    res_tags = runner.invoke(app, ["--known-tags", "--no-pager"])
    assert res_tags.exit_code == 0
    assert "python\n" in res_tags.stdout

    res_diag = runner.invoke(app, ["--diagnostics", "--no-pager"])
    assert res_diag.exit_code == 0
    assert "Backend:" in res_diag.stdout
    assert "(invalid)" in res_diag.stdout
    assert str(bad_cfg.resolve()) in res_diag.stdout

    # Direct get_diagnostics coverage when config_error=True and no config path was discovered
    fake_ctx: Any = type("Ctx", (), {"meta": {"findfmt_config_path": None, "findfmt_config_error": True}})()
    assert "Configuration: invalid\n" in get_diagnostics(ctx=fake_ctx)


def test_diagnostics_reports_failed_user_config_and_invalid_env_accurately(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--diagnostics reports the failing user config layer, never a valid project config (C-09)."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    valid_project = repo / ".findfmt.toml"
    valid_project.write_text("hidden = true\n", encoding="utf-8")
    user_cfg = tmp_path / "findfmt" / "config.toml"
    user_cfg.parent.mkdir(parents=True)
    user_cfg.write_text("hidden = [broken\n", encoding="utf-8")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)

    runner = CliRunner()
    res_user = runner.invoke(app, ["--diagnostics", "--no-pager"])
    assert res_user.exit_code == 0
    assert f"Configuration: {user_cfg} (invalid)\n" in res_user.stdout
    assert str(valid_project) not in res_user.stdout

    # Valid user + project config with invalid FINDFMT_* env var reports generic 'invalid'
    user_cfg.write_text("hidden = false\n", encoding="utf-8")
    monkeypatch.setenv("FINDFMT_MAX_DEPTH", "not-an-int")
    res_env = runner.invoke(app, ["--diagnostics", "--no-pager"])
    assert res_env.exit_code == 0
    assert "Configuration: invalid\n" in res_env.stdout
    assert str(valid_project) not in res_env.stdout


class _FailingStreamFormatter(Formatter):
    """Formatter stub raising a configurable exception during stream()."""

    def __init__(self, exc: BaseException) -> None:
        super().__init__(absolute=False)
        self._exc = exc

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        _ = list(files)
        return ""

    @override
    def stream(self, files: Iterable[FileInfo], stream: TextIO) -> None:
        _ = list(files)
        stream.write("buffered-before-failure\n")
        raise self._exc


def test_deliver_output_contains_oserror_and_cleans_staging_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Non-BrokenPipe OSError during streaming exits 1 with sanitized error and cleans staging (C-10)."""
    err_with_file = OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "out.txt"))
    out_buf = io.StringIO()
    with pytest.raises(typer.Exit) as exc_named:
        _deliver_output(
            _FailingStreamFormatter(err_with_file),
            [],
            PagerController(pager=False, stream=out_buf),
            out_buf,
            pager=False,
            custom_controller=False,
        )

    assert exc_named.value.exit_code == 1
    assert "No space left on device" in capsys.readouterr().err

    err_plain = OSError(errno.EIO, "Input/output error")
    with pytest.raises(typer.Exit) as exc_plain:
        _deliver_output(
            _FailingStreamFormatter(err_plain),
            [],
            PagerController(pager=False, stream=out_buf),
            out_buf,
            pager=False,
            custom_controller=False,
        )

    assert exc_plain.value.exit_code == 1
    assert "Input/output error" in capsys.readouterr().err

    # End-to-end via execute_findfmt with --output verifies staging file cleanup on stream OSError
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    target = tmp_path / "dest.txt"
    with (
        patch("findfmt.cli.runner.get_formatter", return_value=_FailingStreamFormatter(err_plain)),
        pytest.raises(typer.Exit) as exc_e2e,
    ):
        execute_findfmt(
            paths=[tmp_path],
            tags=None,
            exclude_tags=None,
            all_tags=False,
            shebang=None,
            no_ignore=True,
            hidden=False,
            follow_symlinks=False,
            output_format=OutputFormat.TEXT,
            output=target,
            print0=False,
            list_tags=False,
            summary=False,
            pager=False,
        )

    assert exc_e2e.value.exit_code == 1
    assert not target.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_deliver_output_flushes_unpaged_buffer_on_sigint_system_exit() -> None:
    """SystemExit(130) flushes buffered unpaged lines while non-130 SystemExit discards them (C-10)."""
    sigint_buf = io.StringIO()
    sigint_ctrl = PagerController(pager=True, stream=sigint_buf, term_height=20)
    with pytest.raises(SystemExit) as exc_sigint:
        _deliver_output(
            _FailingStreamFormatter(SystemExit(130)),
            [],
            sigint_ctrl,
            sigint_buf,
            pager=True,
            custom_controller=True,
        )

    assert exc_sigint.value.code == 130
    assert "buffered-before-failure\n" in sigint_buf.getvalue()

    other_buf = io.StringIO()
    other_ctrl = PagerController(pager=True, stream=other_buf, term_height=20)
    with pytest.raises(SystemExit) as exc_other:
        _deliver_output(
            _FailingStreamFormatter(SystemExit(2)),
            [],
            other_ctrl,
            other_buf,
            pager=True,
            custom_controller=True,
        )

    assert exc_other.value.code == 2
    assert other_buf.getvalue() == ""


def test_cp437_and_no_color_pager_preserve_machine_readable_formats(tmp_path: Path) -> None:
    """CP437 skips UTF-8 machine-readable formats and NO_COLOR pager keeps CSV ESC bytes raw (C-12)."""
    for fmt_kind, expect_cp437 in (
        (OutputFormat.JSON, False),
        (OutputFormat.XML, False),
        (OutputFormat.YAML, False),
        (OutputFormat.TEXT, True),
        (OutputFormat.TREE, True),
    ):
        opts = FormatterRenderOptions(
            effective_format=fmt_kind,
            no_indent=False,
            ansi_lines=False,
            cp437=True,
            table_style=None,
            color=None,
            html=None,
            title=None,
            intro=None,
            outro=None,
            no_links=False,
        )
        buf = io.StringIO()
        with patch("findfmt.cli._runner_formatting._reconfigure_cp437") as mock_cp437:
            sink = prepare_output_sink(buf, None, buf, opts=opts)
            sink.close()

        assert mock_cp437.called is expect_cp437

    esc_file = FileInfo(
        path=tmp_path / "\x1b[31mred.py",
        relative_path=Path("\x1b[31mred.py"),
        tags=frozenset({"python"}),
    )
    csv_buf = io.StringIO()
    pager_ctrl = PagerController(pager=True, stream=csv_buf, term_height=20, force_color=False)
    execute_findfmt(
        paths=[tmp_path],
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=True,
        hidden=False,
        follow_symlinks=False,
        output_format=OutputFormat.CSV,
        print0=False,
        list_tags=False,
        summary=False,
        find_files_func=lambda _cfg: [esc_file],
        pager=True,
        stream=csv_buf,
        pager_controller=pager_ctrl,
        color=False,
    )
    assert "\x1b[31mred.py" in csv_buf.getvalue()
