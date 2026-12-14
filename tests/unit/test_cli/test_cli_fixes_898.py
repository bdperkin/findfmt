"""Regression tests for CLI precedence, argv pre-scanners, --show-config, and error boundaries (#898)."""

from __future__ import annotations

import io
import tomllib
from collections.abc import Callable, Iterable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import typer
from rich.console import Console
from typer.testing import CliRunner

from findfmt.cli._entrypoints_argv import (
    _consume_option,
    _extract_first_positional,
    _has_option,
    extract_config_args,
)
from findfmt.cli.config_template import generate_reference_config
from findfmt.cli.diagnostics import _is_verbose_requested
from findfmt.cli.entrypoints import (
    main_findfilefmt,
    main_findfilemime,
    main_findfiles,
    main_findfmt0,
    main_findshebang,
    main_findsummary,
)
from findfmt.cli.file_config import reset_active_config
from findfmt.cli.main import app
from findfmt.cli.pager import resolve_color_flag, resolve_pager_flag
from findfmt.cli.runner import execute_findfmt
from findfmt.core import is_rust_backend_active
from findfmt.exceptions import FindFmtError, ParserError, TraversalError, make_overflow_bound_error
from findfmt.formatters import OutputFormat
from findfmt.formatters._tree_helpers import format_file_label
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers._online_batch import OnlineBatchContext, prepare_entry_target
from findfmt.parsers.engine import _read_lines, ingest_from_file
from findfmt.parsers.flat_parser import ParsedEntry


def test_generated_reference_config_comments_out_defaults_and_preserves_wrappers(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Saved --generate-config output has no active overrides and preserves all 6 wrappers ([A-08])."""
    ref_text = generate_reference_config()
    assert tomllib.loads(ref_text)["tool"]["findfmt"] == {}

    cfg = tmp_path / "generated.toml"
    cfg.write_text(ref_text, encoding="utf-8")

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".hidden.py").write_text("#!/usr/bin/env python3\nprint('hi')\n", encoding="utf-8")
    (repo / "visible.txt").write_text("ok\n", encoding="utf-8")

    reset_active_config()
    assert main_findfiles(["--config", str(cfg), str(repo)]) == 0
    assert ".hidden.py" in capsys.readouterr().out

    assert main_findfmt0(["--config", str(cfg), str(repo)]) == 0
    out0 = capsys.readouterr().out
    assert "\0" in out0
    assert ".hidden.py" in out0

    assert main_findfilemime(["--config", str(cfg), str(repo)]) == 0
    out_mime = capsys.readouterr().out
    assert ".hidden.py" in out_mime
    assert "[" in out_mime

    assert main_findfilefmt(["python", "--config", str(cfg), str(repo)]) == 0
    assert ".hidden.py" in capsys.readouterr().out

    assert main_findshebang(["python3", "--config", str(cfg), str(repo)]) == 0
    assert ".hidden.py" in capsys.readouterr().out

    assert main_findsummary(["--config", str(cfg), str(repo)]) == 0
    assert "Matched" in capsys.readouterr().err
    reset_active_config()


def test_human_readable_h_does_not_swallow_config_errors(tmp_path: Path) -> None:
    """-h is --human-readable and must not swallow missing/broken --config errors ([A-10])."""
    runner = CliRunner()
    res_missing = runner.invoke(app, ["-h", "--config", str(tmp_path / "nonexistent.toml")])
    assert res_missing.exit_code == 2
    assert "Error:" in res_missing.stderr

    broken = tmp_path / "broken.toml"
    broken.write_text("invalid = = =\n", encoding="utf-8")
    res_broken = runner.invoke(app, ["-h", "--config", str(broken)])
    assert res_broken.exit_code == 2
    assert "Error:" in res_broken.stderr

    res_after_dash = runner.invoke(app, ["--config", str(tmp_path / "nonexistent.toml"), "--", "--help"])
    assert res_after_dash.exit_code == 2
    assert "Error:" in res_after_dash.stderr

    res_opt_val = runner.invoke(
        app,
        ["-o", "--help", "--config", str(tmp_path / "nonexistent.toml")],
    )
    assert res_opt_val.exit_code == 2
    assert "Error:" in res_opt_val.stderr


@pytest.mark.parametrize(
    ("neg_flag", "key"),
    [
        ("--no-tree", "tree"),
        ("--no-json", "json"),
        ("--no-xml", "xml"),
    ],
)
def test_show_config_negated_format_shorthands_do_not_report_enabled(
    tmp_path: Path,
    neg_flag: str,
    key: str,
) -> None:
    """--show-config with --no-tree/--no-json/--no-xml reports key = false, not format = key ([A-16])."""
    runner = CliRunner()
    res = runner.invoke(app, ["--no-config", neg_flag, "--show-config"])
    assert res.exit_code == 0
    assert f'format = "{key}"' not in res.stdout
    assert f"{key} = false  # cli" in res.stdout

    cfg = tmp_path / "fmt.toml"
    cfg.write_text('format = "table"\n', encoding="utf-8")
    res_cfg = runner.invoke(app, ["--config", str(cfg), neg_flag, "--show-config"])
    assert res_cfg.exit_code == 0
    assert 'format = "table"  # config' in res_cfg.stdout
    assert f"{key} = false  # cli" in res_cfg.stdout


def test_argv_prescanners_respect_double_dash_option_values_and_bundles() -> None:
    """Argv pre-scanners respect '--', option values, and bundled short flags ([A-17])."""
    assert _has_option(["-o", "-t", "python"], {"-t", "--tag"}) is False
    assert _has_option(["-o-t", "python"], {"-t", "--tag"}) is False
    assert _has_option(["--output=-t", "python"], {"-t", "--tag"}) is False
    assert _has_option(["--", "-t", "python"], {"-t", "--tag"}) is False
    assert _has_option(["-at", "python", "src"], {"-t", "--tag"}) is True
    assert _has_option(["-atpython", "src"], {"-t", "--tag"}) is True

    assert _consume_option("-ao", "report.txt") == 2
    assert _consume_option("-ao", None) == 1
    assert _consume_option("-aoreport.txt", "python") == 1
    assert _consume_option("-a", "python") == 1
    assert _consume_option("python", "src") == 1
    assert _consume_option("--output", "out.txt") == 2
    assert _consume_option("--output", None) == 1
    assert _consume_option("--output=out.txt", "src") == 1

    assert _extract_first_positional(["-ao", "report.txt", "python", "src"]) == (
        "python",
        ["-ao", "report.txt", "src"],
    )
    assert _extract_first_positional(["-aoreport.txt", "python", "src"]) == (
        "python",
        ["-aoreport.txt", "src"],
    )
    assert _extract_first_positional(["-o", "-t", "python", "src"]) == (
        "python",
        ["-o", "-t", "src"],
    )

    assert extract_config_args(["-o", "--no-config", "--config", "a.toml"]) == ("a.toml", False, False)
    assert extract_config_args(["-ao", "--config", "--show-config"]) == (None, False, True)
    assert extract_config_args(["--", "--no-config"]) == (None, False, False)

    assert resolve_pager_flag(args=["--", "--no-pager"]) is None
    assert resolve_pager_flag(args=["-o", "--no-pager"]) is None
    assert resolve_pager_flag(args=["-P", "--pager"]) is None
    assert resolve_pager_flag(args=["--pager", "--no-pager"]) is False
    assert resolve_pager_flag(args=["--no-pager", "--pager"]) is True

    assert resolve_color_flag(args=["--", "-n"]) is None
    assert resolve_color_flag(args=["-o", "-n"]) is None
    assert resolve_color_flag(args=["-P", "-C"]) is None
    assert resolve_color_flag(args=["-aC"]) is True
    assert resolve_color_flag(args=["-an"]) is False
    assert resolve_color_flag(args=["-aC", "-an"]) is False


def test_is_verbose_requested_does_not_leak_sys_argv_when_ctx_passed() -> None:
    """Explicit ctx in _is_verbose_requested never falls back to global sys.argv ([A-17])."""

    class _DummyCtx:
        def __init__(self, params: dict[str, object] | None = None, obj: object = None) -> None:
            self.params = params or {}
            self.obj = obj

    with patch("sys.argv", ["findfmt", "--verbose"]):
        assert _is_verbose_requested(_DummyCtx(obj={"argv": ["src"]})) is False
        assert _is_verbose_requested(_DummyCtx(obj={"argv": ["--", "--verbose"]})) is False
        assert _is_verbose_requested(_DummyCtx(obj={"argv": ["-o", "--verbose"]})) is False
        assert _is_verbose_requested(_DummyCtx(obj={"argv": "not-a-seq"})) is False
        assert _is_verbose_requested(_DummyCtx()) is False
        assert _is_verbose_requested(None) is True

    with patch("sys.argv", ["findfmt", "--", "--verbose"]):
        assert _is_verbose_requested(None) is False

    with patch("sys.argv", ["findfmt", "-o", "--diagnostics"]):
        assert _is_verbose_requested(None) is False


def test_parser_error_boundaries_for_resolve_and_stdin(tmp_path: Path) -> None:
    """Parser resolve() and stdin I/O/decode failures map to ParserError or confinement skip ([A-15])."""
    entry = ParsedEntry(path_str="sub/file.py")
    ctx_confined = OnlineBatchContext(
        root=tmp_path,
        abspath_root=tmp_path.absolute(),
        resolved_root=tmp_path,
        config=TraversalConfig(root_paths=(tmp_path,), offline=False, allow_outside_root=False),
        active_classify=lambda *_a, **_k: FileInfo(path=tmp_path, relative_path=Path("sub/file.py")),
        allow_rust_batch=False,
    )

    with patch.object(Path, "resolve", side_effect=RuntimeError("symlink loop")):
        assert prepare_entry_target(entry, ctx_confined, allow_outside_root=False)[0] is False

    with patch.object(Path, "resolve", side_effect=OSError("EACCES")):
        assert prepare_entry_target(entry, ctx_confined, allow_outside_root=False)[0] is False

    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "resolve", side_effect=RuntimeError("loop")),
    ):
        within, _target, rel, exists = prepare_entry_target(entry, ctx_confined, allow_outside_root=True)
        assert within is True
        assert rel == Path("sub/file.py")
        assert exists is True

    with patch.object(Path, "exists", side_effect=OSError("ENAMETOOLONG")):
        within_err, _target_err, rel_err, exists_err = prepare_entry_target(
            entry,
            ctx_confined,
            allow_outside_root=True,
        )
        assert within_err is True
        assert rel_err == Path("sub/file.py")
        assert exists_err is False

    failing_stream = MagicMock(spec=io.StringIO)
    failing_stream.read.side_effect = OSError("broken pipe")
    with pytest.raises(ParserError, match="Cannot read input from standard input"):
        _read_lines("-", stream=failing_stream)

    bad_decode_stream = MagicMock(spec=io.StringIO)
    bad_decode_stream.read.side_effect = UnicodeDecodeError(
        "utf-8",
        b"\xff",
        0,
        1,
        "invalid start byte",
    )
    with pytest.raises(ParserError, match="Cannot read input from standard input"):
        _read_lines("-", stream=bad_decode_stream)

    cfg_from_stdin = TraversalConfig(root_paths=(tmp_path,), from_file="-")
    with (
        patch.object(Path, "resolve", side_effect=OSError("unresolvable root")),
        pytest.raises(ParserError, match="Cannot resolve traversal root"),
    ):
        list(ingest_from_file(cfg_from_stdin, input_stream=io.StringIO("a.py\n")))


def test_overflow_bound_and_build_config_and_tree_markup_error_boundaries(tmp_path: Path) -> None:
    """Overflow bounds, build_traversal_config FindFmtError, and bracketed --time-format are safe ([A-15])."""
    overflow = make_overflow_bound_error("max_depth")
    assert isinstance(overflow, OverflowError)
    assert isinstance(overflow, TraversalError)
    assert isinstance(overflow, FindFmtError)

    (tmp_path / "hello.py").write_text("x = 1\n", encoding="utf-8")
    runner = CliRunner()

    if is_rust_backend_active():
        huge_val = str(2**128)
        res_depth = runner.invoke(app, ["--no-config", "-L", huge_val, str(tmp_path)])
        assert res_depth.exit_code == 2
        assert "Error:" in res_depth.stderr
        assert "Traceback" not in res_depth.stderr

        res_limit = runner.invoke(app, ["--no-config", "--filelimit", huge_val, str(tmp_path)])
        assert res_limit.exit_code == 2
        assert "Error:" in res_limit.stderr
        assert "Traceback" not in res_limit.stderr

    def _invoke(finder: Callable[[TraversalConfig], Iterable[FileInfo]] | None = None) -> None:
        execute_findfmt(
            paths=[tmp_path],
            tags=None,
            exclude_tags=None,
            all_tags=False,
            shebang=None,
            no_ignore=False,
            hidden=False,
            follow_symlinks=False,
            output_format=OutputFormat.TEXT,
            print0=False,
            list_tags=False,
            summary=False,
            find_files_func=finder,
        )

    for err_to_raise in (make_overflow_bound_error("max_depth"), OverflowError("bound overflow")):

        def _raising_finder(_cfg: TraversalConfig, _err: BaseException = err_to_raise) -> list[FileInfo]:
            raise _err

        with pytest.raises(typer.Exit) as overflow_exc:
            _invoke(_raising_finder)

        assert overflow_exc.value.exit_code == 2

    with (
        patch("findfmt.cli.runner.build_traversal_config", side_effect=FindFmtError("bad config state")),
        pytest.raises(typer.Exit) as exc_info,
    ):
        _invoke()

    assert exc_info.value.exit_code == 2

    sample = FileInfo(
        path=tmp_path / "hello.py",
        relative_path=Path("hello.py"),
        tags=frozenset({"python"}),
        size_bytes=6,
        mtime=1_700_000_000.0,
    )
    for bad_time_fmt in ("[%Y]", "[red]%Y[/]", "[/%Y"):
        label = format_file_label(sample, "hello.py", show_mtime=True, time_format=bad_time_fmt)
        buf = io.StringIO()
        Console(file=buf, force_terminal=False, width=120).print(label)
        assert "hello.py" in buf.getvalue()

    res_tree = runner.invoke(
        app,
        ["--no-config", "--tree", "--mtime", "--time-format", "[%Y]", str(tmp_path)],
    )
    assert res_tree.exit_code == 0
    assert "hello.py" in res_tree.stdout
