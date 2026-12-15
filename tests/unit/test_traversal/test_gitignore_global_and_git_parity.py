"""Unit tests for global gitignore traversal behavior and `git check-ignore` parity."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from findfmt.models import TraversalConfig
from findfmt.traversal import find_files, traverse_directory
from findfmt.traversal.ignore import find_global_gitignore_path


def test_find_files_with_gitignore_file(tmp_path: Path) -> None:
    """Verify find_files honors external gitignore file across directory descent."""
    custom_ignore = tmp_path / "custom.ignore"
    custom_ignore.write_text("*.skip\n/sub_skip/\n", encoding="utf-8")
    keep_file = tmp_path / "keep.txt"
    keep_file.write_text("content", encoding="utf-8")
    skip_file = tmp_path / "drop.skip"
    skip_file.write_text("content", encoding="utf-8")
    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()
    sub_keep = sub_dir / "sub_keep.txt"
    sub_keep.write_text("content", encoding="utf-8")
    sub_skip = sub_dir / "sub_drop.skip"
    sub_skip.write_text("content", encoding="utf-8")
    sub_skip_dir = tmp_path / "sub_skip"
    sub_skip_dir.mkdir()
    (sub_skip_dir / "nested.txt").write_text("content", encoding="utf-8")
    config = TraversalConfig(
        root_paths=(tmp_path,),
        gitignore_file=custom_ignore,
        respect_gitignore=False,
    )
    found = {f.path.name for f in find_files(config)}
    assert "keep.txt" in found
    assert "sub_keep.txt" in found
    assert "drop.skip" not in found
    assert "sub_drop.skip" not in found
    assert "nested.txt" not in found


def test_home_dot_gitignore_is_not_global(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ~/.gitignore (e.g. dotfiles repo with '*') is never treated as global excludes."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".gitignore").write_text("*\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "visible.py").write_text("x = 1\n", encoding="utf-8")
    with patch.object(Path, "home", return_value=home_dir):
        assert find_global_gitignore_path(repo) is None
        found = [f.relative_path.name for f in traverse_directory(repo, TraversalConfig())]
        assert found == ["visible.py"]


def test_xdg_git_ignore_is_global_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify $XDG_CONFIG_HOME/git/ignore is applied as the global ignore default."""
    xdg_dir = tmp_path / "xdg"
    xdg_ignore = xdg_dir / "git" / "ignore"
    xdg_ignore.parent.mkdir(parents=True)
    xdg_ignore.write_text("*.xdg_ignored\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "drop.xdg_ignored").write_text("ignored\n", encoding="utf-8")
    found = [f.relative_path.name for f in traverse_directory(repo, TraversalConfig())]
    assert found == ["keep.py"]


@pytest.mark.skipif(shutil.which("git") is None, reason="git binary not available")
def test_core_excludesfile_resolved_relative_to_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify global core.excludesFile resolves relative to root and ignores repo-local .git/config."""
    other_repo = tmp_path / "other_repo"
    other_repo.mkdir()
    subprocess.run(["git", "init", str(other_repo)], check=True, capture_output=True)
    other_excl = other_repo / "other.excludes"
    other_excl.write_text("*.keep_in_target\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(other_repo), "config", "core.excludesFile", str(other_excl)],
        check=True,
        capture_output=True,
    )
    target_repo = tmp_path / "target_repo"
    target_repo.mkdir()
    subprocess.run(["git", "init", str(target_repo)], check=True, capture_output=True)
    repo_excl = target_repo / ".git" / "repo_local.excludes"
    repo_excl.write_text("*.keep_in_target\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(target_repo), "config", "core.excludesFile", str(repo_excl)],
        check=True,
        capture_output=True,
    )
    target_excl = target_repo / ".git" / "custom.excludes"
    target_excl.write_text("*.target_excluded\n", encoding="utf-8")
    global_cfg = tmp_path / "global.gitconfig"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_cfg))
    subprocess.run(
        ["git", "config", "--global", "core.excludesFile", ".git/custom.excludes"],
        check=True,
        capture_output=True,
    )
    (target_repo / "file.keep_in_target").write_text("ok\n", encoding="utf-8")
    (target_repo / "file.target_excluded").write_text("skip\n", encoding="utf-8")
    monkeypatch.chdir(other_repo)
    assert find_global_gitignore_path(target_repo) == target_excl
    found = [f.relative_path.name for f in traverse_directory(target_repo, TraversalConfig())]
    assert found == ["file.keep_in_target"]


def test_no_ancestor_gitignore_outside_repo(tmp_path: Path) -> None:
    """Verify non-repo directory under a parent with .gitignore does not apply parent rules."""
    parent_dir = tmp_path / "parent_with_ignore"
    parent_dir.mkdir()
    (parent_dir / ".gitignore").write_text("*.parent_ignored\n", encoding="utf-8")
    non_repo = parent_dir / "non_repo_child"
    non_repo.mkdir()
    (non_repo / "kept.parent_ignored").write_text("keep\n", encoding="utf-8")
    (non_repo / ".gitignore").write_text("*.child_ignored\n", encoding="utf-8")
    (non_repo / "dropped.child_ignored").write_text("drop\n", encoding="utf-8")
    with patch("findfmt.traversal.ignore.find_git_repo_root", return_value=None):
        found = [f.relative_path.name for f in traverse_directory(non_repo, TraversalConfig())]
        assert found == ["kept.parent_ignored"]


@pytest.mark.skipif(shutil.which("git") is None, reason="git binary not available")
def test_matches_git_check_ignore(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ignored file set matches `git check-ignore` on a fixture repository."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    # Dotfiles ~/.gitignore with '*' must be ignored by both git and findfmt
    (home_dir / ".gitignore").write_text("*\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))
    xdg_dir = tmp_path / "xdg"
    xdg_ignore = xdg_dir / "git" / "ignore"
    xdg_ignore.parent.mkdir(parents=True)
    xdg_ignore.write_text("*.global_ign\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    repo = tmp_path / "fixture_repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    (repo / ".git" / "info" / "exclude").write_text("*.info_exc\n", encoding="utf-8")
    (repo / ".gitignore").write_text(
        "*.log\n!important.log\nbuild/\n",
        encoding="utf-8",
    )
    sub = repo / "sub"
    sub.mkdir()
    (sub / ".gitignore").write_text("*.sub_ign\n", encoding="utf-8")
    build = repo / "build"
    build.mkdir()
    candidate_rel_paths = [
        "app.py",
        "debug.log",
        "important.log",
        "secret.info_exc",
        "temp.global_ign",
        "build/artifact.bin",
        "sub/module.py",
        "sub/sub.log",
        "sub/local.sub_ign",
    ]
    for rel in candidate_rel_paths:
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("data\n", encoding="utf-8")

    with patch.object(Path, "home", return_value=home_dir):
        traversed_set = {f.relative_path.as_posix() for f in traverse_directory(repo, TraversalConfig())}

    findfmt_ignored = set(candidate_rel_paths) - traversed_set
    proc = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", *candidate_rel_paths],
        capture_output=True,
        text=True,
        check=False,
    )
    git_ignored = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    assert findfmt_ignored == git_ignored
