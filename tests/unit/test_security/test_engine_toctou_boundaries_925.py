"""Security regression tests for O_NOFOLLOW, --du/--prune boundaries, inode cycles, and -x (#925)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt.classifiers._inspection import _read_initial_buffer
from findfmt.classifiers.identify_backend import (
    _identify_tags_with_shebang,
    _identify_tags_without_buffer,
    _shebang_info,
)
from findfmt.classifiers.magika_backend import _open_regular_magika_fd
from findfmt.classifiers.puremagic_backend import _open_regular_stream_and_probe
from findfmt.models import TraversalConfig
from findfmt.sizes import _calculate_accumulated_sizes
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


def test_nofollow_on_regular_file_opens_and_no_blocking_identify_fallback(tmp_path: Path) -> None:
    """Verify O_NOFOLLOW rejects symlinks when follow_symlinks=False and identify never blocks."""
    target = tmp_path / "real.py"
    target.write_text("#!/usr/bin/env python3\nprint(1)\n", encoding="utf-8")
    # Unconditionally exercise follow_symlinks=True/False branches across POSIX & Windows
    fd_reg, st_reg = _open_regular_magika_fd(target, follow_symlinks=True)
    assert fd_reg is not None
    assert st_reg is not None
    os.close(fd_reg)
    fake_pm = MagicMock()
    fake_pm.magic_stream.return_value = ()
    _, probe_reg, st_pm_reg = _open_regular_stream_and_probe(target, fake_pm, follow_symlinks=True)
    assert st_pm_reg is not None
    assert probe_reg.startswith(b"#!/usr/bin/env")

    link = tmp_path / "link.py"
    has_symlink = False
    try:
        link.symlink_to(target)
        has_symlink = True
    except OSError:
        has_symlink = False

    if has_symlink and hasattr(os, "O_NOFOLLOW"):
        assert _read_initial_buffer(link, follow_symlinks=False) == (b"", None)
        assert _read_initial_buffer(link, follow_symlinks=True)[0].startswith(b"#!/usr/bin/env")

        fd_no, st_no = _open_regular_magika_fd(link, follow_symlinks=False)
        assert fd_no is None
        assert st_no is None
        fd_yes, st_yes = _open_regular_magika_fd(link, follow_symlinks=True)
        assert fd_yes is not None
        assert st_yes is not None
        os.close(fd_yes)

        assert _open_regular_stream_and_probe(link, fake_pm, follow_symlinks=False) == ((), b"", None)
        _, probe_yes, st_pm = _open_regular_stream_and_probe(link, fake_pm, follow_symlinks=True)
        assert st_pm is not None
        assert probe_yes.startswith(b"#!/usr/bin/env")


def test_identify_without_buffer_and_no_blocking_fallback(tmp_path: Path) -> None:
    """Verify identify never calls blocking tags_from_path/parse_shebang_from_file fallbacks."""
    target = tmp_path / "real.py"
    target.write_text("#!/usr/bin/env python3\nprint(1)\n", encoding="utf-8")
    sub = tmp_path / "dir_entry"
    sub.mkdir()
    assert _identify_tags_without_buffer(sub, is_executable=False) == {"directory"}
    lnk_stat = os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=lnk_stat):
        assert _identify_tags_without_buffer(tmp_path / "sym_entry", is_executable=False) == {"symlink"}

    sock_stat = os.stat_result((stat.S_IFSOCK | 0o600, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=sock_stat):
        assert _identify_tags_without_buffer(tmp_path / "ipc.sock", is_executable=False) == {"socket"}

    noext = tmp_path / "noext_regular"
    noext.write_text("plain", encoding="utf-8")
    assert _identify_tags_without_buffer(noext, is_executable=False) == set()

    with (
        patch("identify.identify.tags_from_path", side_effect=AssertionError("must not call")),
        patch("identify.identify.parse_shebang_from_file", side_effect=AssertionError("must not call")),
    ):
        assert _shebang_info(target, str(target), is_file=True, is_symlink=False, buffer=None) == (
            None,
            set(),
            (),
        )
        tags_no_buf = _identify_tags_with_shebang(
            target,
            str(target),
            exists=True,
            is_regular_or_symlink=True,
            buffer=None,
            is_executable=True,
        )
        assert {"python", "file", "executable"} <= tags_no_buf

    with patch(
        "findfmt.classifiers.identify_backend._identify_tags_without_buffer",
        side_effect=ValueError("boom"),
    ):
        fallback_tags = _identify_tags_with_shebang(
            target,
            str(target),
            exists=True,
            is_regular_or_symlink=True,
            buffer=None,
        )
        assert "python" in fallback_tags


def test_du_honors_one_file_system_file_limit_and_toctou_revalidation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify --du honors -x device boundary, --filelimit, and TOCTOU subdir symlink swaps."""
    du_root = tmp_path / "du_root"
    sub = du_root / "sub"
    sub.mkdir(parents=True)
    (sub / "a.txt").write_bytes(b"12345")
    (sub / "b.txt").write_bytes(b"67890")
    (du_root / "root.txt").write_bytes(b"abc")

    # -x device mismatch skips entries on other devices
    sizes_xdev = _calculate_accumulated_sizes(du_root, root_dev=999_999_999)
    assert sizes_xdev[du_root] == 0

    # --filelimit skips directories exceeding entry count (pure-Python first, then parity)
    cfg = TraversalConfig(
        root_paths=(du_root,),
        dirs_only=True,
        accumulate_size=True,
        file_limit=1,
    )
    assert list(find_files(cfg)) == []

    # Subdir exceeding file_limit=1 is skipped while root (2 entries: sub + root.txt) has limit=2
    cfg2 = TraversalConfig(
        root_paths=(du_root,),
        dirs_only=True,
        accumulate_size=True,
        file_limit=2,
    )
    py_items2 = list(find_files(cfg2))
    assert len(py_items2) == 1
    assert py_items2[0].accumulated_size == 10

    # TOCTOU swap: queued subdir replaced with symlink before expansion returns 0 and never descends
    ext_dir = tmp_path / "outside"
    ext_dir.mkdir()
    (ext_dir / "secret.bin").write_bytes(b"x" * 100)
    swap_root = tmp_path / "swap_root"
    swap_root.mkdir()
    victim = swap_root / "victim"
    victim.mkdir()

    real_stat = Path.stat

    def _toctou_stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self == victim and not follow_symlinks:
            return os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))

        return real_stat(self, follow_symlinks=follow_symlinks)

    with patch.object(Path, "stat", _toctou_stat):
        sizes_swapped = _calculate_accumulated_sizes(swap_root, follow_symlinks=False)

    assert sizes_swapped[victim] == 0
    assert assert_traversal_parity(cfg, monkeypatch) == []
    assert len(assert_traversal_parity(cfg2, monkeypatch)) == 1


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
    # Root has 2 entries (> file_limit=1), so test with file_limit=2 where crowded (2) passes and
    # add a 3rd file to crowded so crowded (3 > 2) is pruned in both Rust and Python!
    (crowded / "c.py").write_text("c=3\n", encoding="utf-8")
    cfg_lim2 = TraversalConfig(
        root_paths=(tmp_path,),
        dirs_only=True,
        prune_empty=True,
        file_limit=2,
    )
    assert [it.relative_path.as_posix() for it in find_files(cfg_lim2)] == ["small"]

    # is_valid_descent_dir OSError branch lets scandir report PermissionError via on_error
    with patch.object(Path, "stat", side_effect=OSError("stat failed")):
        assert is_valid_descent_dir(small, follow_symlinks=False) is True

    # TOCTOU symlink-swap checks in _step_prune_directory, _step_prune_subdir, boundaries, engine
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

    # Engine descent skips TOCTOU-swapped subdir before loading child ignore files
    real_valid = is_valid_descent_dir

    def _reject_small(directory: Path, *, follow_symlinks: bool) -> bool:
        return False if directory == small else real_valid(directory, follow_symlinks=follow_symlinks)

    with patch("findfmt.traversal.engine.is_valid_descent_dir", side_effect=_reject_small):
        walked = list(traverse_directory(tmp_path, TraversalConfig(root_paths=(tmp_path,))))

    assert all("small" not in it.relative_path.parts for it in walked)
    items = assert_traversal_parity(cfg_lim2, monkeypatch)
    assert [it.relative_path.as_posix() for it in items] == ["small"]


def test_symlinks_posix_inode_cycle_and_one_file_system_fail_closed(tmp_path: Path) -> None:
    """Verify POSIX (st_dev, st_ino) cycle tracking and -x fail-closed root stat handling."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    (dir_a / "inside.py").write_text("x=1\n", encoding="utf-8")

    # Different resolved paths sharing identical (st_dev, st_ino) (bind mount / hardlink alias)
    visited = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
    assert visited is not None
    shared_stat = os.stat_result((stat.S_IFDIR | 0o755, 4242, 77, 2, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=shared_stat):
        v_bind = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_bind) is True

    # st_ino == 0 platform fallback (e.g., virtual filesystem / Windows) falls back to resolved path
    zero_ino = os.stat_result((stat.S_IFDIR | 0o755, 0, 77, 2, 0, 0, 0, 0, 0, 0))
    with patch.object(Path, "stat", return_value=zero_ino):
        v_zero = init_visited_dirs(dir_a, follow_symlinks=True, visited=None)
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_zero) is False
        assert should_skip_symlink_dir(dir_b, follow_symlinks=True, visited=v_zero) is True

    # -x fail-closed: _resolve_device_strict, traverse_directory, and find_files abort on stat error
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

    # Error with filename already populated and RuntimeError without callback
    errors_named: list[OSError] = []
    with patch.object(Path, "stat", side_effect=PermissionError(13, "denied", str(dir_a))):
        assert _resolve_device_strict(
            dir_a,
            one_file_system=True,
            root_dev=None,
            on_error=errors_named.append,
        ) == (None, False)

    assert errors_named[0].filename == str(dir_a)

    with patch.object(Path, "stat", side_effect=RuntimeError("loop")):
        assert _resolve_device_strict(dir_a, one_file_system=True, root_dev=None, on_error=None) == (
            None,
            False,
        )

    # traverse_directory and find_files fail closed without yielding files inside dir_a
    cfg_x = TraversalConfig(root_paths=(dir_a,), one_file_system=True)
    with patch(
        "findfmt.traversal.engine._resolve_device_strict",
        return_value=(None, False),
    ):
        assert list(traverse_directory(dir_a, cfg_x)) == []
        assert list(find_files(cfg_x)) == []
