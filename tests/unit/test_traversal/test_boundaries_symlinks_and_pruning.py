"""Unit tests for traversal tag prefilters, symlink cycles, and prune memoization."""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from findfmt.classifier import classify_file
from findfmt.cli.main import app
from findfmt.models import TraversalConfig
from findfmt.traversal._descendants import (
    DescendantSearchState,
    inspect_entries_for_match,
)
from findfmt.traversal.boundaries import (
    filter_directory_entry,
    has_matching_descendants,
    yield_matching_items,
)
from findfmt.traversal.engine import find_files
from findfmt.traversal.patterns import PatternMatcher

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_inspect_entries_stat_os_error_and_tag_skip(tmp_path: Path) -> None:
    mock_entry = MagicMock(spec=os.DirEntry)
    mock_entry.name = "test.sh"
    mock_entry.path = str(tmp_path / "test.sh")
    mock_entry.is_dir.return_value = False
    mock_entry.is_file.return_value = True
    mock_entry.stat.side_effect = OSError("stat error")
    # When include_tags contains interpreter tag, stat is attempted
    config = TraversalConfig(include_tags=frozenset({"bash"}))
    state = DescendantSearchState(
        config=config,
        root_dev=None,
        matcher=None,
        filter_entry_fn=filter_directory_entry,
        classify_fn=classify_file,
        active_visited=set(),
        active_memo={},
        frames=[],
        on_error=None,
    )
    subdirs, found = inspect_entries_for_match(
        [mock_entry],
        (),
        inherited_match=False,
        base_root=None,
        state=state,
    )
    assert subdirs == []
    assert not found
    # Entry skipped by tags
    cfg_skip = TraversalConfig(include_tags=frozenset({"ruby"}))
    state_skip = DescendantSearchState(
        config=cfg_skip,
        root_dev=None,
        matcher=None,
        filter_entry_fn=filter_directory_entry,
        classify_fn=classify_file,
        active_visited=set(),
        active_memo={},
        frames=[],
        on_error=None,
    )
    subdirs_skip, found_skip = inspect_entries_for_match(
        [mock_entry],
        (),
        inherited_match=False,
        base_root=None,
        state=state_skip,
    )
    assert subdirs_skip == []
    assert found_skip is False


def test_yield_matching_items_files_and_tuples(tmp_path: Path) -> None:
    f = tmp_path / "test.py"
    f.write_text("print(1)\n")
    mock_entry = MagicMock(spec=os.DirEntry)
    mock_entry.name = "test.py"
    mock_entry.path = str(f)
    mock_entry.is_dir.return_value = False
    mock_entry.is_file.return_value = True
    mock_entry.stat.side_effect = OSError("stat error")
    config = TraversalConfig(include_tags=frozenset({"python"}))
    assert (
        len(
            list(
                yield_matching_items(
                    [(f, mock_entry)],
                    config,
                    (),
                    base_root=tmp_path,
                    prefix=None,
                    root_dev=None,
                    current_depth=1,
                ),
            ),
        )
        == 1
    )
    # Matcher rejection before classification
    mock_matcher = MagicMock(spec=PatternMatcher)
    mock_matcher.matches_file.return_value = False
    assert (
        len(
            list(
                yield_matching_items(
                    [(f, mock_entry)],
                    config,
                    (),
                    base_root=tmp_path,
                    prefix=None,
                    root_dev=None,
                    current_depth=1,
                    matcher=mock_matcher,
                ),
            ),
        )
        == 0
    )
    # Tag rejection before classification
    cfg_skip = TraversalConfig(include_tags=frozenset({"ruby"}))
    assert (
        len(
            list(
                yield_matching_items(
                    [(f, mock_entry)],
                    cfg_skip,
                    (),
                    base_root=tmp_path,
                    prefix=None,
                    root_dev=None,
                    current_depth=1,
                ),
            ),
        )
        == 0
    )


def test_follow_links_self_loop_does_not_crash(tmp_path: Path) -> None:
    """Verify self-referential symlinks do not crash traversal or CLI."""
    self_loop = tmp_path / "x"
    try:
        self_loop.symlink_to(self_loop)
    except OSError:
        pytest.skip("Symlink creation not supported in this environment")

    config = TraversalConfig(root_paths=(tmp_path,), follow_symlinks=True)
    assert list(find_files(config)) == []
    config_direct = TraversalConfig(root_paths=(self_loop,), follow_symlinks=True)
    assert list(find_files(config_direct)) == []
    runner = CliRunner()
    cli_result = runner.invoke(app, ["-l", str(tmp_path)])
    assert cli_result.exit_code == 0
    assert "Traceback" not in cli_result.output


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="chmod 000 permissions not enforced on Windows or for root",
)
def test_follow_links_unreadable_target_is_skipped(tmp_path: Path) -> None:
    """Verify symlink to an unreadable directory is skipped without PermissionError."""
    target_dir = tmp_path / "unreadable"
    target_dir.mkdir()
    target_dir.chmod(0o000)
    link = tmp_path / "link_unreadable"
    try:
        link.symlink_to(target_dir, target_is_directory=True)
        config = TraversalConfig(root_paths=(tmp_path,), follow_symlinks=True)
        assert list(find_files(config)) == []
    finally:
        target_dir.chmod(0o755)


def test_prune_with_parent_loop_terminates(tmp_path: Path) -> None:
    """Verify --prune terminates cleanly with a parent symlink cycle."""
    d = tmp_path / "d"
    d.mkdir()
    l1 = d / "l1"
    try:
        l1.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation not supported in this environment")

    if hasattr(signal, "alarm"):
        signal.alarm(5)

    try:
        config = TraversalConfig(
            root_paths=(tmp_path,),
            follow_symlinks=True,
            prune_empty=True,
            dirs_only=True,
            include_tags=frozenset({"python"}),
        )
        assert list(find_files(config)) == []
    finally:
        if hasattr(signal, "alarm"):
            signal.alarm(0)


def test_prune_with_two_loop_links_terminates(tmp_path: Path) -> None:
    """Verify --prune terminates cleanly with two symlink cycle loops."""
    d = tmp_path / "d"
    d.mkdir()
    l1 = d / "l1"
    l2 = d / "l2"
    try:
        l1.symlink_to(tmp_path, target_is_directory=True)
        l2.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation not supported in this environment")

    if hasattr(signal, "alarm"):
        signal.alarm(5)

    try:
        config = TraversalConfig(
            root_paths=(tmp_path,),
            follow_symlinks=True,
            prune_empty=True,
            dirs_only=True,
            include_tags=frozenset({"python"}),
        )
        assert list(find_files(config)) == []
    finally:
        if hasattr(signal, "alarm"):
            signal.alarm(0)


def test_has_matching_descendants_visits_each_inode_once(
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    """Verify has_matching_descendants scans each real directory at most once."""
    d1 = tmp_path / "d1"
    d1.mkdir()
    (d1 / "test.py").write_text("print(1)\n", encoding="utf-8")
    d2 = tmp_path / "d2"
    d2.mkdir()
    try:
        (d2 / "link_d1").symlink_to(d1, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation not supported in this environment")

    spy = mocker.spy(os, "scandir")
    config = TraversalConfig(include_tags=frozenset({"python"}), follow_symlinks=True)
    memo: dict[tuple[int, int], bool] = {}
    assert has_matching_descendants(tmp_path, config, (), memo=memo) is True
    scanned_inodes: list[tuple[int, int]] = []
    for call in spy.call_args_list:
        arg = call[0][0]
        st = Path(arg).stat()
        scanned_inodes.append((st.st_dev, st.st_ino))

    assert len(scanned_inodes) == len(set(scanned_inodes))
