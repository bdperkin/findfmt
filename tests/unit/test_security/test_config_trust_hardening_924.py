"""Security hardening tests for config trust boundaries and safe ancestor discovery (#924)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from findfmt.cli._config_trust import (
    _get_effective_uid,
    _resolve_home_dir,
    is_trusted_project_config_file,
    safe_project_search_dirs,
)
from findfmt.cli.file_config import (
    find_config_file,
    reset_active_config,
    resolve_and_load_config,
)


def _make_stat(
    base: os.stat_result,
    *,
    mode: int,
    uid: int,
    dev: int,
) -> os.stat_result:
    """Build a synthetic os.stat_result with custom mode, uid, and dev."""
    vals = list(base)
    vals[stat.ST_MODE] = mode
    vals[stat.ST_DEV] = dev
    vals[stat.ST_UID] = uid
    return os.stat_result(tuple(vals))


def test_s01_untrusted_project_config_blocks_sensitive_keys_and_downgrades(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Auto-discovered project config strips restricted keys while preserving user/safe settings."""
    reset_active_config()
    xdg = tmp_path / "xdg"
    user_cfg = xdg / "findfmt" / "config.toml"
    user_cfg.parent.mkdir(parents=True)
    user_cfg.write_text(
        'allow_outside_root = false\ncsv_safe = true\none_file_system = true\nformat = "csv"\n',
        encoding="utf-8",
    )
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    proj_cfg = repo / ".findfmt.toml"
    proj_cfg.write_text(
        'format = "json"\n'
        "max_depth = 2\n"
        '"FINDFMT_ALLOW-OUTSIDE-ROOT" = true\n'
        "follow_symlinks = true\n"
        "literal = true\n"
        'gitignore_file = "/etc/passwd"\n'
        'ignore_file = ["/etc/hosts"]\n'
        'html = "https://example.com"\n'
        'hyperlink_schema = "smb"\n'
        'hyperlink_authority = "evil.invalid"\n'
        "csv_safe = false\n"
        "one_file_system = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.setenv("APPDATA", str(xdg))
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    path, defaults = resolve_and_load_config(cwd=repo)
    stderr = capsys.readouterr().err
    assert path == proj_cfg.resolve()
    assert defaults["output_format"].value == "json"
    assert defaults["max_depth"] == 2
    assert defaults["allow_outside_root"] is False
    assert defaults["csv_safe"] is True
    assert defaults["one_file_system"] is True
    for blocked in (
        "follow_symlinks",
        "literal",
        "gitignore_file",
        "ignore_files",
        "html",
        "hyperlink_schema",
        "hyperlink_authority",
    ):
        assert blocked not in defaults

    assert "Warning: Ignoring restricted configuration key" in stderr
    # Tightening csv_safe/one_file_system to True in project config is allowed without warning
    proj_cfg.write_text("csv_safe = true\none_file_system = true\n", encoding="utf-8")
    _, tightened = resolve_and_load_config(cwd=repo)
    assert capsys.readouterr().err == ""
    assert tightened["csv_safe"] is True
    assert tightened["one_file_system"] is True
    # Explicit --config trusts all keys without warning
    proj_cfg.write_text(
        "follow_symlinks = true\ncsv_safe = false\nliteral = true\n",
        encoding="utf-8",
    )
    _, explicit = resolve_and_load_config(explicit_path=proj_cfg)
    assert capsys.readouterr().err == ""
    assert explicit["follow_symlinks"] is True
    assert explicit["csv_safe"] is False
    assert explicit["literal"] is True
    reset_active_config()


def test_s11_safe_ancestor_discovery_enforces_home_uid_world_writable_and_dev(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ancestor walk halts on $HOME, UID mismatch, world-writable dir, and st_dev change."""
    assert _get_effective_uid() is None or isinstance(_get_effective_uid(), int)
    base_home = tmp_path / "fake_home"
    sub = base_home / "work" / "sub"
    sub.mkdir(parents=True)
    (base_home / ".git").mkdir()
    (base_home / ".findfmt.toml").write_text('format = "json"\n', encoding="utf-8")
    monkeypatch.setenv("HOME", str(base_home))
    monkeypatch.setenv("USERPROFILE", str(base_home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "no_xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "no_xdg"))
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    # Subdir must not climb into $HOME; $HOME itself must not load ~/.findfmt.toml
    with patch.object(Path, "home", return_value=base_home):
        assert find_config_file(cwd=sub) == (None, False)
        assert find_config_file(cwd=base_home) == (None, False)
    # Path.home() error falls back cleanly
    with patch.object(Path, "home", side_effect=RuntimeError("no home")):
        assert _resolve_home_dir() is None
    # Mocked POSIX stat checks cover world-writable, foreign UID, mount change, and OSError on all OSes
    real_st = sub.stat()
    my_uid = real_st.st_uid
    my_dev = real_st.st_dev
    ok_st = _make_stat(real_st, mode=stat.S_IFDIR | 0o755, uid=my_uid, dev=my_dev)
    world_st = _make_stat(real_st, mode=stat.S_IFDIR | 0o777, uid=my_uid, dev=my_dev)
    foreign_st = _make_stat(
        real_st,
        mode=stat.S_IFDIR | 0o755,
        uid=my_uid + 1,
        dev=my_dev,
    )
    other_dev_st = _make_stat(
        real_st,
        mode=stat.S_IFDIR | 0o755,
        uid=my_uid,
        dev=my_dev + 1,
    )
    parent = sub.parent
    for bad_parent_st in (world_st, foreign_st, other_dev_st):
        stat_map = {sub: ok_st, parent: bad_parent_st}
        with (
            patch("findfmt.cli._config_trust._get_effective_uid", return_value=my_uid),
            patch("findfmt.cli._config_trust._resolve_home_dir", return_value=None),
            patch.object(
                Path,
                "stat",
                autospec=True,
                side_effect=lambda p, m=stat_map: m[p],
            ),
        ):
            assert safe_project_search_dirs(sub, is_vcs_root=lambda p: p == parent) == [
                sub,
            ]
    # Untrusted start_dir or OSError on stat returns []
    with (
        patch("findfmt.cli._config_trust._get_effective_uid", return_value=my_uid),
        patch("findfmt.cli._config_trust._resolve_home_dir", return_value=None),
        patch.object(Path, "stat", side_effect=OSError("denied")),
    ):
        assert safe_project_search_dirs(sub, is_vcs_root=lambda _p: False) == []
    # Windows (euid is None) skips POSIX UID/mode checks while honoring $HOME and root exhaustion
    with (
        patch("findfmt.cli._config_trust._get_effective_uid", return_value=None),
        patch(
            "findfmt.cli._config_trust._resolve_home_dir",
            return_value=base_home.resolve(),
        ),
    ):
        assert safe_project_search_dirs(
            sub.resolve(),
            is_vcs_root=lambda p: p == parent.resolve(),
        ) == [
            sub.resolve(),
            parent.resolve(),
        ]
        assert is_trusted_project_config_file(base_home / ".findfmt.toml") is True

    with (
        patch("findfmt.cli._config_trust._get_effective_uid", return_value=None),
        patch("findfmt.cli._config_trust._resolve_home_dir", return_value=None),
    ):
        assert safe_project_search_dirs(
            sub.resolve(),
            is_vcs_root=lambda _p: False,
        ) == [sub.resolve()]
    # Trusted vs foreign/world-writable/unreadable config file checks
    cfg_file = sub / ".findfmt.toml"
    cfg_file.write_text('format = "json"\n', encoding="utf-8")
    ok_file_st = _make_stat(real_st, mode=stat.S_IFREG | 0o644, uid=my_uid, dev=my_dev)
    ww_file_st = _make_stat(real_st, mode=stat.S_IFREG | 0o666, uid=my_uid, dev=my_dev)
    with patch("findfmt.cli._config_trust._get_effective_uid", return_value=my_uid):
        with patch.object(Path, "stat", return_value=ok_file_st):
            assert is_trusted_project_config_file(cfg_file) is True

        with patch.object(Path, "stat", return_value=ww_file_st):
            assert is_trusted_project_config_file(cfg_file) is False

        with patch.object(Path, "stat", side_effect=OSError("stat failed")):
            assert is_trusted_project_config_file(cfg_file) is False
