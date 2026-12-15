"""Unit tests for traversal engine spec loading, filtering, and basic directory walking."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from findfmt.models import FileInfo, TraversalConfig
from findfmt.traversal.engine import (
    _scan_directory_entries,
    find_files,
    load_git_exclude_spec,
    load_gitignore_spec,
    matches_filter,
    should_skip_dir,
)
from findfmt.traversal.ignore import is_path_ignored


def test_load_gitignore_spec_valid(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("*.tmp\nbuild/\n", encoding="utf-8")
    spec = load_gitignore_spec(tmp_path)
    assert spec is not None
    assert spec.match_file("file.tmp")
    assert not spec.match_file("file.py")


def test_load_gitignore_spec_empty_or_comments(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("# only comments\n   \n", encoding="utf-8")
    assert load_gitignore_spec(tmp_path) is None


def test_load_gitignore_spec_missing(tmp_path: Path):
    assert load_gitignore_spec(tmp_path) is None


def test_load_gitignore_spec_os_error(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("*.tmp", encoding="utf-8")
    with patch("os.open", side_effect=OSError("Read error")):
        assert load_gitignore_spec(tmp_path) is None


def test_load_gitignore_spec_invalid_pattern(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("\\\n", encoding="utf-8")
    assert load_gitignore_spec(tmp_path) is None
    (tmp_path / ".gitignore").write_text("[z-a]\n", encoding="utf-8")
    assert load_gitignore_spec(tmp_path) is None


def test_load_git_exclude_spec_valid(tmp_path: Path):
    git_dir = tmp_path / ".git" / "info"
    git_dir.mkdir(parents=True)
    (git_dir / "exclude").write_text("*.custom\n", encoding="utf-8")
    spec = load_git_exclude_spec(tmp_path)
    assert spec is not None
    assert spec.match_file("test.custom")


def test_load_git_exclude_spec_empty(tmp_path: Path):
    git_dir = tmp_path / ".git" / "info"
    git_dir.mkdir(parents=True)
    (git_dir / "exclude").write_text("# comment only\n", encoding="utf-8")
    assert load_git_exclude_spec(tmp_path) is None


def test_load_git_exclude_spec_missing(tmp_path: Path):
    assert load_git_exclude_spec(tmp_path) is None


def test_load_git_exclude_spec_os_error(tmp_path: Path):
    git_dir = tmp_path / ".git" / "info"
    git_dir.mkdir(parents=True)
    (git_dir / "exclude").write_text("*.custom", encoding="utf-8")
    with patch("os.open", side_effect=OSError("Error")):
        assert load_git_exclude_spec(tmp_path) is None


def test_load_git_exclude_spec_invalid_pattern(tmp_path: Path):
    git_dir = tmp_path / ".git" / "info"
    git_dir.mkdir(parents=True)
    (git_dir / "exclude").write_text("\\\n", encoding="utf-8")
    assert load_git_exclude_spec(tmp_path) is None
    (git_dir / "exclude").write_text("[z-a]\n", encoding="utf-8")
    assert load_git_exclude_spec(tmp_path) is None


def test_should_skip_dir():
    assert should_skip_dir(".git", include_hidden=True)
    assert should_skip_dir(".git", include_hidden=False)
    assert should_skip_dir(".venv", include_hidden=False)
    assert not should_skip_dir(".venv", include_hidden=True)
    assert not should_skip_dir("src", include_hidden=False)


def test_matches_filter_tags():
    file_info = FileInfo(
        path=Path("foo.py"),
        relative_path=Path("foo.py"),
        tags=frozenset(["python", "text"]),
        shebang="#!/usr/bin/python3",
    )
    assert not matches_filter(
        file_info,
        TraversalConfig(exclude_tags=frozenset(["text"])),
    )
    assert matches_filter(
        file_info,
        TraversalConfig(include_tags=frozenset(["python", "c"])),
    )
    assert not matches_filter(
        file_info,
        TraversalConfig(include_tags=frozenset(["ruby"])),
    )
    cfg_all = TraversalConfig(include_tags=frozenset(["python", "text"]), all_tags=True)
    assert matches_filter(file_info, cfg_all)
    cfg_miss = TraversalConfig(include_tags=frozenset(["python", "exe"]), all_tags=True)
    assert not matches_filter(file_info, cfg_miss)


def test_matches_filter_shebang():
    file_info = FileInfo(
        path=Path("script.sh"),
        relative_path=Path("script.sh"),
        shebang="#!/bin/bash",
    )
    assert matches_filter(file_info, TraversalConfig(shebang_filter="bash"))
    assert not matches_filter(file_info, TraversalConfig(shebang_filter="python"))
    no_shebang = FileInfo(path=Path("file.txt"), relative_path=Path("file.txt"))
    assert not matches_filter(no_shebang, TraversalConfig(shebang_filter="bash"))


def test_is_path_ignored_not_relative(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("*.txt", encoding="utf-8")
    spec = load_gitignore_spec(tmp_path)
    assert spec is not None
    unrelated_path = Path("/other/unrelated/path.txt")
    assert not is_path_ignored(unrelated_path, is_dir=False, specs=((tmp_path, spec),))


def test_scan_directory_entries_os_error(tmp_path: Path):
    config = TraversalConfig()
    with patch("os.scandir", side_effect=OSError("Permission denied")):
        subdirs, files = _scan_directory_entries(tmp_path, config, ())
        assert subdirs == []
        assert files == []


def test_find_files_single_file_and_missing_root(tmp_path: Path):
    test_file = tmp_path / "single.py"
    test_file.write_text("print('hello')", encoding="utf-8")
    missing = tmp_path / "does_not_exist"
    config = TraversalConfig(root_paths=(test_file, missing))
    results = list(find_files(config))
    assert len(results) == 1
    assert results[0].path == test_file.resolve()


def test_traverse_directory_and_gitignore(sample_repo: Path):
    config = TraversalConfig(root_paths=(sample_repo,))
    results = list(find_files(config))
    rel_paths = [r.relative_path.as_posix() for r in results]
    # Expected included files
    assert "src/app.py" in rel_paths
    assert "src/config.json" in rel_paths
    assert "src/nested/nested.py" in rel_paths
    assert "README.md" in rel_paths
    assert "scripts/runner.sh" in rel_paths
    assert "scripts/mytool" in rel_paths
    # Expected pruned/ignored files
    assert not any("build" in p for p in rel_paths)
    assert not any("debug.log" in p for p in rel_paths)
    assert not any(".nestedignore" in p for p in rel_paths)
    assert not any(".config" in p for p in rel_paths)
    assert not any(".gitexcluded" in p for p in rel_paths)


def test_find_files_single_file_not_matching_filter(tmp_path: Path):
    txt_file = tmp_path / "data.txt"
    txt_file.write_text("plain text", encoding="utf-8")
    config = TraversalConfig(
        root_paths=(txt_file,),
        include_tags=frozenset(["python"]),
    )
    results = list(find_files(config))
    assert results == []


def test_find_files_fifo_root(tmp_path: Path):
    fifo_path = tmp_path / "test.fifo"
    try:
        os.mkfifo(fifo_path)
    except (AttributeError, OSError):
        return  # Non-posix fallback

    config = TraversalConfig(root_paths=(fifo_path,))
    results = list(find_files(config))
    assert results == []
