"""Unit tests for traversal engine error callbacks, exceptions, and deep trees."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import findfmt.exceptions as findfmt_exceptions
from findfmt.exceptions import ParserError, TraversalError
from findfmt.models import TraversalConfig
from findfmt.parsers import ingest_from_file
from findfmt.sizes import calculate_accumulated_sizes
from findfmt.traversal.boundaries import (
    check_depth_limit,
    check_file_limit,
    has_matching_descendants,
)
from findfmt.traversal.engine import (
    _scan_directory_entries,
    _traverse_single_root,
    find_files,
    traverse_directory,
)
from findfmt.traversal.patterns import create_pattern_matcher
from findfmt.traversal.sorting import collect_directory_entries


def test_scan_directory_entries_is_file_oserror(tmp_path: Path) -> None:
    """Verify _scan_directory_entries handles OSError when checking entry.is_file."""
    entry = MagicMock(spec=os.DirEntry)
    entry.name = "prob.txt"
    entry.path = str(tmp_path / "prob.txt")
    entry.is_dir.return_value = False
    entry.is_file.side_effect = OSError("Perm error")
    config = TraversalConfig(follow_symlinks=True)
    with patch(
        "findfmt.traversal.engine.collect_directory_entries",
        return_value=[entry],
    ):
        subdirs, files = _scan_directory_entries(tmp_path, config, ())
        assert subdirs == []
        assert files == []


def test_traverse_single_root_is_file_oserror(tmp_path: Path) -> None:
    """Verify _traverse_single_root handles OSError and non-file/non-dir roots."""
    config = TraversalConfig()
    matcher = create_pattern_matcher(config)
    with patch.object(Path, "is_file", side_effect=OSError("Access denied")):
        res = list(_traverse_single_root(tmp_path, tmp_path, config, matcher))
        assert res == []

    with (
        patch.object(Path, "is_file", return_value=False),
        patch.object(Path, "is_dir", return_value=False),
    ):
        assert list(_traverse_single_root(tmp_path, tmp_path, config, matcher)) == []


def test_find_files_root_resolve_oserror(tmp_path: Path) -> None:
    """Verify find_files handles OSError when resolving a root path."""
    config = TraversalConfig(root_paths=(tmp_path,))
    with patch.object(Path, "resolve", side_effect=OSError("Resolution failure")):
        res = list(find_files(config))
        assert res == []


def test_on_error_callback_receives_oserror(tmp_path: Path) -> None:
    """Verify on_error receives OSError with filename set, and default None preserves behavior."""
    missing = tmp_path / "does_not_exist"
    cfg_missing = TraversalConfig(root_paths=(missing,))
    assert list(find_files(cfg_missing)) == []
    errors: list[OSError] = []
    assert list(find_files(cfg_missing, on_error=errors.append)) == []
    assert len(errors) == 1
    assert isinstance(errors[0], FileNotFoundError)
    assert errors[0].filename == str(missing)
    # Resolve raising OSError with and without filename pre-populated
    errors.clear()
    cfg_root = TraversalConfig(root_paths=(tmp_path,))
    with patch.object(Path, "resolve", side_effect=OSError("Resolve error")):
        assert list(find_files(cfg_root, on_error=errors.append)) == []

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    errors.clear()
    pre_named = OSError(13, "Permission denied", str(tmp_path))
    with patch.object(Path, "resolve", side_effect=pre_named):
        assert list(find_files(cfg_root, on_error=errors.append)) == []

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    # traverse_directory / collect_directory_entries scandir OSError
    errors.clear()
    cfg = TraversalConfig()
    with patch("os.scandir", side_effect=PermissionError("Denied")):
        assert list(traverse_directory(tmp_path, cfg, on_error=errors.append)) == []

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    errors.clear()
    with patch("os.scandir", side_effect=PermissionError(13, "Denied", str(tmp_path))):
        assert collect_directory_entries(tmp_path, cfg, on_error=errors.append) is None

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    # has_matching_descendants scandir OSError and RuntimeError
    errors.clear()
    with patch("os.scandir", side_effect=PermissionError("Denied")):
        assert has_matching_descendants(tmp_path, cfg, (), on_error=errors.append) is False

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    errors.clear()
    with patch("os.scandir", side_effect=PermissionError(13, "Denied", str(tmp_path))):
        assert has_matching_descendants(tmp_path, cfg, (), on_error=errors.append) is False

    assert len(errors) == 1
    assert errors[0].filename == str(tmp_path)
    with patch("os.scandir", side_effect=RuntimeError("Runtime failure")):
        assert has_matching_descendants(tmp_path, cfg, (), memo={}) is False
        assert has_matching_descendants(tmp_path, cfg, (), memo=None) is False


def test_exported_exceptions_are_raised_or_removed(tmp_path: Path) -> None:
    """Verify TraversalError and ParserError are actively raised by library scenarios."""
    assert "TraversalError" in findfmt_exceptions.__all__
    assert "ParserError" in findfmt_exceptions.__all__
    with pytest.raises(TraversalError, match="max_depth must be non-negative"):
        check_depth_limit(0, -1)

    with pytest.raises(TraversalError, match="file_limit must be non-negative"):
        check_file_limit(0, -1)

    missing_listing = tmp_path / "missing_manifest.txt"
    with pytest.raises(ParserError, match="Cannot read input"):
        list(ingest_from_file(TraversalConfig(from_file=str(missing_listing))))


@pytest.mark.skipif(os.name == "nt", reason="POSIX deep tree test")
def test_deep_tree_beyond_recursion_limit(tmp_path: Path) -> None:
    """Verify traversal and size accumulation succeed beyond sys.getrecursionlimit() + 50."""
    orig_limit = sys.getrecursionlimit()
    try:
        path_max = os.pathconf(tmp_path, "PC_PATH_MAX")
    except (AttributeError, OSError, ValueError):
        path_max = 4096

    max_safe_depth = (path_max - len(str(tmp_path)) - 64) // 2
    if orig_limit + 50 > max_safe_depth:
        sys.setrecursionlimit(max(200, max_safe_depth - 50))

    created_dirs: list[Path] = []
    curr = tmp_path
    try:
        depth = sys.getrecursionlimit() + 50
        for _ in range(depth):
            curr = curr / "a"
            curr.mkdir()
            created_dirs.append(curr)

        leaf = curr / "leaf.py"
        leaf.write_text("x = 1\n", encoding="utf-8")
        sizes = calculate_accumulated_sizes(tmp_path)
        assert sizes[tmp_path] == 6
        assert len(sizes) == depth + 1
        res_no_gi = list(
            find_files(
                TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False),
            ),
        )
        assert len(res_no_gi) == 1
        assert res_no_gi[0].path == leaf.resolve()
        res_gi = list(
            find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    respect_gitignore=True,
                    dirs_first=True,
                ),
            ),
        )
        assert len(res_gi) == 1
        assert res_gi[0].path == leaf.resolve()
        res_prune = list(
            find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    respect_gitignore=False,
                    dirs_only=True,
                    prune_empty=True,
                    include_tags=frozenset({"python"}),
                ),
            ),
        )
        assert len(res_prune) == depth
    finally:
        sys.setrecursionlimit(orig_limit)
        (curr / "leaf.py").unlink(missing_ok=True)
        for d in reversed(created_dirs):
            d.rmdir()
