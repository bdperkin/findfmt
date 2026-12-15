"""Security tests for sanitized diagnostics, bounded TOML parsing, and git config scopes (#924)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import typer
from typer.testing import CliRunner

from findfmt import _fallback, core
from findfmt.cli import app
from findfmt.cli._config_trust import read_bounded_toml_bytes
from findfmt.cli.config_schema import validate_and_convert_config
from findfmt.cli.config_template import format_config_dump
from findfmt.cli.env_config import _parse_env_list, load_env_config
from findfmt.cli.file_config import find_config_file, load_toml_config
from findfmt.cli.output_sink import OutputSink, open_output_sink
from findfmt.models import TraversalConfig
from findfmt.parsers.engine import ingest_from_file
from findfmt.traversal.ignore import (
    _find_git_config_excludes_file,
    find_global_gitignore_path,
)


def _assert_no_raw_terminal_escapes(text: str) -> None:
    """Assert text contains no raw ANSI, C1, or BiDi override control characters."""
    for ch in ("\x1b", "\x9b", "\x9d", "\u202e"):
        assert ch not in text


def test_s12_sanitized_diagnostics(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify config, parser, and output-sink diagnostics sanitize terminal control sequences."""
    hostile_path = Path("bad\x1b]52;c;evil\x07\u202e.toml")
    with pytest.raises(typer.Exit) as exc_missing:
        load_toml_config(hostile_path, is_explicit=True)

    assert exc_missing.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    with pytest.raises(typer.Exit) as exc_unknown:
        validate_and_convert_config({"\x1b[31mbad_key": True}, hostile_path)

    assert exc_unknown.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    with pytest.raises(typer.Exit) as exc_conflict:
        validate_and_convert_config({"tag": ["py"], "tags": ["py"]}, hostile_path)

    assert exc_conflict.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    with pytest.raises(typer.Exit) as exc_val:
        validate_and_convert_config({"max_depth": "\x1b[31mnot_int"}, hostile_path)

    assert exc_val.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    dump = format_config_dump(
        hostile_path,
        {"\x1b[31mkey": "\x9b31mval\u202e"},
        sources={"\x1b[31mkey": "\x1b[32msrc"},
    )
    _assert_no_raw_terminal_escapes(dump)
    root = tmp_path / "parse_root"
    root.mkdir()
    list_file = tmp_path / "paths.txt"
    list_file.write_text("../escape\x1b]52;c;evil\x07\u202e.txt\n", encoding="utf-8")
    assert (
        list(
            ingest_from_file(
                TraversalConfig(root_paths=(root,), from_file=str(list_file)),
            ),
        )
        == []
    )
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    with (
        patch(
            "findfmt.cli.output_sink._resolve_output_target",
            side_effect=OSError("\x1b[31mboom"),
        ),
        pytest.raises(typer.Exit) as exc_open,
    ):
        open_output_sink(tmp_path / "out\x1b[31m.txt")

    assert exc_open.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    staging = tmp_path / "stage.tmp"
    staging.write_text("x", encoding="utf-8")
    sink = OutputSink(
        stream=staging.open("w", encoding="utf-8"),
        temp_path=staging,
        target_path=tmp_path / "dest\x1b[31m.txt",
    )
    with (
        patch("os.replace", side_effect=OSError("\x1b]52;c;evil\x07fail")),
        pytest.raises(typer.Exit) as exc_commit,
    ):
        sink.commit()

    assert exc_commit.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)


def test_s12_bounded_toml_reads_and_recursion_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify bounded TOML reads and RecursionError handling in file_config and env_config."""
    repo = tmp_path / "bounded_repo"
    (repo / ".git").mkdir(parents=True)
    big_pyproject = repo / "pyproject.toml"
    big_pyproject.write_bytes(b"[tool.findfmt]\n" + b"#" * 200)
    with patch(
        "findfmt.cli.file_config.read_bounded_toml_bytes",
        side_effect=lambda p: read_bounded_toml_bytes(p, max_bytes=64),
    ):
        with pytest.raises(typer.Exit) as exc_big:
            load_toml_config(big_pyproject, is_explicit=True)

        assert exc_big.value.exit_code == 2
        assert "exceeds maximum size" in capsys.readouterr().err
        assert find_config_file(cwd=repo) == (big_pyproject.resolve(), False)

    deep_toml = repo / ".findfmt.toml"
    deep_toml.write_text("tags = " + "[" * 2000 + "]" * 2000 + "\n", encoding="utf-8")
    with pytest.raises(typer.Exit) as exc_rec:
        load_toml_config(deep_toml, is_explicit=True)

    assert exc_rec.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)
    with pytest.raises(ValueError, match="invalid TOML list syntax"):
        _parse_env_list("[" * 2000 + "]" * 2000)

    with pytest.raises(ValueError, match="exceeds maximum size"):
        _parse_env_list("[" + ("a," * 600_000) + "]")

    with pytest.raises(typer.Exit) as exc_env:
        load_env_config({"FINDFMT_TAGS": "[" * 2000 + "]" * 2000})

    assert exc_env.value.exit_code == 2
    _assert_no_raw_terminal_escapes(capsys.readouterr().err)


def test_s13_git_config_scopes_and_terminal_prompt_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify global/system git config scopes and GIT_TERMINAL_PROMPT=0 without -C <root>."""
    sys_excl = tmp_path / "sys.ign"
    sys_excl.write_text("*.sys_ign\n", encoding="utf-8")
    monkeypatch.delenv("GIT_CONFIG_NOSYSTEM", raising=False)
    calls: list[tuple[list[str], object]] = []

    def _fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
        env = kwargs.get("env")
        assert isinstance(env, dict)
        calls.append((cmd, env.get("GIT_TERMINAL_PROMPT")))
        if "--global" in cmd:
            return MagicMock(returncode=1, stdout="")

        return MagicMock(returncode=0, stdout=f"{sys_excl}\n")

    with (
        patch("findfmt.traversal.ignore.safe_which", return_value="/usr/bin/git"),
        patch("subprocess.run", side_effect=_fake_run),
    ):
        assert _find_git_config_excludes_file(tmp_path) == sys_excl

    assert len(calls) == 2
    assert calls[0][0] == [
        "/usr/bin/git",
        "config",
        "--global",
        "--includes",
        "--get",
        "core.excludesFile",
    ]
    assert calls[1][0] == [
        "/usr/bin/git",
        "config",
        "--system",
        "--includes",
        "--get",
        "core.excludesFile",
    ]
    assert all(prompt == "0" for _, prompt in calls)
    assert all("-C" not in cmd for cmd, _ in calls)
    for nosys_val in ("1", "2"):
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", nosys_val)
        with (
            patch("findfmt.traversal.ignore.safe_which", return_value="/usr/bin/git"),
            patch(
                "subprocess.run",
                return_value=MagicMock(returncode=1, stdout=""),
            ) as mock_run,
        ):
            assert _find_git_config_excludes_file(tmp_path) is None
            mock_run.assert_called_once()
    # Non-zero numeric vs zero/invalid GIT_CONFIG_NOSYSTEM and XDG fallback when ~/.gitconfig exists
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "0")
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    xdg_dir = tmp_path / "xdg_fallback"
    xdg_cfg = xdg_dir / "git" / "config"
    xdg_cfg.parent.mkdir(parents=True)
    xdg_cfg.write_text(
        f'[core]\n\texcludesFile = "{sys_excl.as_posix()}"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    xdg_calls: list[list[str]] = []

    def _fake_xdg_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        xdg_calls.append(cmd)
        if "--file" in cmd:
            return MagicMock(returncode=0, stdout=f"{sys_excl}\n")

        return MagicMock(returncode=1, stdout="")

    with (
        patch("findfmt.traversal.ignore.safe_which", return_value="/usr/bin/git"),
        patch("subprocess.run", side_effect=_fake_xdg_run),
    ):
        assert _find_git_config_excludes_file(tmp_path) == sys_excl

    assert xdg_calls[1] == [
        "/usr/bin/git",
        "config",
        "--file",
        str(xdg_cfg),
        "--includes",
        "--get",
        "core.excludesFile",
    ]
    # When XDG config exists without core.excludesFile and GIT_CONFIG_NOSYSTEM=0, falls through to --system
    with (
        patch("findfmt.traversal.ignore.safe_which", return_value="/usr/bin/git"),
        patch(
            "subprocess.run",
            return_value=MagicMock(returncode=1, stdout=""),
        ) as mock_fallthrough,
    ):
        assert _find_git_config_excludes_file(tmp_path) is None
        assert mock_fallthrough.call_count == 3
    # When XDG config is absent and GIT_CONFIG_NOSYSTEM is 0, falls through to --system
    xdg_cfg.unlink()
    with (
        patch("findfmt.traversal.ignore.safe_which", return_value="/usr/bin/git"),
        patch(
            "subprocess.run",
            return_value=MagicMock(returncode=1, stdout=""),
        ) as mock_sys_run,
    ):
        assert _find_git_config_excludes_file(tmp_path) is None
        assert mock_sys_run.call_count == 2


@pytest.mark.skipif(shutil.which("git") is None, reason="git binary not available")
def test_s13_repo_local_git_config_ignored_rust_python_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify repo-local .git/config excludesFile/[include] is ignored in Rust and Python."""
    repo = tmp_path / "untrusted_repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    evil_excl = tmp_path / "evil.ign"
    evil_excl.write_text("*.py\n", encoding="utf-8")
    (repo / ".git" / "config").write_text(
        f'[include]\n\tpath = "/nonexistent/evil"\n[core]\n\texcludesFile = "{evil_excl.as_posix()}"\n',
        encoding="utf-8",
    )
    (repo / "keep.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    assert find_global_gitignore_path(repo) is None
    cfg = TraversalConfig(root_paths=(repo,), respect_gitignore=True)
    rs_names = [f.relative_path.name for f in core.find_files(cfg)]
    py_names = [f.relative_path.name for f in _fallback.find_files(cfg)]
    assert rs_names == py_names == ["keep.py"]
    (repo / ".findfmt.toml").write_text("follow_symlinks = true\n", encoding="utf-8")
    monkeypatch.chdir(repo)
    res = CliRunner().invoke(app, [str(repo)])
    assert res.exit_code == 0
    assert "keep.py" in res.stdout
