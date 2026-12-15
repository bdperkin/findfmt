"""Unit tests for core findfmt Typer CLI flags, filters, and negations."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from typer.testing import CliRunner

from findfmt.cli import (
    app,
    main_findfilefmt,
    main_findfilemime,
    main_findfiles,
    main_findfmt0,
    main_findshebang,
    main_findsummary,
)
from findfmt.cli.summary import parse_tag_arguments

if TYPE_CHECKING:
    import pytest


def test_parse_tag_arguments() -> None:
    assert parse_tag_arguments(None) == frozenset()
    assert parse_tag_arguments([]) == frozenset()
    assert parse_tag_arguments(["python", "yaml"]) == frozenset(["python", "yaml"])
    assert parse_tag_arguments(["python,yaml", "json"]) == frozenset(
        ["python", "yaml", "json"],
    )
    assert parse_tag_arguments(["  PYTHON  ", ",,"]) == frozenset(["python"])


def test_cli_tag_filter(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-t", "python"])
    assert result.exit_code == 0
    assert "src/app.py" in result.stdout.replace("\\", "/")
    assert "README.md" not in result.stdout
    # Case insensitivity
    result_upper = runner.invoke(app, [str(sample_repo), "-t", "PYTHON"])
    assert result_upper.exit_code == 0
    assert "src/app.py" in result_upper.stdout.replace("\\", "/")


def test_cli_exclude_tags(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-t", "python", "-e", "executable"])
    assert result.exit_code == 0
    lines = result.stdout.strip().split("\n")
    assert any("app.py" in line for line in lines)
    assert not any("mytool" in line for line in lines)


def test_cli_all_tags(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [str(sample_repo), "-t", "python,executable", "--all-tags"],
    )
    assert result.exit_code == 0
    lines = result.stdout.strip().split("\n")
    assert any("mytool" in line for line in lines)
    assert not any("app.py" in line for line in lines)


def test_cli_shebang_filter(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "--shebang", "bash"])
    assert result.exit_code == 0
    lines = result.stdout.strip().split("\n")
    assert any("runner.sh" in line for line in lines)
    assert not any("mytool" in line for line in lines)


def test_cli_no_ignore(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "--no-ignore"])
    assert result.exit_code == 0
    assert "debug.log" in result.stdout


def test_cli_hidden(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "--hidden"])
    assert result.exit_code == 0
    assert "settings.yaml" in result.stdout
    result_a = runner.invoke(app, [str(sample_repo), "-a"])
    assert result_a.exit_code == 0
    assert "settings.yaml" in result_a.stdout
    result_all = runner.invoke(app, [str(sample_repo), "--all"])
    assert result_all.exit_code == 0
    assert "settings.yaml" in result_all.stdout
    result_no_all = runner.invoke(app, [str(sample_repo), "--no-all"])
    assert result_no_all.exit_code == 0
    assert "settings.yaml" not in result_no_all.stdout


def test_cli_follow_symlinks(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-l"])
    assert result.exit_code == 0
    result_long = runner.invoke(app, [str(sample_repo), "--follow-links"])
    assert result_long.exit_code == 0


def test_cli_print0(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-t", "python", "-0"])
    assert result.exit_code == 0
    assert "\0" in result.stdout
    assert "\n" not in result.stdout


def test_cli_list_tags(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-t", "python", "--list-tags"])
    assert result.exit_code == 0
    assert "[" in result.stdout
    assert "python" in result.stdout


def test_cli_summary(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-s"])
    assert result.exit_code == 0
    assert "--- findfmt summary ---" in result.stderr
    assert "Matched files:" in result.stderr


def test_cli_absolute(sample_repo: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, [str(sample_repo), "-t", "python", "--absolute"])
    assert result.exit_code == 0
    lines = result.stdout.strip().split("\n")
    for line in lines:
        if line.strip():
            assert Path(line).is_absolute()


def test_cli_summary_no_matches(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    runner = CliRunner()
    result = runner.invoke(app, [str(empty_dir), "-t", "nonexistent_tag", "-s"])
    assert result.exit_code == 0
    assert "Matched files: 0" in result.stderr
    assert "Top tags:" not in result.stderr


def test_cli_flag_negations(sample_repo: Path) -> None:
    runner = CliRunner()
    res = runner.invoke(app, [str(sample_repo), "--no-all-tags", "-t", "python"])
    assert res.exit_code == 0
    assert "src/app.py" in res.stdout.replace("\\", "/")
    res = runner.invoke(app, [str(sample_repo), "--ignore"])
    assert res.exit_code == 0
    assert "build/output.log" not in res.stdout
    res = runner.invoke(app, [str(sample_repo), "--no-hidden"])
    assert res.exit_code == 0
    assert ".config/settings.yaml" not in res.stdout
    assert runner.invoke(app, [str(sample_repo), "--no-follow-symlinks"]).exit_code == 0
    assert runner.invoke(app, [str(sample_repo), "--no-symlinks"]).exit_code == 0
    res = runner.invoke(app, [str(sample_repo), "--no-absolute", "-t", "python"])
    assert res.exit_code == 0
    assert "src/app.py" in res.stdout.replace("\\", "/")
    assert str(sample_repo / "src" / "app.py") not in res.stdout
    res = runner.invoke(app, [str(sample_repo), "--no-print0"])
    assert res.exit_code == 0
    assert "\0" not in res.stdout
    res = runner.invoke(app, [str(sample_repo), "--no-list-tags"])
    assert res.exit_code == 0
    assert "[" not in res.stdout
    res = runner.invoke(app, [str(sample_repo), "--no-summary"])
    assert res.exit_code == 0
    assert "--- findfmt summary ---" not in res.stderr
    assert runner.invoke(app, [str(sample_repo), "--no-exit-status"]).exit_code == 0


def test_posix_double_dash_hyphenated_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    hyphen_dir = tmp_path / "-weird-dir"
    hyphen_dir.mkdir()
    (hyphen_dir / "script.py").write_text("#!/usr/bin/env python\nprint('posix')\n")
    runner = CliRunner()
    res_no_dash = runner.invoke(app, ["-weird-dir"])
    assert res_no_dash.exit_code != 0
    res_dash = runner.invoke(app, ["--", "-weird-dir"])
    assert res_dash.exit_code == 0
    assert "script.py" in res_dash.stdout
    assert main_findfiles(["--", "-weird-dir"]) == 0
    assert main_findfilemime(["--", "-weird-dir"]) == 0
    assert main_findfilefmt(["python", "--", "-weird-dir"]) == 0
    assert main_findfilefmt(["-t", "python", "--", "-weird-dir"]) == 0
    assert main_findfilefmt(["--", "-weird-dir"]) == 0
    assert main_findshebang(["python", "--", "-weird-dir"]) == 0
    assert main_findshebang(["--shebang", "python", "--", "-weird-dir"]) == 0
    assert main_findshebang(["--", "-weird-dir"]) == 0
    assert main_findfmt0(["--", "-weird-dir"]) == 0
    assert main_findsummary(["--", "-weird-dir"]) == 0


def test_cli_default_path() -> None:
    runner = CliRunner()
    with patch("findfmt.cli.runner.find_files", return_value=[]):
        result = runner.invoke(app, [])
        assert result.exit_code == 0
