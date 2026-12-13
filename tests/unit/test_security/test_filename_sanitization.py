"""Security audit and regression tests for untrusted filenames and terminal escape sanitization."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from findfmt import (
    build_file_uri,
    format_display_path,
    format_hyperlink,
    format_osc8_link,
    format_rich_link,
    mask_control_characters,
    strip_ansi_escapes,
)
from findfmt.cli import app, terminal
from findfmt.utils import hyperlinks, strings

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


def test_strip_ansi_escapes_csi_and_osc() -> None:
    """Verify strip_ansi_escapes eliminates CSI, OSC, and auxiliary escape sequences."""
    # 7-bit CSI color and cursor
    csi_colored = "\x1b[31;1mtoxic_file\x1b[0m.txt"
    assert strip_ansi_escapes(csi_colored) == "toxic_file.txt"

    csi_cursor = "\x1b[2J\x1b[Hrootkit.sh"
    assert strip_ansi_escapes(csi_cursor) == "rootkit.sh"

    # 7-bit OSC window title and clipboard
    osc_title = "\x1b]0;Spoofed Title\x07malicious.bin"
    assert strip_ansi_escapes(osc_title) == "malicious.bin"

    osc_st = "\x1b]2;Evil Terminal Title\x1b\\payload.py"
    assert strip_ansi_escapes(osc_st) == "payload.py"

    # 8-bit C1 CSI and OSC
    c1_csi = "\x9b31mred_c1\x9b0m.dat"
    assert strip_ansi_escapes(c1_csi) == "red_c1.dat"

    c1_osc = "\x9d0;C1 Title\x07c1_osc.bin"
    assert strip_ansi_escapes(c1_osc) == "c1_osc.bin"

    c1_osc_st = "\x9d0;C1 Title\x9cc1_osc_term.bin"
    assert strip_ansi_escapes(c1_osc_st) == "c1_osc_term.bin"

    # 7-bit 2-character / Fe sequences
    fe_seq = "\x1b(Bcharset\x1b=keypad\x1b7save\x1b8restore"
    assert strip_ansi_escapes(fe_seq) == "charsetkeypadsaverestore"

    # Clean string passthrough
    clean = "regular-filename_01.txt"
    assert strip_ansi_escapes(clean) == clean


def test_mask_control_characters_c0_del_c1() -> None:
    """Verify mask_control_characters masks C0, DEL, and C1 controls while preserving Unicode."""
    # C0 control characters (0-31)
    c0_text = "start\x00\x07\x08\r\n\x1bend"
    assert mask_control_characters(c0_text) == "start??????end"

    # Delete character 127
    del_text = "file\x7fdel.txt"
    assert mask_control_characters(del_text) == "file?del.txt"

    # C1 control characters (128-159)
    c1_text = "c1_\x80\x90\x9b\x9d\x9f_end"
    assert mask_control_characters(c1_text) == "c1_?????_end"

    # Printable Latin-1 and Unicode above 159 remain untouched
    unicode_text = "café \u2713 \u00a0 \u20ac"
    assert mask_control_characters(unicode_text) == unicode_text


def test_format_display_path_default_sanitization() -> None:
    """Verify format_display_path cleans untrusted filenames by default and respects --literal."""
    toxic_name = "\x1b[31;1m\x1b]0;Title\x07bad\x00\r\nfile\x1b[0m.txt"

    # Default options strip ANSI and mask controls
    sanitized = format_display_path(toxic_name)
    assert "\x1b" not in sanitized
    assert "\x07" not in sanitized
    assert "\r" not in sanitized
    assert "\x00" not in sanitized
    assert sanitized == "bad???file.txt"

    # Literal preserves the entire byte sequence verbatim
    literal_out = format_display_path(toxic_name, literal=True)
    assert literal_out == toxic_name


def test_format_display_path_escape_markup() -> None:
    """Verify format_display_path escapes Rich console markup when requested."""
    markup_name = "[bold red]test[/bold red]"
    escaped = format_display_path(markup_name, escape_markup=True)
    assert r"\[bold red]test\[/bold red]" in escaped

    # Hyperlink with leading escaped bracket
    uri = "file:///tmp/test"
    linked_escaped = format_display_path(
        markup_name,
        hyperlink=True,
        uri=uri,
        escape_markup=True,
    )
    assert uri in linked_escaped
    assert r"\[bold red]" in linked_escaped


def test_hyperlink_uri_security() -> None:
    """Verify URI construction and formatting strips terminal control characters."""
    # Authority injection attempt with terminal escapes
    malicious_auth = "localhost\x1b]0;Title\x07\x1b\\evil"
    uri = build_file_uri("/workspace/app.py", authority=malicious_auth)
    assert "\x1b" not in uri
    assert "\x07" not in uri
    assert "localhost" in uri

    # Schema injection attempt with terminal escapes
    malicious_schema = "vscode\x1b]0;Hacked\x07://file/"
    uri_schema = build_file_uri("/workspace/app.py", schema=malicious_schema)
    assert "\x1b" not in uri_schema
    assert "\x07" not in uri_schema

    # format_osc8_link stripping control chars to prevent early termination
    hostile_target = "file:///tmp/safe\x1b\\rm -rf /\x07"
    link = format_osc8_link("safe_file.txt", hostile_target)
    assert "\x1b\\rm" not in link
    assert "\x07" not in link

    # format_rich_link escaping brackets and quotes
    rich_target = 'https://example.com/[evil]"test"'
    rich_link = format_rich_link("click", rich_target)
    assert "[" not in rich_link[6:-14]
    assert "]" not in rich_link[6:-14]
    assert '"' not in rich_link[6:-14]

    # format_hyperlink dispatcher
    dispatched = format_hyperlink("click", "file:///test", rich_markup=False)
    assert "\033]8;;" in dispatched


def test_hide_control_chars_has_effect() -> None:
    """Verify hide_control_chars=True masks control characters even when literal=True."""
    raw = "bad\x07file.txt"
    assert format_display_path(raw, literal=True, hide_control_chars=False) == "bad\x07file.txt"
    assert format_display_path(raw, literal=True, hide_control_chars=True) == "bad?file.txt"


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows filesystems disallow control characters in filenames",
)
def test_cli_literal_and_sanitization_e2e(tmp_path: Path) -> None:
    """Verify CLI end-to-end default sanitization and --literal flag preservation."""
    # Create file with control characters
    bad_filename = "bad\x07file.txt"
    file_path = tmp_path / bad_filename
    file_path.write_text("content\n", encoding="utf-8")

    # Default piped (non-TTY) CLI run preserves raw characters
    res_default = runner.invoke(app, [str(tmp_path)])
    assert res_default.exit_code == 0
    assert "\x07" in res_default.stdout
    assert "bad\x07file.txt" in res_default.stdout

    # Explicit -q (--hide-control-chars) forces masking even when piped
    res_hide = runner.invoke(app, ["-q", str(tmp_path)])
    assert res_hide.exit_code == 0
    assert "bad?file.txt" in res_hide.stdout
    assert "\x07" not in res_hide.stdout

    # --literal should preserve control character
    res_literal = runner.invoke(app, ["-N", str(tmp_path)])
    assert res_literal.exit_code == 0
    assert "\x07" in res_literal.stdout


def test_c1_osc_regex_linear_time() -> None:
    """Verify C1-OSC escape stripping prevents backtracking across \\x9d boundaries (#345)."""
    stress_input = "\x9d" * 50_000
    result = strip_ansi_escapes(stress_input)
    assert result == stress_input
    ansi_re = strings._ANSI_ESCAPE_RE  # noqa: SLF001 - white-box stress test on internal regex
    assert list(ansi_re.finditer(stress_input)) == []

    # Also verify interspersed non-terminating repetitive patterns
    interspersed = ("\x9d" + "x" * 10) * 5_000
    res_interspersed = strip_ansi_escapes(interspersed)
    assert res_interspersed == interspersed
    assert list(ansi_re.finditer(interspersed)) == []

    # Verify the character class excludes \x9d so a trailing valid sequence matches only the last
    # \x9d rather than greedily spanning all 50,000 preceding \x9d bytes
    matches = list(ansi_re.finditer(stress_input + "0;Title\x9cpayload.txt"))
    assert len(matches) == 1
    assert matches[0].start() == len(stress_input) - 1

    # Verify standard valid C1-OSC sequence stripping remains fully functional
    c1_osc_valid = "\x9d0;Title\x9cpayload.txt"
    assert strip_ansi_escapes(c1_osc_valid) == "payload.txt"


def test_single_shared_control_sequence_pattern() -> None:
    """Verify utils.strings, terminal, and utils.hyperlinks share the identical compiled regex."""
    ansi_re = strings._ANSI_ESCAPE_RE  # noqa: SLF001 - verify shared canonical ANSI regex
    assert ansi_re is terminal._ANSI_REGEX  # noqa: SLF001 - verify terminal aliases canonical regex
    assert ansi_re is hyperlinks._ESCAPE_SEQ_RE  # noqa: SLF001 - verify hyperlinks aliases canonical regex


def test_mask_control_characters_bidi_controls() -> None:
    """Verify mask_control_characters masks bidi Cf characters while preserving RTL text."""
    bidi_controls = (
        "prefix_"
        "\u202e"  # Right-to-Left Override (RLO)
        "\u2066"  # Left-to-Right Isolate (LRI)
        "\u2067"  # Right-to-Left Isolate (RLI)
        "\u2068"  # First Strong Isolate (FSI)
        "\u2069"  # Pop Directional Isolate (PDI)
        "\u200e"  # Left-to-Right Mark (LRM)
        "\u200f"  # Right-to-Left Mark (RLM)
        "\u061c"  # Arabic Letter Mark (ALM)
        "\u202a"  # Left-to-Right Embedding (LRE)
        "\u202b"  # Right-to-Left Embedding (RLE)
        "\u202c"  # Pop Directional Formatting (PDF)
        "\u202d"  # Left-to-Right Override (LRO)
        "_suffix"
    )
    assert mask_control_characters(bidi_controls) == "prefix_????????????_suffix"

    # Legitimate non-Cf RTL scripts (Arabic, Hebrew) and CJK/accents must be preserved
    assert mask_control_characters("ملف_تجريبي.txt") == "ملف_تجريبي.txt"
    assert mask_control_characters("קובץ_בדיקה.txt") == "קובץ_בדיקה.txt"
    assert mask_control_characters("日本語ドキュメント.txt") == "日本語ドキュメント.txt"
    assert mask_control_characters("résumé_2026.pdf") == "résumé_2026.pdf"


def test_bidi_override_masked_on_tty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify bidi format controls are masked on TTY but preserved when piped, -0, or -N."""
    # Trojan Source style filename: innocuous extension visually spoofed via RLO (U+202E)
    bidi_filename = "doc_\u202egnp.js"
    bidi_file = tmp_path / bidi_filename
    bidi_file.write_text("alert('exploit')", encoding="utf-8")

    # 1. Piped (non-TTY, default under CliRunner): characters preserved verbatim
    res_piped = runner.invoke(app, [str(tmp_path)])
    assert res_piped.exit_code == 0
    assert "\u202e" in res_piped.stdout
    assert bidi_filename in res_piped.stdout

    # 2. Interactive TTY mode: bidi control characters masked to '?'
    monkeypatch.setattr("findfmt.cli.runner._is_stream_tty", lambda _stream: True)
    res_tty = runner.invoke(app, [str(tmp_path)])
    assert res_tty.exit_code == 0
    assert "\u202e" not in res_tty.stdout
    assert "doc_?gnp.js" in res_tty.stdout

    # 3. NUL delimiter (-0): literal preservation even when on TTY or piped
    res_null = runner.invoke(app, ["-0", str(tmp_path)])
    assert res_null.exit_code == 0
    assert "\u202e" in res_null.stdout
    assert bidi_filename in res_null.stdout

    # 4. Literal flag (-N): literal preservation even on TTY
    res_literal = runner.invoke(app, ["-N", str(tmp_path)])
    assert res_literal.exit_code == 0
    assert "\u202e" in res_literal.stdout
    assert bidi_filename in res_literal.stdout
