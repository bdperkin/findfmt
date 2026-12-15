"""Targeted PyO3 root-probing, walk-error callback, and borrow-guard coverage tests (#590)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from findfmt.models import TraversalConfig
from tests.unit.test_tools.test_rust_coverage_edges import (
    _BrokenRootPath,
    _load_rust_ext,
    _lock_unreadable_dir,
    _unlock_unreadable_dir,
)


def test_root_probing_symlinks_and_global_ignore_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover symlink roots, global gitignore fallbacks, and root probing error paths."""
    _rust_ext = _load_rust_ext()
    target_file = tmp_path / "real.py"
    target_file.write_text("z = 3\n", encoding="utf-8")
    file_link = tmp_path / "link_to_file.py"
    broken_link = tmp_path / "broken_link"
    try:
        file_link.symlink_to(target_file)
        broken_link.symlink_to(tmp_path / "missing_target")
    except OSError:
        pass
    else:
        cfg_links = TraversalConfig(
            root_paths=(file_link, broken_link),
            follow_symlinks=True,
        )
        found = list(_rust_ext.find_files_rs(cfg_links))
        assert [f.path.name for f in found] == ["link_to_file.py"]

    monkeypatch.setattr(
        "findfmt.traversal.ignore._find_git_config_excludes_file",
        lambda _root=None: 12345,
    )
    assert (
        len(
            list(
                _rust_ext.find_files_rs(
                    TraversalConfig(root_paths=(tmp_path,), respect_gitignore=True),
                ),
            ),
        )
        >= 1
    )

    def _git_boom(_root: object = None) -> None:
        msg = "git config boom"
        raise RuntimeError(msg)

    monkeypatch.setattr(
        "findfmt.traversal.ignore._find_git_config_excludes_file",
        _git_boom,
    )
    assert (
        len(
            list(
                _rust_ext.find_files_rs(
                    TraversalConfig(root_paths=(tmp_path,), respect_gitignore=True),
                ),
            ),
        )
        >= 1
    )
    captured: list[OSError] = []
    os_err_root: Any = _BrokenRootPath(
        str(tmp_path / "a_os_err"),
        OSError("nameless error"),
    )
    named_os_err_root: Any = _BrokenRootPath(
        str(tmp_path / "b_named_err"),
        OSError(2, "named error", "/preset/filename"),
    )
    rt_err_root: Any = _BrokenRootPath(
        str(tmp_path / "c_rt_err"),
        RuntimeError("symlink loop"),
    )
    cfg_errs: Any = TraversalConfig(
        root_paths=(os_err_root, named_os_err_root, rt_err_root),
    )
    assert list(_rust_ext.find_files_rs(cfg_errs, on_error=captured.append)) == []
    assert [e.filename for e in captured] == [
        str(tmp_path / "a_os_err"),
        "/preset/filename",
    ]
    val_err_root: Any = _BrokenRootPath(
        str(tmp_path / "val_err"),
        ValueError("unexpected"),
    )
    with pytest.raises(ValueError, match="unexpected"):
        list(_rust_ext.find_files_rs(TraversalConfig(root_paths=(val_err_root,))))


def test_walk_error_callbacks_and_reentrant_borrow_guards(tmp_path: Path) -> None:
    """Cover portable WalkEvent::Error delivery (no callback, re-entrant iter(), and raising callback)."""
    _rust_ext = _load_rust_ext()
    locked_dir = tmp_path / "locked_sub"
    locked_dir.mkdir()
    _lock_unreadable_dir(locked_dir)
    try:
        assert list(_rust_ext.find_files_rs(TraversalConfig(root_paths=(locked_dir,)))) == []
        reentrant_it: Any = None
        reentrant_errors: list[OSError] = []

        def _reentrant_iter_cb(err: OSError) -> None:
            reentrant_errors.append(err)
            with pytest.raises(RuntimeError, match="Already mutably borrowed"):
                iter(reentrant_it)

        reentrant_it = _rust_ext.find_files_rs(
            TraversalConfig(root_paths=(locked_dir,)),
            on_error=_reentrant_iter_cb,
        )
        assert list(reentrant_it) == []
        assert len(reentrant_errors) == 1

        def raise_in_cb(_err: OSError) -> None:
            msg = "abort on error"
            raise RuntimeError(msg)

        with pytest.raises(RuntimeError, match="abort on error"):
            list(
                _rust_ext.find_files_rs(
                    TraversalConfig(root_paths=(locked_dir,)),
                    on_error=raise_in_cb,
                ),
            )
    finally:
        _unlock_unreadable_dir(locked_dir)
