"""Regression tests for Issue #950 env globs, strict TOML schema, trust guards, and errors (C-17..C-19)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli._config_paths import resolve_path_safe
from findfmt.cli._validation import _validate_file_exists, _validate_from_file, _validate_utf8_file
from findfmt.cli.config_schema import validate_and_convert_config
from findfmt.cli.env_config import _MAX_ENV_LIST_BYTES, load_env_config
from findfmt.cli.file_config import (
    find_config_file,
    get_active_config_sources,
    load_toml_config,
    reset_active_config,
    resolve_and_load_config,
)
from findfmt.cli.main import app


def test_env_list_glob_brackets_and_explicit_errors(capsys: pytest.CaptureFixture[str]) -> None:
    """FINDFMT_PATTERN accepts glob brackets; invalid/oversized lists report explicit errors (C-17)."""
    raw, converted = load_env_config(
        {
            "FINDFMT_PATTERN": "[a-z]*.py",
            "FINDFMT_EXCLUDE_PATTERN": '["[a-z]*.tmp", "*.bak"]',
        },
    )
    assert raw["pattern"] == ["[a-z]*.py"]
    assert converted["pattern"] == ["[a-z]*.py"]
    assert converted["exclude_pattern"] == ["[a-z]*.tmp", "*.bak"]

    raw_single_bracket, converted_single = load_env_config({"FINDFMT_PATTERN": "[a-z]"})
    assert raw_single_bracket["pattern"] == ["[a-z]"]
    assert converted_single["pattern"] == ["[a-z]"]

    with pytest.raises(typer.Exit) as exc_bad_tag:
        load_env_config({"FINDFMT_TAGS": "[broken]"})

    assert exc_bad_tag.value.exit_code == 2
    err_bad_tag = capsys.readouterr().err
    assert "[None]" not in err_bad_tag
    assert "Invalid value for 'FINDFMT_TAGS'" in err_bad_tag

    with pytest.raises(typer.Exit) as exc_unclosed:
        load_env_config({"FINDFMT_TAGS": "[unclosed"})

    assert exc_unclosed.value.exit_code == 2
    err_unclosed = capsys.readouterr().err
    assert "[None]" not in err_unclosed
    assert "invalid TOML list syntax" in err_unclosed

    with pytest.raises(typer.Exit) as exc_huge:
        load_env_config({"FINDFMT_PATTERN": "a" * (_MAX_ENV_LIST_BYTES + 1)})

    assert exc_huge.value.exit_code == 2
    assert "exceeds maximum size" in capsys.readouterr().err


def test_strict_toml_siblings_eager_sort_and_no_toml_findfmt_prefix(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Reject sibling keys in non-pyproject TOML, validate sort eagerly, and block FINDFMT_ in TOML (C-18)."""
    cfg_top = tmp_path / "top_sibling.toml"
    cfg_top.write_text("stray = 1\n[tool.findfmt]\nhidden = true\n", encoding="utf-8")
    with pytest.raises(typer.Exit) as exc_top:
        load_toml_config(cfg_top, is_explicit=True)

    assert exc_top.value.exit_code == 2
    assert "Unknown configuration key 'stray'" in capsys.readouterr().err

    cfg_tool = tmp_path / "tool_sibling.toml"
    cfg_tool.write_text("[tool.findfmt]\nhidden = true\n[tool.other]\nx = 1\n", encoding="utf-8")
    with pytest.raises(typer.Exit) as exc_tool:
        load_toml_config(cfg_tool, is_explicit=True)

    assert exc_tool.value.exit_code == 2
    assert "Unknown configuration key 'tool.other'" in capsys.readouterr().err

    cfg_findfmt = tmp_path / "findfmt_sibling.toml"
    cfg_findfmt.write_text("stray = 1\n[findfmt]\nhidden = true\n", encoding="utf-8")
    with pytest.raises(typer.Exit) as exc_ff:
        load_toml_config(cfg_findfmt, is_explicit=True)

    assert exc_ff.value.exit_code == 2
    assert "Unknown configuration key 'stray'" in capsys.readouterr().err

    # pyproject.toml still ignores sibling sections cleanly
    pyproj = tmp_path / "pyproject.toml"
    pyproj.write_text(
        '[project]\nname = "demo"\n[tool.ruff]\nline-length = 100\n[tool.findfmt]\nsort = "MTIME"\n',
        encoding="utf-8",
    )
    raw = load_toml_config(pyproj, is_explicit=True)
    assert validate_and_convert_config(raw, pyproj)["sort"] == "time"

    # Eager sort validation sanitizes hostile ANSI sequences at config load time
    with pytest.raises(typer.Exit) as exc_sort:
        validate_and_convert_config({"sort": "\x1b[31mboom"}, tmp_path / ".findfmt.toml")

    assert exc_sort.value.exit_code == 2
    err_sort = capsys.readouterr().err
    assert "\x1b" not in err_sort
    assert "Invalid value for 'sort'" in err_sort

    # FINDFMT_ prefix is NOT stripped in TOML files
    with pytest.raises(typer.Exit) as exc_prefix:
        validate_and_convert_config({"FINDFMT_hidden": True}, tmp_path / ".findfmt.toml")

    assert exc_prefix.value.exit_code == 2
    assert "Unknown configuration key 'FINDFMT_hidden'" in capsys.readouterr().err


def test_project_config_blocks_hide_control_chars_downgrade(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Auto-discovered project config cannot downgrade hide_control_chars to false (C-18)."""
    reset_active_config()
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    cfg = repo / ".findfmt.toml"
    cfg.write_text("hide_control_chars = false\n", encoding="utf-8")
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "empty_xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "empty_xdg"))
    _, defaults = resolve_and_load_config(cwd=repo)
    assert "hide_control_chars" not in defaults
    assert "Warning: Ignoring restricted configuration key 'hide_control_chars'" in capsys.readouterr().err

    cfg.write_text("hide_control_chars = true\n", encoding="utf-8")
    _, defaults_on = resolve_and_load_config(cwd=repo)
    assert defaults_on["hide_control_chars"] is True
    assert get_active_config_sources()["hide_control_chars"] == "project config"


def test_path_expansion_empty_rejection_and_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Config paths expand '~', reject empty strings, and label provenance accurately (C-19)."""
    reset_active_config()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))

    # ~ expansion for --config, FINDFMT_CONFIG, gitignore_file, and ignore_files
    home_cfg = home_dir / "my.toml"
    home_cfg.write_text('gitignore_file = "~/global.ign"\nignore_files = ["~/a.ign"]\n', encoding="utf-8")
    cfg_path, is_explicit = find_config_file(explicit_path="~/my.toml")
    assert cfg_path == home_cfg
    assert is_explicit is True

    monkeypatch.setenv("FINDFMT_CONFIG", "~/my.toml")
    env_cfg_path, env_explicit = find_config_file()
    assert env_cfg_path == home_cfg
    assert env_explicit is True
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)

    converted = validate_and_convert_config(load_toml_config(home_cfg, is_explicit=True), home_cfg)
    assert converted["gitignore_file"] == home_dir / "global.ign"
    assert converted["ignore_files"] == [home_dir / "a.ign"]

    # Empty/whitespace paths rejected with exit code 2
    for bad_data in ({"gitignore_file": "   "}, {"ignore_files": ["  "]}):
        with pytest.raises(typer.Exit) as exc_empty:
            validate_and_convert_config(bad_data, home_cfg)

        assert exc_empty.value.exit_code == 2
        assert "expected non-empty path" in capsys.readouterr().err

    # Provenance label for standalone user config vs explicit config
    xdg = tmp_path / "xdg"
    user_cfg = xdg / "findfmt" / "config.toml"
    user_cfg.parent.mkdir(parents=True)
    user_cfg.write_text("hidden = true\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.setenv("APPDATA", str(xdg))
    empty_repo = tmp_path / "no_proj_repo"
    (empty_repo / ".git").mkdir(parents=True)
    resolve_and_load_config(cwd=empty_repo)
    assert get_active_config_sources()["hidden"] == "user config"

    # resolve_path_safe OSError fallback
    with patch.object(Path, "resolve", side_effect=OSError("cannot resolve")):
        assert resolve_path_safe(Path("~/fallback")) == home_dir / "fallback"


def test_sanitized_localized_config_and_validation_diagnostics(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Validation and config diagnostics sanitize terminal escapes and standardize Error prefixes (C-19)."""
    home_cfg = tmp_path / "my.toml"
    home_cfg.write_text("hidden = false\n", encoding="utf-8")

    # No redundant '(str)' suffix in unsupported format error
    with pytest.raises(typer.Exit) as exc_fmt:
        validate_and_convert_config({"format": "bogus"}, home_cfg)

    assert exc_fmt.value.exit_code == 2
    err_fmt = capsys.readouterr().err
    assert "unsupported format 'bogus'." in err_fmt
    assert "(str)" not in err_fmt

    # Sanitized localized validation errors in _validation.py and file_config.py
    with pytest.raises(typer.Exit):
        _validate_file_exists(tmp_path / "\x1b[31mmissing", "Gitignore file")

    assert "\x1b" not in capsys.readouterr().err

    bad_utf8 = tmp_path / "bad_intro.html"
    bad_utf8.write_bytes(b"\xff\xfe")
    with pytest.raises(typer.Exit):
        _validate_utf8_file(bad_utf8, "Intro file")

    err_utf8 = capsys.readouterr().err
    assert err_utf8.startswith("Error: Cannot read ")

    ansi_probe = tmp_path / "bad_\x1b[31m.html"
    with (
        patch.object(Path, "is_file", return_value=True),
        patch.object(Path, "read_text", side_effect=OSError("\x1b[31mboom")),
        pytest.raises(typer.Exit),
    ):
        _validate_utf8_file(ansi_probe, "Intro file")

    err_ansi = capsys.readouterr().err
    assert err_ansi.startswith("Error: Cannot read ")
    assert "\x1b" not in err_ansi

    with pytest.raises(typer.Exit):
        _validate_from_file(str(tmp_path / "\x1b[31mmissing_list.txt"))

    assert "\x1b" not in capsys.readouterr().err

    with (
        patch("findfmt.cli.file_config.read_bounded_toml_bytes", side_effect=OSError("disk fail")),
        pytest.raises(typer.Exit) as exc_read,
    ):
        load_toml_config(home_cfg, is_explicit=True)

    assert exc_read.value.exit_code == 2
    assert "Error: Reading configuration file" in capsys.readouterr().err

    runner = CliRunner()
    res_empty_cfg = runner.invoke(app, ["--config", "", "--show-config"])
    assert res_empty_cfg.exit_code == 2
    assert "Error: Configuration file path cannot be empty." in res_empty_cfg.stderr
