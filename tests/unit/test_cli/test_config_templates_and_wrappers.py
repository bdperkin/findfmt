"""Unit tests for config-driven CLI options, wrapper precedence, and TOML templates."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli import (
    app,
    generate_config_callback,
    generate_reference_config,
    generate_sample_config,
    main_findfiles,
    validate_and_convert_config,
)
from findfmt.cli.config_schema import CANONICAL_CONFIG_KEYS
from findfmt.cli.file_config import reset_active_config
from findfmt.formatters import OutputFormat

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _cleanup_config_state() -> Iterator[None]:
    """Ensure active configuration state is clean before and after each test."""
    reset_active_config()
    yield
    reset_active_config()


def test_cli_config_file_csv_safe(tmp_path: Path) -> None:
    cfg = tmp_path / "findfmt.toml"
    cfg.write_text("csv_safe = true\nformat = 'csv'\n", encoding="utf-8")
    (tmp_path / "=evil.csv").write_text("payload", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), str(tmp_path)])
    assert res.exit_code == 0
    assert "'=evil.csv" in res.stdout


def test_cli_config_file_exit_status(tmp_path: Path) -> None:
    cfg = tmp_path / "findfmt.toml"
    cfg.write_text("exit_status = true\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["--config", str(cfg), str(tmp_path), "-t", "nonexistent-tag"],
    )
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
    assert (repo_root / "examples" / "config.toml").read_text(
        encoding="utf-8",
    ) == sample_text
    assert (repo_root / "examples" / "config.reference.toml").read_text(
        encoding="utf-8",
    ) == ref_text
    sample_data = tomllib.loads(sample_text)["tool"]["findfmt"]
    sample_defaults = validate_and_convert_config(
        sample_data,
        Path("examples/config.toml"),
    )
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
    res = runner.invoke(
        app,
        ["--config", "/nonexistent/config.toml", "--generate-config"],
    )
    assert res.exit_code == 0
    assert res.stdout == generate_reference_config()
