"""Regression tests for parser, overflow-bound, config, and tree-markup error boundaries (#898)."""

from __future__ import annotations

import io
from collections.abc import Callable, Iterable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import typer
from rich.console import Console
from typer.testing import CliRunner

from findfmt.cli.main import app
from findfmt.cli.runner import execute_findfmt
from findfmt.core import is_rust_backend_active
from findfmt.exceptions import (
    FindFmtError,
    ParserError,
    TraversalError,
    make_overflow_bound_error,
)
from findfmt.formatters import OutputFormat
from findfmt.formatters._tree_helpers import format_file_label
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers._online_batch import OnlineBatchContext, prepare_entry_target
from findfmt.parsers.engine import _read_lines, ingest_from_file
from findfmt.parsers.flat_parser import ParsedEntry


def test_parser_error_boundaries_for_resolve_and_stdin(tmp_path: Path) -> None:
    """Parser resolve() and stdin I/O/decode failures map to ParserError or confinement skip ([A-15])."""
    entry = ParsedEntry(path_str="sub/file.py")
    ctx_confined = OnlineBatchContext(
        root=tmp_path,
        abspath_root=tmp_path.absolute(),
        resolved_root=tmp_path,
        config=TraversalConfig(
            root_paths=(tmp_path,),
            offline=False,
            allow_outside_root=False,
        ),
        active_classify=lambda *_a, **_k: FileInfo(
            path=tmp_path,
            relative_path=Path("sub/file.py"),
        ),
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
        within, _target, rel, exists = prepare_entry_target(
            entry,
            ctx_confined,
            allow_outside_root=True,
        )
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


def test_overflow_bound_and_build_config_and_tree_markup_error_boundaries(
    tmp_path: Path,
) -> None:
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
        res_limit = runner.invoke(
            app,
            ["--no-config", "--filelimit", huge_val, str(tmp_path)],
        )
        assert res_limit.exit_code == 2
        assert "Error:" in res_limit.stderr
        assert "Traceback" not in res_limit.stderr

    def _invoke(
        finder: Callable[[TraversalConfig], Iterable[FileInfo]] | None = None,
    ) -> None:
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

    for err_to_raise in (
        make_overflow_bound_error("max_depth"),
        OverflowError("bound overflow"),
    ):

        def _raising_finder(
            _cfg: TraversalConfig,
            _err: BaseException = err_to_raise,
        ) -> list[FileInfo]:
            raise _err

        with pytest.raises(typer.Exit) as overflow_exc:
            _invoke(_raising_finder)

        assert overflow_exc.value.exit_code == 2

    with (
        patch(
            "findfmt.cli.runner.build_traversal_config",
            side_effect=FindFmtError("bad config state"),
        ),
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
        label = format_file_label(
            sample,
            "hello.py",
            show_mtime=True,
            time_format=bad_time_fmt,
        )
        buf = io.StringIO()
        Console(file=buf, force_terminal=False, width=120).print(label)
        assert "hello.py" in buf.getvalue()

    res_tree = runner.invoke(
        app,
        ["--no-config", "--tree", "--mtime", "--time-format", "[%Y]", str(tmp_path)],
    )
    assert res_tree.exit_code == 0
    assert "hello.py" in res_tree.stdout
