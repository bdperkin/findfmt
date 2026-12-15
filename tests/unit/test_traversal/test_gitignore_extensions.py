"""Unit tests for ignore engine extensions (global gitignore and --gitignore-file)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

from findfmt.traversal import (
    PathSpecMatcher,
    load_custom_gitignore_spec,
    load_global_gitignore_spec,
)
from findfmt.traversal.boundaries import resolve_active_specs
from findfmt.traversal.ignore import find_global_gitignore_path, load_ancestor_specs

if TYPE_CHECKING:
    import pytest


def test_find_global_gitignore_path_git_config_success(tmp_path: Path) -> None:
    """Verify detection when core.excludesFile is set and the file exists."""
    global_file = tmp_path / "global_ignore"
    global_file.write_text("*.log\n", encoding="utf-8")
    mock_proc = MagicMock(returncode=0, stdout=f"{global_file}\n")
    with (
        patch("shutil.which", return_value="/usr/bin/git"),
        patch("subprocess.run", return_value=mock_proc),
    ):
        assert find_global_gitignore_path() == global_file


def test_find_global_gitignore_path_git_config_missing_file() -> None:
    """Verify returns None when core.excludesFile is set but the file does not exist."""
    missing_file = "/path/to/nonexistent/ignore_file_12345"
    mock_proc = MagicMock(returncode=0, stdout=missing_file)
    with (
        patch("shutil.which", return_value="/usr/bin/git"),
        patch("subprocess.run", return_value=mock_proc),
    ):
        assert find_global_gitignore_path() is None


def test_find_global_gitignore_path_git_config_empty_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify fallback to standard paths when git returns empty stdout."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    xdg_file = tmp_path / ".config" / "git" / "ignore"
    xdg_file.parent.mkdir(parents=True)
    xdg_file.write_text("*.swp\n", encoding="utf-8")
    mock_proc = MagicMock(returncode=0, stdout="   \n")
    with (
        patch("shutil.which", return_value="/usr/bin/git"),
        patch("subprocess.run", return_value=mock_proc),
        patch.object(Path, "home", return_value=tmp_path),
    ):
        assert find_global_gitignore_path() == xdg_file


def test_find_global_gitignore_path_git_error_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify fallback to standard paths when git command fails or raises."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    xdg_file = tmp_path / ".config" / "git" / "ignore"
    xdg_file.parent.mkdir(parents=True)
    xdg_file.write_text("*.bak\n", encoding="utf-8")
    with (
        patch("shutil.which", return_value="/usr/bin/git"),
        patch("subprocess.run", side_effect=subprocess.SubprocessError("git error")),
        patch.object(Path, "home", return_value=tmp_path),
    ):
        assert find_global_gitignore_path() == xdg_file


def test_find_global_gitignore_path_xdg_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify discovery when XDG_CONFIG_HOME is set and git is not available."""
    xdg_dir = tmp_path / "custom_xdg"
    xdg_file = xdg_dir / "git" / "ignore"
    xdg_file.parent.mkdir(parents=True)
    xdg_file.write_text("*.tmp\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    with patch("shutil.which", return_value=None):
        assert find_global_gitignore_path() == xdg_file


def test_find_global_gitignore_path_xdg_env_missing_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify returns None when XDG_CONFIG_HOME is set and git/ignore does not exist."""
    xdg_dir = tmp_path / "empty_xdg"
    xdg_dir.mkdir()
    legacy_file = tmp_path / ".gitignore"
    legacy_file.write_text("*.bak\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    with (
        patch("shutil.which", return_value=None),
        patch.object(Path, "home", return_value=tmp_path),
    ):
        assert find_global_gitignore_path() is None


def test_find_global_gitignore_path_home_missing_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify returns None when XDG_CONFIG_HOME is unset and ~/.config/git/ignore is missing."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    with (
        patch("shutil.which", return_value=None),
        patch.object(Path, "home", return_value=tmp_path),
    ):
        assert find_global_gitignore_path() is None


def test_find_global_gitignore_path_home_exceptions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify graceful handling when Path.home raises RuntimeError or OSError."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    with (
        patch("shutil.which", return_value=None),
        patch.object(Path, "home", side_effect=RuntimeError("No home dir")),
    ):
        assert find_global_gitignore_path() is None


def test_load_global_gitignore_spec(tmp_path: Path) -> None:
    """Verify load_global_gitignore_spec with explicit file and discovery."""
    ignore_file = tmp_path / "global.ignore"
    ignore_file.write_text("*.secret\n", encoding="utf-8")
    # Explicit spec file passed
    spec = load_global_gitignore_spec(ignore_file)
    assert spec is not None
    assert spec.match_file("test.secret")
    # Discovery fallback path
    with patch(
        "findfmt.traversal.ignore.find_global_gitignore_path",
        return_value=ignore_file,
    ):
        spec_discovered = load_global_gitignore_spec()
        assert spec_discovered is not None
        assert spec_discovered.match_file("test.secret")
    # Discovery returning None
    with patch(
        "findfmt.traversal.ignore.find_global_gitignore_path",
        return_value=None,
    ):
        assert load_global_gitignore_spec() is None


def test_load_custom_gitignore_spec(tmp_path: Path) -> None:
    """Verify load_custom_gitignore_spec with valid, missing, and None paths."""
    assert load_custom_gitignore_spec(None) is None
    assert load_custom_gitignore_spec(tmp_path / "nonexistent.ignore") is None
    valid_file = tmp_path / "custom.ignore"
    valid_file.write_text("*.custom\n", encoding="utf-8")
    spec = load_custom_gitignore_spec(valid_file)
    assert spec is not None
    assert spec.match_file("file.custom")
    assert not spec.match_file("file.py")
    # Passing str instead of Path
    spec_str = load_custom_gitignore_spec(str(valid_file))
    assert spec_str is not None
    assert spec_str.match_file("file.custom")


def test_load_ancestor_specs_with_global_spec(tmp_path: Path) -> None:
    """Verify load_ancestor_specs incorporates global gitignore spec at root."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / ".gitignore").write_text("*.local\n", encoding="utf-8")
    global_spec_file = tmp_path / "global.ignore"
    global_spec_file.write_text("*.global\n", encoding="utf-8")
    with patch(
        "findfmt.traversal.ignore.find_global_gitignore_path",
        return_value=global_spec_file,
    ):
        specs = load_ancestor_specs(repo)
        assert len(specs) == 2
        # Global spec is at index 0 (lowest precedence)
        assert specs[0][0] == repo.resolve()
        assert isinstance(specs[0][1], PathSpecMatcher)
        assert specs[0][1].match_file("foo.global")
        # Local gitignore is at index 1
        assert specs[1][0] == repo.resolve()
        assert isinstance(specs[1][1], PathSpecMatcher)
        assert specs[1][1].match_file("foo.local")
    # Outside git repository
    outside = tmp_path / "outside"
    outside.mkdir()
    with patch(
        "findfmt.traversal.ignore.find_global_gitignore_path",
        return_value=global_spec_file,
    ):
        specs_outside = load_ancestor_specs(outside)
        assert len(specs_outside) == 1
        assert specs_outside[0][0] == outside.resolve()


def test_resolve_active_specs_with_gitignore_file(tmp_path: Path) -> None:
    """Verify resolve_active_specs incorporates custom gitignore file."""
    custom_ignore = tmp_path / "custom.ignore"
    custom_ignore.write_text("*.ignoreme\n", encoding="utf-8")
    with patch(
        "findfmt.traversal.ignore.find_global_gitignore_path",
        return_value=None,
    ):
        # When respect_gitignore=False but gitignore_file is provided
        specs_no_git = resolve_active_specs(
            tmp_path,
            None,
            respect_gitignore=False,
            gitignore_file=custom_ignore,
        )
        assert len(specs_no_git) == 1
        assert specs_no_git[0][0] == tmp_path
        assert isinstance(specs_no_git[0][1], PathSpecMatcher)
        assert specs_no_git[0][1].match_file("file.ignoreme")
        # When active_specs is already provided, it is returned directly
        assert (
            resolve_active_specs(
                tmp_path,
                specs_no_git,
                respect_gitignore=True,
                gitignore_file=custom_ignore,
            )
            == specs_no_git
        )
        # When gitignore_file does not exist, custom_spec is None
        specs_missing = resolve_active_specs(
            tmp_path,
            None,
            respect_gitignore=False,
            gitignore_file=tmp_path / "missing.ignore",
        )
        assert specs_missing == ()
