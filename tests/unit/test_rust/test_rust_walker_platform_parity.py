"""Unicode case-folding, git-config, and Windows cross-volume tests for findfmt._rust_ext (#582)."""

from __future__ import annotations

import string
import sys
from pathlib import Path

import pytest

from findfmt import _fallback
from findfmt.models import TraversalConfig
from tests.unit.test_rust.test_rust_walker_errors import _load_rust_ext


def test_find_files_rs_round4_unicode_case_cmd_mode_and_git_config_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Python re.I equivalences, wide ranges, .cmd DirEntry mode, and GIT_CONFIG parity."""
    rust_ext = _load_rust_ext()
    uni_dir = tmp_path / "uni_case"
    uni_dir.mkdir()
    (uni_dir / "\u017f.txt").write_text("long-s\n", encoding="utf-8")
    (uni_dir / "\u00d7.txt").write_text("times\n", encoding="utf-8")
    (uni_dir / "\u00e0.txt").write_text("a-grave\n", encoding="utf-8")
    (uni_dir / "\u1c8a.txt").write_text("cyrillic\n", encoding="utf-8")
    (uni_dir / "\U00016ebb.txt").write_text("beria\n", encoding="utf-8")
    for pat in ("[a-z].txt", "[\u00c0-\u0531].txt", "\u1c89.txt", "\U00016ea0.txt"):
        cfg_ci = TraversalConfig(
            root_paths=(uni_dir,),
            include_patterns=(pat,),
            ignore_case=True,
        )
        assert list(rust_ext.find_files_rs(cfg_ci)) == list(
            _fallback.find_files(cfg_ci),
        )

    cmd_dir = tmp_path / "cmd_mode"
    cmd_dir.mkdir()
    cmd_file = cmd_dir / "run.cmd"
    cmd_file.write_text("@echo off\r\n", encoding="utf-8")
    for roots in ((cmd_dir,), (cmd_file,)):
        cfg_cmd = TraversalConfig(root_paths=roots)
        assert list(rust_ext.find_files_rs(cfg_cmd)) == list(
            _fallback.find_files(cfg_cmd),
        )

    repo = tmp_path / "git_cfg_repo"
    (repo / ".git").mkdir(parents=True)
    excl_file = tmp_path / "repo_excludes.ign"
    excl_file.write_text("report.txt\n", encoding="utf-8")
    (repo / ".git" / "config").write_text(
        f'[core]\n\texcludesFile = "{excl_file.as_posix()}"\n',
        encoding="utf-8",
    )
    (repo / "report.txt").write_text("visible\n", encoding="utf-8")
    empty_git_cfg = tmp_path / "empty_gitconfig"
    empty_git_cfg.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG", str(empty_git_cfg))
    cfg_git = TraversalConfig(root_paths=(repo,), respect_gitignore=True)
    assert list(rust_ext.find_files_rs(cfg_git)) == list(_fallback.find_files(cfg_git))
    if sys.platform != "win32":
        nl_dir = tmp_path / "nl_anchor"
        nl_dir.mkdir()
        try:
            (nl_dir / "note\n").write_text("1\n", encoding="utf-8")
            (nl_dir / "note\nmore").write_text("2\n", encoding="utf-8")
        except OSError:
            return

        cfg_nl = TraversalConfig(root_paths=(nl_dir,), include_patterns=("note",))
        rs_nl = list(rust_ext.find_files_rs(cfg_nl))
        py_nl = list(_fallback.find_files(cfg_nl))
        assert rs_nl == py_nl
        assert len(rs_nl) == 1


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows multi-volume symlink boundary test",
)
def test_find_files_rs_windows_cross_volume_unfollowed_symlink_parity(
    tmp_path: Path,
) -> None:
    """Verify -x with unfollowed symlink on root volume pointing to another volume matches fallback."""
    rust_ext = _load_rust_ext()
    root_dev = tmp_path.stat().st_dev
    other_target: Path | None = None
    for letter in string.ascii_uppercase:
        drive = Path(f"{letter}:\\")
        try:
            if drive.exists() and drive.stat().st_dev != root_dev:
                other_target = drive
                break
        except OSError:
            continue

    if other_target is None:
        pytest.skip("No secondary volume available on this Windows host")

    link_path = tmp_path / "cross_vol_link"
    try:
        link_path.symlink_to(other_target, target_is_directory=True)
    except OSError:
        pytest.skip("Windows symlink privilege not enabled")

    for follow in (False, True):
        cfg = TraversalConfig(
            root_paths=(tmp_path,),
            one_file_system=True,
            follow_symlinks=follow,
            max_depth=1,
        )
        rs_res = list(rust_ext.find_files_rs(cfg))
        py_res = list(_fallback.find_files(cfg))
        assert rs_res == py_res
        if not follow:
            assert [x.path.name for x in rs_res] == ["cross_vol_link"]
