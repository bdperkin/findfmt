"""Unit tests for configuration loading, formatting, and CLI integration."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli import (
    app,
    format_config_dump,
    generate_config_callback,
    generate_reference_config,
    generate_sample_config,
    get_active_config_data,
    get_active_config_path,
    get_diagnostics,
    main_findfiles,
    resolve_and_load_config,
    show_config_callback,
    validate_and_convert_config,
)
from findfmt.cli.config_schema import CANONICAL_CONFIG_KEYS
from findfmt.cli.config_template import _format_toml_value
from findfmt.cli.file_config import reset_active_config
from findfmt.formatters import OutputFormat


@pytest.fixture(autouse=True)
def _cleanup_config_state():
    """Ensure active configuration state is clean before and after each test."""
    reset_active_config()
    yield
    reset_active_config()


def test_resolve_and_load_config_none():
    path, defaults = resolve_and_load_config(no_config=True)
    assert path is None
    assert defaults == {}
    assert get_active_config_path() is None
    assert get_active_config_data() == {}


def test_resolve_and_load_config_pyproject_without_section(tmp_path: Path):
    pyproj = tmp_path / "pyproject.toml"
    pyproj.write_text("[project]\nname = 'test'\n")
    path, defaults = resolve_and_load_config(cwd=tmp_path)
    assert path is None
    assert defaults == {}


def test_resolve_and_load_config_empty_standalone(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text("# empty file\n")
    path, defaults = resolve_and_load_config(explicit_path=cfg)
    assert path == cfg
    assert defaults == {}
    assert get_active_config_path() == cfg
    assert get_active_config_data() == {}


def test_resolve_and_load_config_active_state(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text("format = 'tree'\nhidden = true\n")
    path, defaults = resolve_and_load_config(explicit_path=cfg)
    assert path == cfg
    assert defaults["output_format"] == OutputFormat.TREE
    assert defaults["hidden"] is True
    assert get_active_config_path() == cfg
    assert get_active_config_data() == {"format": "tree", "hidden": True}


def test_format_config_dump_none():
    out = format_config_dump(None, {})
    assert "Active configuration:" in out
    assert "using built-in defaults" in out


def test_format_config_dump_with_path_no_data(tmp_path: Path):
    out = format_config_dump(tmp_path / "c.toml", {})
    assert "Active configuration:" in out
    assert "using built-in defaults" in out


def test_format_config_dump_with_settings(tmp_path: Path):
    data = {
        "color": "always",
        "format": "table",
        "hidden": True,
        "max_depth": 3,
        "tags": ["python", "shell"],
    }
    out = format_config_dump(tmp_path / "config.toml", data)
    assert f"Active configuration: {tmp_path / 'config.toml'}" in out
    assert "[tool.findfmt]" in out
    assert 'color = "always"' in out
    assert 'format = "table"' in out
    assert "hidden = true" in out
    assert "max_depth = 3" in out
    assert 'tags = ["python", "shell"]' in out


def test_format_toml_value():
    val_true: bool = True
    val_false: bool = False
    assert _format_toml_value(val_true) == "true"
    assert _format_toml_value(val_false) == "false"
    assert _format_toml_value(42) == "42"
    assert _format_toml_value(3.14) == "3.14"
    assert _format_toml_value("hello") == '"hello"'
    assert _format_toml_value(["a", "b"]) == '["a", "b"]'
    assert _format_toml_value([1, 2]) == "[1, 2]"


def test_cli_show_config_no_file():
    runner = CliRunner()
    res = runner.invoke(app, ["--no-config", "--show-config"])
    assert res.exit_code == 0
    assert "Active configuration: (none)" in res.stdout


def test_cli_show_config_with_file(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text("format = 'json'\nhidden = true\n")

    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), "--show-config"])
    assert res.exit_code == 0
    assert f"Active configuration: {cfg}" in res.stdout
    assert 'format = "json"' in res.stdout
    assert "hidden = true" in res.stdout


def test_cli_config_precedence_and_override(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text("format = 'table'\ntable_style = 'grid'\n")

    test_file = tmp_path / "main.py"
    test_file.write_text("print('hello')\n")

    runner = CliRunner()
    res_default = runner.invoke(app, ["--config", str(cfg), str(tmp_path)])
    assert res_default.exit_code == 0

    res_override = runner.invoke(app, ["--config", str(cfg), "-f", "json", str(tmp_path)])
    assert res_override.exit_code == 0
    assert '"path":' in res_override.stdout


def test_cli_no_config_suppression(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text("format = 'json'\n")

    test_file = tmp_path / "main.py"
    test_file.write_text("print('hello')\n")

    runner = CliRunner()
    with patch.dict(os.environ, {"FINDFMT_CONFIG": str(cfg)}):
        res_with = runner.invoke(app, [str(tmp_path)])
        assert res_with.exit_code == 0
        assert '"path":' in res_with.stdout

        res_suppressed = runner.invoke(app, ["--no-config", str(tmp_path)])
        assert res_suppressed.exit_code == 0
        assert '"path":' not in res_suppressed.stdout


def test_cli_diagnostics_shows_active_config(tmp_path: Path):
    cfg = tmp_path / "diag_config.toml"
    cfg.write_text("format = 'json'\n")

    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), "--diagnostics"])
    assert res.exit_code == 0
    assert f"Configuration: {cfg}" in res.stdout


def test_cli_diagnostics_shows_none_when_no_config():
    runner = CliRunner()
    res = runner.invoke(app, ["--no-config", "--diagnostics"])
    assert res.exit_code == 0
    assert "Configuration: none" in res.stdout


def test_cli_missing_explicit_config_error(tmp_path: Path):
    nonexistent = tmp_path / "custom.toml"
    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(nonexistent)])
    assert res.exit_code == 2
    assert f"Error: Configuration file '{nonexistent}' not found." in res.stderr


def test_cli_invalid_toml_error(tmp_path: Path):
    bad = tmp_path / "bad.toml"
    bad.write_text("invalid = = =")

    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(bad)])
    assert res.exit_code == 2
    assert "Error: Invalid TOML in configuration file" in res.stderr


def test_cli_unknown_key_error(tmp_path: Path):
    bad = tmp_path / "unknown.toml"
    bad.write_text("unknown_setting = 123\n")

    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(bad)])
    assert res.exit_code == 2
    assert "Error: Unknown configuration key 'unknown_setting'" in res.stderr


def test_show_config_callback_direct():
    show_config_callback(value=False)

    with pytest.raises(typer.Exit) as exc:
        show_config_callback(ctx=True)

    assert exc.value.exit_code == 0

    cmd = typer.main.get_command(app)
    ctx = typer.Context(cmd)
    ctx.meta["findfmt_config_path"] = Path("/test.toml")
    ctx.meta["findfmt_config_data"] = {"format": "table"}

    with pytest.raises(typer.Exit) as exc2:
        show_config_callback(ctx=ctx, value=True)

    assert exc2.value.exit_code == 0


def test_cli_help_displays_despite_missing_config():
    runner = CliRunner()
    res = runner.invoke(app, ["--config", "/nonexistent/config.toml", "--help"])
    assert res.exit_code == 0
    assert "Usage:" in res.stdout


def test_cli_help_all_displays_despite_invalid_config(tmp_path: Path):
    bad = tmp_path / "bad.toml"
    bad.write_text("invalid syntax = = =")
    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(bad), "--help-all"])
    assert res.exit_code == 0
    assert "Comprehensive CLI Reference" in res.stdout


def test_get_diagnostics_with_context_meta_config():
    p = Path("/custom/meta_config.toml")
    cmd = typer.main.get_command(app)
    ctx = typer.Context(cmd)
    ctx.meta["findfmt_config_path"] = p

    diag = get_diagnostics(ctx=ctx)
    assert f"Configuration: {p}" in diag


def test_cli_config_file_csv_safe(tmp_path: Path):
    cfg = tmp_path / "findfmt.toml"
    cfg.write_text("csv_safe = true\nformat = 'csv'\n", encoding="utf-8")
    (tmp_path / "=evil.csv").write_text("payload", encoding="utf-8")

    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), str(tmp_path)])
    assert res.exit_code == 0
    assert "'=evil.csv" in res.stdout


def test_cli_config_file_exit_status(tmp_path: Path):
    cfg = tmp_path / "findfmt.toml"
    cfg.write_text("exit_status = true\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), str(tmp_path), "-t", "nonexistent-tag"])
    assert res.exit_code == 1


def test_wrapper_defaults_override_config_and_yield_to_env_and_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """findfiles keeps hidden=true over config file, while env and --no-hidden override (#898)."""
    cfg = tmp_path / "c.toml"
    cfg.write_text("hidden = false\n", encoding="utf-8")
    (tmp_path / "visible.txt").write_text("ok\n", encoding="utf-8")
    (tmp_path / ".hid").write_text("secret\n", encoding="utf-8")

    assert main_findfiles(["--config", str(cfg), str(tmp_path)]) == 0
    assert ".hid" in capsys.readouterr().out
    assert main_findfiles(["--config", str(cfg), "--show-config"]) == 0
    assert "hidden = true  # default" in capsys.readouterr().out

    monkeypatch.setenv("FINDFMT_HIDDEN", "false")
    assert main_findfiles(["--config", str(cfg), str(tmp_path)]) == 0
    assert ".hid" not in capsys.readouterr().out
    assert main_findfiles(["--config", str(cfg), "--show-config"]) == 0
    assert "hidden = false  # env" in capsys.readouterr().out

    monkeypatch.delenv("FINDFMT_HIDDEN")
    assert main_findfiles(["--config", str(cfg), "--no-hidden", str(tmp_path)]) == 0
    assert ".hid" not in capsys.readouterr().out
    assert main_findfiles(["--config", str(cfg), "--no-hidden", "--show-config"]) == 0
    assert "hidden = false  # cli" in capsys.readouterr().out


def test_sample_and_reference_config_templates(tmp_path: Path) -> None:
    """Sample and reference TOML templates match examples/ and validate cleanly (#310)."""
    repo_root = Path(__file__).resolve().parents[3]
    sample_text = generate_sample_config()
    ref_text = generate_reference_config()
    assert (repo_root / "examples" / "config.toml").read_text(encoding="utf-8") == sample_text
    assert (repo_root / "examples" / "config.reference.toml").read_text(
        encoding="utf-8",
    ) == ref_text

    sample_data = tomllib.loads(sample_text)["tool"]["findfmt"]
    sample_defaults = validate_and_convert_config(sample_data, Path("examples/config.toml"))
    assert sample_defaults["output_format"] == OutputFormat.TABLE
    assert sample_defaults["table_style"] == "rounded"
    assert sample_defaults["hyperlink"] is True
    assert sample_defaults["summary"] is True

    ref_data = tomllib.loads(ref_text)["tool"]["findfmt"]
    validate_and_convert_config(ref_data, Path("examples/config.reference.toml"))

    uncommented = "\n".join(
        line[2:] if line.startswith("# ") and " = " in line else line for line in ref_text.splitlines()
    )
    full_ref_data = tomllib.loads(uncommented)["tool"]["findfmt"]
    assert set(full_ref_data) == set(CANONICAL_CONFIG_KEYS)
    validate_and_convert_config(full_ref_data, Path("examples/config.reference.toml"))

    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["--config", str(repo_root / "examples" / "config.toml"), str(tmp_path)],
    )
    assert res.exit_code == 0


def test_generate_config_cli_and_callback() -> None:
    """--generate-config and generate_config_callback output reference TOML (#310)."""
    generate_config_callback(value=False)
    with pytest.raises(typer.Exit) as exc:
        generate_config_callback(ctx=True)

    assert exc.value.exit_code == 0

    runner = CliRunner()
    res = runner.invoke(app, ["--config", "/nonexistent/config.toml", "--generate-config"])
    assert res.exit_code == 0
    assert res.stdout == generate_reference_config()
