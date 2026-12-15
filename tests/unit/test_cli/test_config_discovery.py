"""Unit tests for configuration file pre-scanning and path discovery precedence."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
import typer

from findfmt.cli import find_config_file
from findfmt.cli.file_config import extract_config_args, reset_active_config

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _cleanup_config_state() -> Iterator[None]:
    """Ensure active configuration state is clean before and after each test."""
    reset_active_config()
    yield
    reset_active_config()


# -----------------------------------------------------------------------------
# 1. extract_config_args tests
# -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ([], (None, False, False)),
        (["--no-config", "--show-config", "src"], (None, True, True)),
        (
            ["--config", "/path/to/cfg.toml", "-t", "python"],
            ("/path/to/cfg.toml", False, False),
        ),
        (
            ["--config=/path/to/cfg.toml", "-t", "python"],
            ("/path/to/cfg.toml", False, False),
        ),
        (["--config"], (None, False, False)),
        (
            ["--", "--config", "/path/to/cfg.toml", "--no-config", "--show-config"],
            (None, False, False),
        ),
    ],
)
def test_extract_config_args(
    args: list[str],
    expected: tuple[str | None, bool, bool],
) -> None:
    assert extract_config_args(args) == expected


# -----------------------------------------------------------------------------
# 2. find_config_file precedence tests
# -----------------------------------------------------------------------------


def test_find_config_file_no_config_flag() -> None:
    path, is_explicit = find_config_file(
        explicit_path="/some/path.toml",
        no_config=True,
    )
    assert path is None
    assert is_explicit is False


def test_find_config_file_explicit_path() -> None:
    path, is_explicit = find_config_file(explicit_path="myconfig.toml")
    assert path == Path("myconfig.toml")
    assert is_explicit is True


def test_find_config_file_explicit_empty_string() -> None:
    with pytest.raises(typer.Exit) as exc_info:
        find_config_file(explicit_path="")

    assert exc_info.value.exit_code == 2


def test_find_config_file_env_var(tmp_path: Path) -> None:
    cfg_file = tmp_path / "env_config.toml"
    cfg_file.write_text("format = 'json'\n")
    with patch.dict(os.environ, {"FINDFMT_CONFIG": str(cfg_file)}):
        path, is_explicit = find_config_file()
        assert path == cfg_file
        assert is_explicit is True


def test_find_config_file_env_var_empty_string() -> None:
    with patch.dict(os.environ, {"FINDFMT_CONFIG": ""}):
        path, is_explicit = find_config_file()
        assert path is None
        assert is_explicit is False


def test_find_config_file_explicit_overrides_env_var(tmp_path: Path) -> None:
    env_cfg = tmp_path / "env.toml"
    cli_cfg = tmp_path / "cli.toml"
    with patch.dict(os.environ, {"FINDFMT_CONFIG": str(env_cfg)}):
        path, is_explicit = find_config_file(explicit_path=cli_cfg)
        assert path == cli_cfg
        assert is_explicit is True


def test_find_config_file_xdg_env_var(tmp_path: Path) -> None:
    xdg_dir = tmp_path / "xdg"
    cfg_file = xdg_dir / "findfmt" / "config.toml"
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text("format = 'table'\n")
    with (
        patch("platform.system", return_value="Linux"),
        patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg_dir), "FINDFMT_CONFIG": ""}),
    ):
        path, is_explicit = find_config_file(no_config=False)
        assert path is None
        assert is_explicit is False

    with (
        patch("platform.system", return_value="Linux"),
        patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg_dir)}),
    ):
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file()
        assert path == cfg_file
        assert is_explicit is False


def test_find_config_file_windows_appdata(tmp_path: Path) -> None:
    appdata_dir = tmp_path / "AppData" / "Roaming"
    cfg_file = appdata_dir / "findfmt" / "config.toml"
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text("format = 'json'\n")
    with (
        patch("platform.system", return_value="Windows"),
        patch.dict(os.environ, {"APPDATA": str(appdata_dir)}, clear=False),
    ):
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file(cwd=tmp_path / "empty")
        assert path == cfg_file
        assert is_explicit is False


def test_find_config_file_windows_appdata_fallback(tmp_path: Path) -> None:
    home_dir = tmp_path / "home"
    cfg_file = home_dir / "AppData" / "Roaming" / "findfmt" / "config.toml"
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text("format = 'json'\n")
    with (
        patch("platform.system", return_value="Windows"),
        patch("pathlib.Path.home", return_value=home_dir),
        patch.dict(os.environ, {}, clear=False),
    ):
        os.environ.pop("APPDATA", None)
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file(cwd=tmp_path / "empty")
        assert path == cfg_file
        assert is_explicit is False


def test_find_config_file_posix_home_fallback(tmp_path: Path) -> None:
    home_dir = tmp_path / "home"
    cfg_file = home_dir / ".config" / "findfmt" / "config.toml"
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text("format = 'json'\n")
    with (
        patch("platform.system", return_value="Linux"),
        patch("pathlib.Path.home", return_value=home_dir),
        patch.dict(os.environ, {}, clear=False),
    ):
        os.environ.pop("XDG_CONFIG_HOME", None)
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file(cwd=tmp_path / "empty")
        assert path == cfg_file
        assert is_explicit is False


def test_find_config_file_pyproject_fallback(tmp_path: Path) -> None:
    work_dir = tmp_path / "project"
    work_dir.mkdir()
    pyproject = work_dir / "pyproject.toml"
    pyproject.write_text("[tool.findfmt]\nformat = 'json'\n")
    with (
        patch("platform.system", return_value="Linux"),
        patch.dict(
            os.environ,
            {"XDG_CONFIG_HOME": str(tmp_path / "nonexistent")},
            clear=False,
        ),
    ):
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file(cwd=work_dir)
        assert path == pyproject
        assert is_explicit is False


def test_find_config_file_not_found(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with (
        patch("platform.system", return_value="Linux"),
        patch.dict(
            os.environ,
            {"XDG_CONFIG_HOME": str(tmp_path / "nonexistent")},
            clear=False,
        ),
    ):
        os.environ.pop("FINDFMT_CONFIG", None)
        path, is_explicit = find_config_file(cwd=empty_dir)
        assert path is None
        assert is_explicit is False
