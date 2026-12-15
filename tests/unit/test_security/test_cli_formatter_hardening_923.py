"""Security regression tests for CLI, pager, output sink, and formatter hardening (#923)."""

from __future__ import annotations

import io
import os
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt.cli._pager_stream import _SafeSubprocessPager
from findfmt.cli.terminal import PagerController
from findfmt.formatters.badges import format_tag_badge
from findfmt.formatters.delimited import CsvTableFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter, format_summary_panel
from findfmt.models import FileInfo
from findfmt.utils._safe_which import safe_which
from findfmt.utils.strings import (
    strip_ansi_escapes,
)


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
    for rendered in (
        table_out,
        tree_out,
        csv_table_out,
        badge_out,
        str(panel.renderable),
    ):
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
        patch(
            "shutil.which",
            side_effect=lambda p: p if p.endswith("less.exe") else None,
        ),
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
        patch(
            "findfmt.cli._pager_stream._resolve_pager_command",
            return_value=["/usr/bin/less", "-R"],
        ),
        patch("subprocess.Popen", side_effect=OSError("spawn failed")),
    ):
        _SafeSubprocessPager(buf_err, env={}).show("fallback content\n")

    assert buf_err.getvalue() == "fallback content\n"
    mock_proc = MagicMock()
    buf_ok = io.StringIO()
    ctrl = PagerController(
        pager=True,
        stream=buf_ok,
        env={"PAGER": "less; touch /tmp/pwned"},
    )
    with (
        patch.object(buf_ok, "isatty", return_value=True),
        patch(
            "findfmt.cli._pager_stream._resolve_pager_command",
            return_value=["/usr/bin/less", "-R"],
        ),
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
            patch(
                "findfmt.cli._pager_stream._resolve_pager_command",
                return_value=["/usr/bin/less", "-R"],
            ),
            patch("subprocess.Popen", return_value=cancel_proc),
            pytest.raises(KeyboardInterrupt),
        ):
            _SafeSubprocessPager(io.StringIO(), env={}).show("interrupted\n")

        cancel_proc.terminate.assert_called_once()
        cancel_proc.wait.assert_called_once()
        if stdin_obj is not None:
            stdin_obj.close.assert_called_once()
