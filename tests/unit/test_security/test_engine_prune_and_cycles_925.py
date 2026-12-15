"""Security regression tests for --prune limits, descent TOCTOU, inode cycles, and -x (#925)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt.models import TraversalConfig
from findfmt.traversal._descendants import (
    DescendantSearchState,
    PruneStepTarget,
    _step_prune_directory,
    _step_prune_subdir,
)
from findfmt.traversal._pruning import _PruneFrame, is_valid_descent_dir
from findfmt.traversal.boundaries import _should_skip_dir_prune, filter_directory_entry
from findfmt.traversal.devices import _resolve_device_strict
from findfmt.traversal.engine import find_files, traverse_directory
from findfmt.traversal.symlinks import init_visited_dirs, should_skip_symlink_dir
from tests.test_parity_assertions import assert_traversal_parity


def test_prune_honors_file_limit_and_descent_toctou_revalidation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify --prune honors --filelimit and descent rejects TOCTOU-swapped symlink directories."""
    crowded = tmp_path / "crowded"
    crowded.mkdir()
    (crowded / "a.py").write_text("a=1\n", encoding="utf-8")
    (crowded / "b.py").write_text("b=2\n", encoding="utf-8")
    small = tmp_path / "small"
    small.mkdir()
    (small / "ok.py").write_text("ok=1\n", encoding="utf-8")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        dirs_only=True,
        prune_empty=True,
        file_limit=1,
    )
    (crowded / "c.py").write_text("c=3\n", encoding="utf-8")
    cfg_lim2 = TraversalConfig(
        root_paths=(tmp_path,),
        dirs_only=True,
        prune_empty=True,
        file_limit=2,
    )
    assert [it.relative_path.as_posix() for it in find_files(cfg_lim2)] == ["small"]
    with patch.object(Path, "stat", side_effect=OSError("stat failed")):
        assert is_valid_descent_dir(small, follow_symlinks=False) is True

    link_stat = os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    state = DescendantSearchState(
        config=cfg,
        root_dev=None,
        matcher=None,
        filter_entry_fn=filter_directory_entry,
        classify_fn=MagicMock(),
        active_visited=set(),
        active_memo={},
        frames=[],
        on_error=None,
    )
    with patch.object(Path, "stat", return_value=link_stat):
        assert not _step_prune_directory(
            PruneStepTarget(
                directory=small,
                specs=(),
                current_depth=1,
                inherited_match=False,
                base_root=tmp_path,
            ),
            state,
        )
        frame = _PruneFrame(
            dir_key=(1, 1),
            memo_key=(1, 1),
            subdirs=[small],
            specs=(),
            depth=1,
            inherited_match=False,
            effective_root=tmp_path,
        )
        assert not _step_prune_subdir(frame, state)
        assert _should_skip_dir_prune(
            small,
            cfg,
            (),
            base_root=tmp_path,
            root_dev=None,
            current_depth=1,
            matcher=None,
            inherited_match=False,
            active_sources=(),
        )

    real_valid = is_valid_descent_dir

    def _reject_small(directory: Path, *, follow_symlinks: bool) -> bool:
        return False if directory == small else real_valid(directory, follow_symlinks=follow_symlinks)

    with patch(
        "findfmt.traversal.engine.is_valid_descent_dir",
        side_effect=_reject_small,
    ):
        walked = list(
            traverse_directory(tmp_path, TraversalConfig(root_paths=(tmp_path,))),
        )

    assert all("small" not in it.relative_path.parts for it in walked)
    items = assert_traversal_parity(cfg_lim2, monkeypatch)
    assert [it.relative_path.as_posix() for it in items] == ["small"]


def test_symlinks_posix_inode_cycle_and_one_file_system_fail_closed(
    tmp_path: Path,
) -> None:
    """Verify POSIX (st_dev, st_ino) cycle tracking and -x fail-closed root stat handling."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    (dir_a / "inside.py").write_text("x=1\n", encoding="utf-8")
    visited = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
    assert visited is not None
    shared_stat = os.stat_result((stat.S_IFDIR | 0o755, 4242, 77, 2, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=shared_stat):
        v_bind = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_bind) is True

    zero_ino = os.stat_result((stat.S_IFDIR | 0o755, 0, 77, 2, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=zero_ino):
        v_zero = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_zero) is False
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_zero) is True

    errors: list[OSError] = []
    with patch.object(Path, "stat", side_effect=PermissionError(13, "denied")):
        dev, ok = _resolve_device_strict(
            dir_a,
            one_file_system=True,
            root_dev=None,
            on_error=errors.append,
        )

    assert (dev, ok) == (None, False)
    assert len(errors) == 1
    assert errors[0].filename == str(dir_a)
    errors_named: list[OSError] = []
    with patch.object(
        Path,
        "stat",
        side_effect=PermissionError(13, "denied", str(dir_a)),
    ):
        assert _resolve_device_strict(
            dir_a,
            one_file_system=True,
            root_dev=None,
            on_error=errors_named.append,
        ) == (None, False)

    assert errors_named[0].filename == str(dir_a)
    with patch.object(Path, "stat", side_effect=RuntimeError("loop")):
        assert _resolve_device_strict(
            dir_a,
            one_file_system=True,
            root_dev=None,
            on_error=None,
        ) == (
            None,
            False,
        )

    cfg_x = TraversalConfig(root_paths=(dir_a,), one_file_system=True)
    with patch(
        "findfmt.traversal.engine._resolve_device_strict",
        return_value=(None, False),
    ):
        assert list(traverse_directory(dir_a, cfg_x)) == []
        assert list(find_files(cfg_x)) == []
