"""Unit tests for command wrappers, option consumption, and specialized entry points."""

from __future__ import annotations

import runpy
import sys
import types
import typing
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import typer

from findfmt.cli import app
from findfmt.cli.entrypoints import (
    _OPTIONS_WITH_VALUE,
    _consume_option,
    _extract_first_positional,
    _has_option,
    main,
    main_findfilefmt,
    main_findfilemime,
    main_findfiles,
    main_findfmt0,
    main_findshebang,
    main_findsummary,
)
from findfmt.cli.file_config import reset_active_config
from tests.unit.conftest import REPO_ROOT


def _click_value_options() -> list[str]:
    cmd = typer.main.get_command(app)
    return sorted(
        opt
        for param in cmd.params
        if getattr(param, "is_flag", None) is False
        for opt in (*param.opts, *param.secondary_opts)
    )


def test_has_option():
    assert _has_option(["-t", "python"], {"-t", "--type", "--tag"})
    assert _has_option(["-tpython"], {"-t", "--type", "--tag"})
    assert _has_option(["--tag=python"], {"-t", "--type", "--tag"})
    assert not _has_option(["--shebang", "bash"], {"-t", "--type", "--tag"})
    assert not _has_option(["--", "-t", "python"], {"-t", "--type", "--tag"})


def test_consume_option():
    assert _consume_option("-t", "python") == 2
    assert _consume_option("-t", None) == 1
    assert _consume_option("--hidden", "python") == 1
    assert _consume_option("-t=python", "src/") == 1


def test_extract_first_positional():
    assert _extract_first_positional([]) == (None, [])
    assert _extract_first_positional(["python"]) == ("python", [])
    assert _extract_first_positional(["python", "src/"]) == ("python", ["src/"])
    assert _extract_first_positional(["--hidden", "python", "src/"]) == (
        "python",
        ["--hidden", "src/"],
    )
    assert _extract_first_positional(["--exclude", "test", "python", "src/"]) == (
        "python",
        ["--exclude", "test", "src/"],
    )
    assert _extract_first_positional(["--", "python", "src/"]) == (
        None,
        ["--", "python", "src/"],
    )
    assert _extract_first_positional(["--", "--weird", "src/"]) == (
        None,
        ["--", "--weird", "src/"],
    )
    assert _extract_first_positional(["python", "--", "-weird"]) == (
        "python",
        ["--", "-weird"],
    )


def test_cli_main_wrapper(sample_repo: Path):
    assert main([str(sample_repo), "-t", "python"]) == 0
    assert main(["--nonexistent-flag-xyz"]) != 0


def test_main_module():
    with patch("sys.argv", ["findfmt", "--version"]):
        with pytest.raises(SystemExit) as exc_info:
            runpy.run_module("findfmt.__main__", run_name="__main__")

        assert exc_info.value.code == 0

        with pytest.raises(SystemExit) as cli_exc_info:
            runpy.run_path(
                str(REPO_ROOT / "src" / "findfmt" / "cli" / "main.py"),
                run_name="__main__",
            )

        assert cli_exc_info.value.code == 0


def test_main_findfiles(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = main_findfiles([str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert ".config/settings.yaml" in normalized

    help_code = main_findfiles(["--help"])
    assert help_code == 0

    with patch("sys.argv", ["findfiles", str(sample_repo)]):
        assert main_findfiles() == 0


def test_main_findfilemime(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = main_findfilemime([str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert ".config/settings.yaml" in normalized
    assert "yaml" in normalized

    help_code = main_findfilemime(["--help"])
    assert help_code == 0


def test_main_findfilefmt(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    # Positional tag
    exit_code = main_findfilefmt(["python", str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert "src/app.py" in normalized
    assert ".config/settings.yaml" not in normalized

    # Explicit flag
    exit_code = main_findfilefmt(["-t", "yaml", str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert ".config/settings.yaml" in normalized

    # No arguments (lists all in current directory)
    with patch("sys.argv", ["findfilefmt"]):
        assert main_findfilefmt([]) == 0

    # sys.argv fallback
    with patch("sys.argv", ["findfilefmt", "python", str(sample_repo)]):
        assert main_findfilefmt() == 0

    help_code = main_findfilefmt(["--help"])
    assert help_code == 0


def test_main_findshebang(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    # Positional interpreter
    exit_code = main_findshebang(["bash", str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert "scripts/runner.sh" in normalized
    assert "scripts/mytool" not in normalized

    # Explicit flag
    exit_code = main_findshebang(["--shebang", "python", str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    normalized = captured.out.replace("\\", "/")
    assert "scripts/mytool" in normalized

    # No positional interpreter
    exit_code = main_findshebang([str(sample_repo)])
    assert exit_code == 0

    # sys.argv fallback
    with patch("sys.argv", ["findshebang", "bash", str(sample_repo)]):
        assert main_findshebang() == 0

    help_code = main_findshebang(["--help"])
    assert help_code == 0


def test_main_findfmt0(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = main_findfmt0([str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "\0" in captured.out
    normalized = captured.out.replace("\\", "/")
    assert ".config/settings.yaml\0" in normalized

    help_code = main_findfmt0(["--help"])
    assert help_code == 0


def test_main_findsummary(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = main_findsummary([str(sample_repo)])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "--- findfmt summary ---" in captured.err
    assert "Matched files:" in captured.err

    help_code = main_findsummary(["--help"])
    assert help_code == 0


def test_wrappers_error_exit_code():
    assert main_findfiles(["--nonexistent-flag"]) != 0
    assert main_findfilemime(["--nonexistent-flag"]) != 0
    assert main_findfilefmt(["--nonexistent-flag"]) != 0
    assert main_findshebang(["--nonexistent-flag"]) != 0
    assert main_findfmt0(["--nonexistent-flag"]) != 0
    assert main_findsummary(["--nonexistent-flag"]) != 0


def test_wrapper_default_overrides(sample_repo: Path, capsys: pytest.CaptureFixture[str]):
    assert main_findfiles(["--no-hidden", str(sample_repo)]) == 0
    captured = capsys.readouterr()
    assert ".config/settings.yaml" not in captured.out

    assert main_findsummary(["--no-summary", str(sample_repo)]) == 0
    captured = capsys.readouterr()
    assert "--- findfmt summary ---" not in captured.err

    assert main_findfmt0(["--no-print0", str(sample_repo)]) == 0
    captured = capsys.readouterr()
    assert "\0" not in captured.out

    assert main_findfilemime(["--no-list-tags", str(sample_repo)]) == 0
    captured = capsys.readouterr()
    assert "[" not in captured.out


def test_systemexit_string_maps_to_1():
    """Verify wrapper entrypoint maps SystemExit with message string to exit code 1."""
    with patch("typer.main.get_command") as mock_get_cmd:
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = SystemExit("fatal error")
        mock_get_cmd.return_value = mock_cmd
        assert main(["."]) == 1
        assert main_findfiles(["."]) == 1

    with patch("typer.main.get_command") as mock_get_cmd:
        mock_cmd = MagicMock()
        mock_cmd.main.side_effect = SystemExit(None)
        mock_get_cmd.return_value = mock_cmd
        assert main(["."]) == 0


@pytest.mark.parametrize(
    "case",
    [
        (main_findfiles, [], "hidden = false\n", "FINDFMT_HIDDEN", ["--no-hidden"], ".config/settings.yaml"),
        (
            main_findfilemime,
            [],
            "hidden = false\nlist_tags = false\n",
            "FINDFMT_LIST_TAGS",
            ["--no-list-tags"],
            "[",
        ),
        (
            main_findfilefmt,
            ["yaml"],
            "hidden = false\n",
            "FINDFMT_HIDDEN",
            ["--no-hidden"],
            ".config/settings.yaml",
        ),
        (main_findshebang, ["bash"], "hidden = false\n", "FINDFMT_HIDDEN", ["--no-hidden"], ".hidden.sh"),
        (main_findfmt0, [], "hidden = false\nprint0 = false\n", "FINDFMT_PRINT0", ["--no-print0"], "\0"),
        (
            main_findsummary,
            [],
            "hidden = false\nsummary = false\n",
            "FINDFMT_SUMMARY",
            ["--no-summary"],
            "Matched",
        ),
    ],
)
def test_wrapper_config_and_cli_precedence(
    sample_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[Any, list[str], str, str, list[str], str],
) -> None:
    """Verify precedence: config file < wrapper defaults < env < CLI flags (#898)."""
    wrapper, args, cfg_text, env_var, cli_neg_flags, token = case
    (sample_repo / ".hidden.sh").write_text("#!/bin/bash\necho hi\n", encoding="utf-8")
    reset_active_config()
    cfg = tmp_path / "c.toml"
    cfg.write_text(cfg_text, encoding="utf-8")

    # Wrapper defaults preserve defining flags above config-file defaults
    assert wrapper([*args, "--config", str(cfg), str(sample_repo)]) == 0
    captured = capsys.readouterr()
    assert token in (captured.out + captured.err).replace("\\", "/")

    assert wrapper(["--config", str(cfg), "--show-config"]) == 0
    show_out = capsys.readouterr().out
    assert f"Active configuration: {cfg}" in show_out
    assert "hidden = true  # default" in show_out

    # FINDFMT_* environment variable overrides wrapper defaults
    monkeypatch.setenv(env_var, "false")
    assert wrapper([*args, "--config", str(cfg), str(sample_repo)]) == 0
    env_captured = capsys.readouterr()
    assert token not in (env_captured.out + env_captured.err).replace("\\", "/")
    monkeypatch.delenv(env_var)

    # Explicit CLI negation flags override wrapper defaults
    assert wrapper([*args, "--config", str(cfg), *cli_neg_flags, str(sample_repo)]) == 0
    cli_captured = capsys.readouterr()
    assert token not in (cli_captured.out + cli_captured.err).replace("\\", "/")
    reset_active_config()


def test_version_and_platform_import_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise <3.12 typing_extensions and POSIX ImportError shims across src and tools."""
    root = REPO_ROOT
    monkeypatch.setitem(sys.modules, "typing_extensions", typing)
    monkeypatch.setattr(typing, "override", getattr(typing, "override", lambda f: f), raising=False)
    for ver in ((3, 11, 0, "final", 0), (3, 12, 0, "final", 0)):
        monkeypatch.setattr(sys, "version_info", ver)
        for top in ("src/findfmt", "tools"):
            for path in sorted((root / top).rglob("*.py")):
                if "sys.version_info >= (3, 12):" in path.read_text(encoding="utf-8"):
                    runpy.run_path(str(path), run_name="_shim")

    meta_path = str(root / "src" / "findfmt" / "metadata.py")
    bench_path = str(root / "tools" / "benchmark_runner.py")
    for mod_name in ("pwd", "grp", "resource"):
        monkeypatch.setitem(sys.modules, mod_name, None)

    ns_missing = runpy.run_path(meta_path, run_name="_shim")
    assert ns_missing["pwd"] is None
    assert ns_missing["grp"] is None
    assert runpy.run_path(bench_path, run_name="_shim")["resource"] is None

    for mod_name in ("pwd", "grp", "resource"):
        monkeypatch.setitem(sys.modules, mod_name, types.ModuleType(mod_name))

    ns_present = runpy.run_path(meta_path, run_name="_shim")
    assert ns_present["pwd"] is not None
    assert ns_present["grp"] is not None
    assert runpy.run_path(bench_path, run_name="_shim")["resource"] is not None


def test_wrapper_option_list_matches_click_command() -> None:
    """Guard that _OPTIONS_WITH_VALUE equals the Click command's non-flag options (#319)."""
    assert set(_click_value_options()) == _OPTIONS_WITH_VALUE


@pytest.mark.parametrize(
    ("wrapper", "target_flag", "own_flags"),
    [
        (main_findfilefmt, "--tag", {"-t", "--type", "--tag"}),
        (main_findshebang, "--shebang", {"--shebang"}),
    ],
)
@pytest.mark.parametrize("form", ["separate", "attached"])
@pytest.mark.parametrize("flag", _click_value_options())
def test_wrapper_respects_all_value_options(
    wrapper: Any,
    target_flag: str,
    own_flags: set[str],
    form: str,
    flag: str,
) -> None:
    """Every value-taking option preserves the intended positional tag/shebang (#319)."""
    opt_tokens = (
        ([f"{flag}=optval"] if flag.startswith("--") else [f"{flag}optval"])
        if form == "attached"
        else [flag, "optval"]
    )
    with patch("findfmt.cli.entrypoints._invoke_with_defaults", return_value=0) as mock_invoke:
        assert wrapper([*opt_tokens, "intended_pos", "src"]) == 0

    forwarded = mock_invoke.call_args.kwargs["argv"]
    if flag in own_flags:
        assert forwarded == [*opt_tokens, "intended_pos", "src"]
    else:
        assert forwarded == [target_flag, "intended_pos", *opt_tokens, "src"]


def test_wrapper_handles_attached_short_option(
    sample_repo: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Attached -tpython and --tag=python are detected as explicit tags without dropping paths."""
    for flag_token in ("-tpython", "--tag=python"):
        assert main_findfilefmt([flag_token, str(sample_repo)]) == 0
        out = capsys.readouterr().out.replace("\\", "/")
        assert "src/app.py" in out
        assert ".config/settings.yaml" not in out


def test_wrapper_output_option_does_not_create_stray_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """findfilefmt -o report.txt text writes report.txt and does not create ./text (#319)."""
    (tmp_path / "sample.txt").write_text("hello\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main_findfilefmt(["-o", "report.txt", "text"]) == 0
    assert (tmp_path / "report.txt").is_file()
    assert "sample.txt" in (tmp_path / "report.txt").read_text(encoding="utf-8")
    assert not (tmp_path / "text").exists()
