"""Unit tests for formatter presentation options and CLI presentation flags."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from findfmt.cli.config import build_traversal_config
from findfmt.cli.main import app
from findfmt.formatters import OutputFormat, get_formatter
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.visual import RichTableFormatter, RichTreeFormatter
from findfmt.models import FileInfo

runner = CliRunner()


def test_text_formatter_presentation() -> None:
    """Verify TextFormatter with timestamp, classification, and quoting."""
    info = FileInfo(
        path=Path("/tmp/root/script.sh"),
        relative_path=Path("script.sh"),
        is_executable=True,
        indicator="*",
        mtime=1700000000.0,
    )
    # Classify & quoting
    fmt = TextFormatter(classify=True, quote_name=True)
    out = fmt.format_item(info)
    assert out == '"script.sh"*\n'
    # With timestamps
    fmt_time = TextFormatter(
        show_mtime=True,
        time_format="%Y-%m-%d",
        classify=True,
        quote_name=True,
    )
    out_time = fmt_time.format_item(info)
    assert out_time.startswith("[2023-11-")
    assert out_time.endswith('] "script.sh"*\n')
    # Masking control chars
    bad_info = FileInfo(
        path=Path("/tmp/root/bad\x07file.txt"),
        relative_path=Path("bad\x07file.txt"),
    )
    fmt_mask = TextFormatter(hide_control_chars=True)
    assert fmt_mask.format_item(bad_info) == "bad?file.txt\n"
    # Literal mode without masking
    fmt_literal = TextFormatter(hide_control_chars=False, literal=True)
    assert fmt_literal.format_item(bad_info) == "bad\x07file.txt\n"
    # hide_control_chars active under literal
    fmt_mask_literal = TextFormatter(hide_control_chars=True, literal=True)
    assert fmt_mask_literal.format_item(bad_info) == "bad?file.txt\n"


def test_rich_table_formatter_presentation() -> None:
    """Verify RichTableFormatter columns and row formatting with presentation options."""
    info = FileInfo(
        path=Path("/tmp/root/app.py"),
        relative_path=Path("app.py"),
        tags=frozenset({"python"}),
        mime_type="text/x-python",
        is_executable=True,
        indicator="*",
        mtime=1700000000.0,
        ctime=1700001000.0,
    )
    # Table with modification time
    tbl_mtime = RichTableFormatter(
        show_mtime=True,
        time_format="%Y-%m-%d",
        classify=True,
        quote_name=True,
    )
    rendered_mtime = tbl_mtime.format([info])
    assert "Modified" in rendered_mtime
    assert '"app.py"*' in rendered_mtime
    # Table with status change time
    tbl_ctime = RichTableFormatter(
        show_ctime=True,
        time_format="%Y-%m-%d",
        classify=True,
    )
    rendered_ctime = tbl_ctime.format([info])
    assert "Status Changed" in rendered_ctime
    assert "app.py*" in rendered_ctime


def test_rich_tree_formatter_presentation() -> None:
    """Verify RichTreeFormatter with classification, quoting, and timestamps."""
    info = FileInfo(
        path=Path("/tmp/root/pkg/main.py"),
        relative_path=Path("pkg/main.py"),
        tags=frozenset({"python"}),
        is_executable=True,
        indicator="*",
        mtime=1700000000.0,
    )
    # Tree with classify and quoting
    tree_fmt = RichTreeFormatter(
        classify=True,
        quote_name=True,
        show_mtime=True,
        time_format="%Y-%m-%d",
    )
    rendered = tree_fmt.format([info])
    # Root should be quoted with / indicator
    assert '"."' in rendered
    # Branch should be quoted with / indicator
    assert '"pkg"/' in rendered
    # Leaf should be quoted with * indicator
    assert '"main.py"*' in rendered
    # Label should contain the timestamp
    assert "2023-11-" in rendered


def test_get_formatter_forwarding() -> None:
    """Verify get_formatter passes presentation flags to formatters."""
    fmt_text = get_formatter(
        OutputFormat.TEXT,
        show_mtime=True,
        classify=True,
        quote_name=True,
    )
    assert isinstance(fmt_text, TextFormatter)
    assert fmt_text.show_mtime is True
    assert fmt_text.classify is True
    assert fmt_text.quote_name is True
    fmt_table = get_formatter(
        OutputFormat.TABLE,
        show_ctime=True,
        classify=True,
        quote_name=True,
    )
    assert isinstance(fmt_table, RichTableFormatter)
    assert fmt_table.show_ctime is True
    assert fmt_table.classify is True
    assert fmt_table.quote_name is True
    fmt_tree = get_formatter(
        OutputFormat.TREE,
        show_mtime=True,
        time_format="%Y-%m-%d",
        classify=True,
    )
    assert isinstance(fmt_tree, RichTreeFormatter)
    assert fmt_tree.show_mtime is True
    assert fmt_tree.time_format == "%Y-%m-%d"
    assert fmt_tree.classify is True


def test_cli_config_presentation_options() -> None:
    """Verify build_traversal_config correctly builds TraversalConfig with presentation flags."""
    # -D / mtime
    cfg_mtime = build_traversal_config(
        paths=None,
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        hidden=False,
        follow_symlinks=False,
        dirs_only=False,
        one_file_system=False,
        max_depth=None,
        file_limit=None,
        prune=False,
        pattern=None,
        exclude_pattern=None,
        ignore_case=False,
        match_dirs=False,
        absolute=False,
        relative=False,
        print0=False,
        list_tags=False,
        summary=False,
        output_format="text",
        mtime=True,
        classify=True,
        quote_name=True,
    )
    assert cfg_mtime.show_mtime is True
    assert cfg_mtime.show_ctime is False
    assert cfg_mtime.classify is True
    assert cfg_mtime.quote_name is True
    # --time-format implies -D unless --ctime
    cfg_timefmt = build_traversal_config(
        paths=None,
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        hidden=False,
        follow_symlinks=False,
        dirs_only=False,
        one_file_system=False,
        max_depth=None,
        file_limit=None,
        prune=False,
        pattern=None,
        exclude_pattern=None,
        ignore_case=False,
        match_dirs=False,
        absolute=False,
        relative=False,
        print0=False,
        list_tags=False,
        summary=False,
        output_format="text",
        time_format="%Y-%m-%d",
    )
    assert cfg_timefmt.show_mtime is True
    assert cfg_timefmt.show_ctime is False
    assert cfg_timefmt.time_format == "%Y-%m-%d"
    # --time-format with --ctime keeps show_ctime and does not force show_mtime
    cfg_ctime = build_traversal_config(
        paths=None,
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        hidden=False,
        follow_symlinks=False,
        dirs_only=False,
        one_file_system=False,
        max_depth=None,
        file_limit=None,
        prune=False,
        pattern=None,
        exclude_pattern=None,
        ignore_case=False,
        match_dirs=False,
        absolute=False,
        relative=False,
        print0=False,
        list_tags=False,
        summary=False,
        output_format="text",
        ctime=True,
        time_format="%Y-%m-%d",
    )
    assert cfg_ctime.show_mtime is False
    assert cfg_ctime.show_ctime is True


def test_cli_presentation_flags_execution(tmp_path: Path) -> None:
    """Verify execution of findfmt CLI with presentation flags via CliRunner."""
    (tmp_path / "hello.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (tmp_path / "hello.sh").chmod(0o755)
    # -F / --classify
    res_f = runner.invoke(app, ["-F", str(tmp_path)])
    assert res_f.exit_code == 0
    assert "hello.sh*" in res_f.stdout
    # -Q / --quote-name
    res_q = runner.invoke(app, ["-Q", str(tmp_path)])
    assert res_q.exit_code == 0
    assert '"hello.sh"' in res_q.stdout
    # -F -Q combined
    res_fq = runner.invoke(app, ["-F", "-Q", str(tmp_path)])
    assert res_fq.exit_code == 0
    assert '"hello.sh"*' in res_fq.stdout
    # -D / --mtime
    res_d = runner.invoke(app, ["-D", str(tmp_path)])
    assert res_d.exit_code == 0
    assert "[" in res_d.stdout
    # --ctime
    res_ctime = runner.invoke(app, ["--ctime", str(tmp_path)])
    assert res_ctime.exit_code == 0
    assert "[" in res_ctime.stdout
    # --time-format
    res_tfmt = runner.invoke(app, ["--time-format", "%Y", str(tmp_path)])
    assert res_tfmt.exit_code == 0
    assert "[" in res_tfmt.stdout
    # -q / --hide-control-chars
    res_mask = runner.invoke(app, ["-q", str(tmp_path)])
    assert res_mask.exit_code == 0
    # -N / --literal
    res_lit = runner.invoke(app, ["-N", str(tmp_path)])
    assert res_lit.exit_code == 0
