"""Security regression tests for CLI, pager, output sink, and formatter hardening (#923)."""

from __future__ import annotations

import io
import os
import stat
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import docutils.core
import docutils.writers.html5_polyglot
import pytest
import typer

from findfmt.cli._pager_stream import _SafeSubprocessPager
from findfmt.cli.output_sink import open_output_sink
from findfmt.cli.terminal import PagerController
from findfmt.exceptions import FindFmtError
from findfmt.formatters._html_template import DEFAULT_CSP_META, build_href, validate_base_href
from findfmt.formatters.badges import format_tag_badge
from findfmt.formatters.delimited import CsvTableFormatter, sanitize_csv_cell
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.markup import (
    MarkdownFormatter,
    RstFormatter,
    escape_markdown_cell,
    escape_rst_cell,
)
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter, format_summary_panel
from findfmt.models import FileInfo
from findfmt.utils._safe_which import safe_which
from findfmt.utils.hyperlinks import build_file_uri, format_rich_link
from findfmt.utils.strings import format_display_path, format_osc8_link, strip_ansi_escapes


def test_strip_ansi_escapes_fixed_point_and_dcs_apc() -> None:
    """Verify nested escapes cannot reassemble and DCS/SOS/PM/APC sequences are stripped (S-03)."""
    assert "\x1b" not in strip_ansi_escapes("\x1b\x1b[0m]52;c;PAYLOAD\x07")
    assert strip_ansi_escapes("\x1b\x1b[0m]52;c;PAYLOAD\x07") == ""
    assert strip_ansi_escapes("\x9b\x1b[0m31mhello") == "hello"
    assert strip_ansi_escapes("\x1b_Ga=T;data\x1b\\clean") == "clean"
    assert strip_ansi_escapes("\x1bPtmux;payload\x1b\\ok") == "ok"
    nested_dcs = strip_ansi_escapes("\x1bPtmux;\x1b\x1b]52;c;abc\x07\x1b\\")
    assert "\x1b" not in nested_dcs
    assert "52;c;abc" not in nested_dcs
    assert strip_ansi_escapes("\x90dcs-payload\x9c\x9fapc-payload\x9csafe") == "safe"
    assert strip_ansi_escapes("lone\x90\x98\x9b\x9d\x9e\x9fend\x1b") == "loneend"


def test_rich_formatters_sanitize_non_path_fields() -> None:
    """Verify Table, Tree, CSV-Table, badges, and summary strip ANSI and mask BiDi/C1 (S-02)."""
    osc52 = "\x1b]52;c;dGVzdA==\x1b\\"
    bidi = "\u202e"
    hostile = FileInfo(
        path=Path(f"/work/{osc52}evil{bidi}.py"),
        relative_path=Path(f"{osc52}evil{bidi}.py"),
        tags=frozenset({f"{osc52}py{bidi}"}),
        mime_type=f"{osc52}text/x-python{bidi}",
        shebang=f"#!/usr/bin/env {osc52}python3{bidi}",
        owner_user=f"{osc52}alice{bidi}",
        owner_group=f"{osc52}staff{bidi}",
    )

    table_out = RichTableFormatter(
        force_color=False,
        show_user=True,
        show_group=True,
    ).format([hostile])
    tree_out = RichTreeFormatter(
        force_color=False,
        show_user=True,
        show_group=True,
    ).format([hostile])
    csv_table_out = CsvTableFormatter(force_color=False).format([hostile])
    badge_out = format_tag_badge(f"{osc52}python{bidi}")
    panel = format_summary_panel(1, Counter({f"{osc52}python{bidi}": 1}))

    for rendered in (table_out, tree_out, csv_table_out, badge_out, str(panel.renderable)):
        assert "\x1b" not in rendered
        assert "\x9b" not in rendered
        assert bidi not in rendered


def test_safe_which_blocks_relative_and_windows_cwd_lookup() -> None:
    """Verify safe_which ignores relative PATH entries and never searches Windows CWD (S-04)."""
    assert safe_which("git", env={"PATH": ""}) is None
    assert safe_which("git", env={"PATH": f".{os.pathsep}rel/bin"}) is None

    with patch("shutil.which", return_value="/usr/bin/less") as mock_which:
        assert safe_which("/usr/bin/less", env={}) == "/usr/bin/less"
        mock_which.assert_called_once_with("/usr/bin/less")

    win_env = {"PATH": r".;rel\bin;C:\abs\first;C:\abs\second", "PATHEXT": ".EXE;.BAT"}
    with (
        patch("findfmt.utils._safe_which.os.name", "nt"),
        patch("findfmt.utils._safe_which.os.pathsep", ";"),
        patch(
            "shutil.which",
            side_effect=lambda p: p if p.endswith(("second/less.EXE", "second\\less.EXE")) else None,
        ) as mock_win_which,
    ):
        found = safe_which("less", env=win_env)
        assert found is not None
        assert found.endswith("less.EXE")
        called_paths = [call.args[0] for call in mock_win_which.call_args_list]
        assert all(p.startswith("C:\\abs\\") for p in called_paths)

    with (
        patch("findfmt.utils._safe_which.os.name", "nt"),
        patch("findfmt.utils._safe_which.os.pathsep", ";"),
        patch("shutil.which", side_effect=lambda p: p if p.endswith("less.exe") else None),
    ):
        assert safe_which("less.exe", env={"PATH": r"C:\abs\only"}) == r"C:\abs\only\less.exe"

    with (
        patch("findfmt.utils._safe_which.os.name", "posix"),
        patch("findfmt.utils._safe_which.os.pathsep", ":"),
        patch("shutil.which", return_value="/usr/bin/git") as mock_posix_which,
    ):
        assert safe_which("git", env={"PATH": ".:rel:/usr/bin"}) == "/usr/bin/git"
        mock_posix_which.assert_called_once_with("git", path="/usr/bin")

    with (
        patch("findfmt.utils._safe_which.os.name", "nt"),
        patch("findfmt.utils._safe_which.os.pathsep", ";"),
        patch("shutil.which", return_value=None),
    ):
        assert safe_which("missing", env={"PATH": r"C:\abs\only"}) is None


def test_safe_subprocess_pager_avoids_shell_and_handles_fallbacks() -> None:
    """Verify PagerController.display uses _SafeSubprocessPager without shell=True (S-19)."""
    buf = io.StringIO()
    pager = _SafeSubprocessPager(buf, env={"PAGER": ""})
    pager.show("direct content\n")
    assert buf.getvalue() == "direct content\n"

    buf_err = io.StringIO()
    with (
        patch("findfmt.cli._pager_stream._resolve_pager_command", return_value=["/usr/bin/less", "-R"]),
        patch("subprocess.Popen", side_effect=OSError("spawn failed")),
    ):
        _SafeSubprocessPager(buf_err, env={}).show("fallback content\n")

    assert buf_err.getvalue() == "fallback content\n"

    mock_proc = MagicMock()
    buf_ok = io.StringIO()
    ctrl = PagerController(pager=True, stream=buf_ok, env={"PAGER": "less; touch /tmp/pwned"})
    with (
        patch.object(buf_ok, "isatty", return_value=True),
        patch("findfmt.cli._pager_stream._resolve_pager_command", return_value=["/usr/bin/less", "-R"]),
        patch("subprocess.Popen", return_value=mock_proc) as mock_popen,
    ):
        ctrl.display("line1\nline2\n")

    mock_popen.assert_called_once()
    assert mock_popen.call_args.kwargs.get("shell") is not True
    mock_proc.communicate.assert_called_once_with("line1\nline2\n")

    for stdin_obj in (MagicMock(), None):
        cancel_proc = MagicMock()
        cancel_proc.stdin = stdin_obj
        cancel_proc.communicate.side_effect = KeyboardInterrupt
        with (
            patch("findfmt.cli._pager_stream._resolve_pager_command", return_value=["/usr/bin/less", "-R"]),
            patch("subprocess.Popen", return_value=cancel_proc),
            pytest.raises(KeyboardInterrupt),
        ):
            _SafeSubprocessPager(io.StringIO(), env={}).show("interrupted\n")

        cancel_proc.terminate.assert_called_once()
        cancel_proc.wait.assert_called_once()
        if stdin_obj is not None:
            stdin_obj.close.assert_called_once()


def test_rst_formatter_blocks_directives_roles_and_table_breakout() -> None:
    """Verify RstFormatter neutralizes .. include::, roles, and \\| grid breakout (S-05)."""
    hostile_files = [
        FileInfo(
            path=Path("/work/.. include:: /etc/passwd"),
            relative_path=Path(".. include:: /etc/passwd"),
            tags=frozenset({":raw-html:`<script>`"}),
            shebang="  .. raw:: html",
        ),
        FileInfo(
            path=Path("/work/foo\\|bar"),
            relative_path=Path("foo\\|bar"),
            tags=frozenset({"ref_"}),
            shebang="===",
        ),
    ]
    assert escape_rst_cell(".. include:: /etc/passwd").startswith("\\..")
    assert escape_rst_cell("  === ").startswith("  \\===")
    assert escape_rst_cell("dir_a/first.py") == "dir_a/first.py"
    assert escape_rst_cell("ref_") == "ref\\_"

    for style in ("grid", "simple"):
        rst_out = RstFormatter(table_style=style).format(hostile_files)
        html_bytes = docutils.core.publish_string(
            rst_out,
            writer=docutils.writers.html5_polyglot.Writer(),
            settings_overrides={"halt_level": 2, "report_level": 2},
        )
        rendered = html_bytes.decode("utf-8")
        assert 'class="system-message"' not in rendered
        assert ".. include::" in rendered
        assert "passwd" in rendered


def test_html_formatter_validates_base_href_and_emits_csp(tmp_path: Path) -> None:
    """Verify HtmlFormatter rejects dangerous URI schemes and adds CSP header (S-06)."""
    for bad_href in (
        "javascript:alert(1)",
        "  JaVaScRiPt:alert(1)",
        "\x01javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
    ):
        with pytest.raises(FindFmtError):
            validate_base_href(bad_href)

        with pytest.raises(FindFmtError):
            HtmlFormatter(base_href=bad_href)

        with pytest.raises(FindFmtError):
            build_href(bad_href, Path("a.py"))

    assert validate_base_href(None) is None
    assert validate_base_href("") == ""
    assert validate_base_href("https://example.com/files") == "https://example.com/files"
    assert build_href("docs/", Path("a.py")) == "docs/a.py"

    sample = FileInfo(path=tmp_path / "a.py", relative_path=Path("a.py"), tags=frozenset({"python"}))
    default_html = HtmlFormatter().format([sample])
    assert DEFAULT_CSP_META.strip() in default_html

    stream_buf = io.StringIO()
    HtmlFormatter().stream([sample], stream_buf)
    assert DEFAULT_CSP_META.strip() in stream_buf.getvalue()

    custom_html = HtmlFormatter(intro="<p>hi</p>").format([sample])
    assert "Content-Security-Policy" not in custom_html


def test_markdown_and_csv_injection_hardening() -> None:
    """Verify Markdown escapes links/images (S-21) and CSV blocks leading-space/LF bypasses (S-22)."""
    md_cell = escape_markdown_cell("![track](https://evil.example/a.png) [phish](javascript:alert(1))")
    assert md_cell.startswith("\\!\\[track\\]")
    assert "\\[phish\\]" in md_cell

    md_file = FileInfo(
        path=Path("/work/![img](https://evil.example/p.png)"),
        relative_path=Path("![img](https://evil.example/p.png)"),
        tags=frozenset({"text"}),
    )
    assert "\\!\\[img\\]" in MarkdownFormatter().format([md_file])

    for payload in ("\n=1+1", " =cmd|' /C calc'!A0", "  +1+1", "\v@SUM(1,1)", "\f-1"):
        assert sanitize_csv_cell(payload) == f"'{payload}"

    assert sanitize_csv_cell("  normal text") == "  normal text"


def test_hyperlink_component_hardening() -> None:
    """Verify hyperlink schema validation, BiDi stripping, and Rich/OSC-8 escaping (S-25)."""
    assert build_file_uri("/work/a.py", schema="123bad://") == "file:///work/a.py"
    assert "\u202e" not in build_file_uri("/work/a.py", authority="host\u202ename")
    assert "\u202e" not in format_osc8_link("a.py", "file:///work/\u202ea.py")

    rich_link = format_rich_link("click", "file:///a b'c\"[red]\u202e")
    assert rich_link == "[link=file:///a%20b%27c%22%5Bred%5D]click[/link]"

    osc_rich = format_display_path(
        "app.py",
        hyperlink=True,
        uri="file://[red]/app.py",
        escape_markup=True,
    )
    assert "%5Bred%5D" in osc_rich


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions and UID checks")
def test_output_sink_rejects_foreign_symlink_and_masks_special_mode_bits(tmp_path: Path) -> None:
    """Verify output_sink rejects foreign-owned symlinks and masks SUID/SGID bits until commit (S-10/S-27)."""
    dest = tmp_path / "dest.txt"
    dest.write_text("old\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(dest)

    with (
        patch("findfmt.cli.output_sink._get_effective_uid", return_value=999_999),
        pytest.raises(
            typer.Exit,
        ) as exc,
    ):
        open_output_sink(link)

    assert exc.value.exit_code == 2

    with (
        patch("findfmt.cli.output_sink._get_effective_uid", return_value=None),
        open_output_sink(link) as sink_no_uid,
    ):
        sink_no_uid.stream.write("no-uid\n")

    assert dest.read_text(encoding="utf-8") == "no-uid\n"

    real_lstat = dest.lstat()
    fake_lstat = os.stat_result(
        (
            stat.S_IFREG | 0o4750,
            real_lstat.st_ino,
            real_lstat.st_dev,
            real_lstat.st_nlink,
            real_lstat.st_uid,
            real_lstat.st_gid,
            real_lstat.st_size,
            real_lstat.st_atime,
            real_lstat.st_mtime,
            real_lstat.st_ctime,
        ),
    )
    with patch.object(Path, "lstat", return_value=fake_lstat):
        sink = open_output_sink(dest)

    assert sink.temp_path is not None
    assert stat.S_IMODE(sink.temp_path.stat().st_mode) == 0o600
    sink.stream.write("updated\n")
    sink.commit()
    sink.close()
    assert stat.S_IMODE(dest.stat().st_mode) == 0o750
