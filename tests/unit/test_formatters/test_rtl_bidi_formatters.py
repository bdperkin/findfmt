"""Mixed RTL/LTR cell width, Rich table/tree BiDi isolation, and HTML dir/bdi tests (#449)."""

from __future__ import annotations

import io
from collections import Counter
from pathlib import Path

import pytest

from findfmt.formatters._html_template import get_html_dir
from findfmt.formatters.badges import format_tag_badge
from findfmt.formatters.delimited import CsvTableFormatter
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter, format_summary_panel
from findfmt.i18n import override_locale
from findfmt.models import FileInfo
from findfmt.utils._bidi import FSI, PDI, has_rtl_chars, isolate_bidi_text
from findfmt.utils.strings import (
    cell_width,
    format_osc8_link,
    mask_control_characters,
    pad_to_cell_width,
)


def _rtl_sample_files(tmp_path: Path) -> list[FileInfo]:
    """Build mixed Arabic, Urdu, Persian, Hebrew, N'Ko, and LTR FileInfo fixtures."""
    specs = [
        ("دليل_عربي", "مَرْحَبًا.py", frozenset({"python", "text"}), "text/x-python", 1234, "أحمد", "فريق"),
        ("תיקייה", "שָׁלוֹם.md", frozenset({"markdown", "text"}), "text/markdown", 567, "דניאל", "צוות"),
        ("پاکِسْتان", "فائل.txt", frozenset({"text"}), "text/plain", 89, "علی", "گروپ"),
        ("فارسی", "گزارش.json", frozenset({"json", "text"}), "application/json", 42, "سارا", "تیم"),
        ("ߒߞߏ", "ߒߞߏ߫.txt", frozenset({"text"}), "text/plain", 16, "alice", "dev"),
        ("src", "main.py", frozenset({"python", "text"}), "text/x-python", 512, "alice", "dev"),
    ]
    files: list[FileInfo] = []
    for folder, fname, tags, mime, size, user, group in specs:
        d = tmp_path / folder
        d.mkdir(exist_ok=True)
        p = d / fname
        p.write_text("ok\n", encoding="utf-8")
        files.append(
            FileInfo(
                path=p,
                relative_path=Path(folder) / fname,
                tags=tags,
                mime_type=mime,
                size_bytes=size,
                owner_user=user,
                owner_group=group,
            ),
        )

    return files


def test_bidi_isolation_helpers_and_ltr_passthrough() -> None:
    """Verify FSI/PDI isolation triggers only on strong RTL lines and preserves LTR/CJK verbatim."""
    assert not has_rtl_chars("")
    assert not has_rtl_chars("src/main.py")
    assert not has_rtl_chars("日本語/繁體檔案.py")
    assert has_rtl_chars("مرحبا")
    assert has_rtl_chars("שָׁלוֹם")
    assert has_rtl_chars("ߒߞߏ")

    assert isolate_bidi_text("") == ""
    assert isolate_bidi_text("src/main.py") == "src/main.py"
    assert isolate_bidi_text("日本語/繁體檔案.py") == "日本語/繁體檔案.py"
    ar_name = "مَرْحَبًا.py"
    he_name = "שָׁלוֹם.md"
    assert isolate_bidi_text(ar_name) == f"{FSI}{ar_name}{PDI}"

    multiline = f"plain.py\n{ar_name}\n{he_name}\n日本語.txt"
    expected_multi = f"plain.py\n{FSI}{ar_name}{PDI}\n{FSI}{he_name}{PDI}\n日本語.txt"
    assert isolate_bidi_text(multiline) == expected_multi


def test_cell_width_and_padding_for_rtl_combining_marks_and_isolates() -> None:
    """Verify cell_width and pad_to_cell_width measure RTL combining marks and FSI/PDI as 0 cells."""
    assert cell_width("مَرْحَبًا") == 5
    assert cell_width("שָׁלוֹם") == 4
    assert cell_width("پاکِسْتان") == 7
    assert cell_width("ߒߞߏ߫") == 3
    assert cell_width(isolate_bidi_text("مَرْحَبًا")) == 5
    assert cell_width(format_osc8_link("مَرْحَبًا.py", "file:///tmp/a.py")) == 8

    padded_left = pad_to_cell_width("مَرْحَبًا", 10, align="left")
    assert cell_width(padded_left) == 10
    assert padded_left == "مَرْحَبًا     "

    padded_right = pad_to_cell_width("שָׁלוֹם", 8, align="right")
    assert cell_width(padded_right) == 8
    assert padded_right == "    שָׁלוֹם"

    padded_center = pad_to_cell_width("پاکِسْتان", 11, align="center")
    assert cell_width(padded_center) == 11
    assert padded_center == "  پاکِسْتان  "


def test_rich_table_rtl_mixed_content_alignment_and_isolation(tmp_path: Path) -> None:
    """Verify RichTableFormatter keeps aligned borders and isolates RTL cells without python-bidi."""
    files = _rtl_sample_files(tmp_path)
    out = RichTableFormatter(
        console_width=130,
        show_user=True,
        show_group=True,
        show_size=True,
        human_readable=True,
    ).format(files)

    frame_lines = [line for line in out.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))]
    assert len(frame_lines) >= 8
    widths = {cell_width(line) for line in frame_lines}
    assert len(widths) == 1

    ar_rel = str(Path("دليل_عربي") / "مَرْحَبًا.py")
    he_rel = str(Path("תיקייה") / "שָׁלוֹם.md")
    ltr_rel = str(Path("src") / "main.py")
    assert f"{FSI}{ar_rel}{PDI}" in out
    assert f"{FSI}{he_rel}{PDI}" in out
    assert f"{FSI}أحمد{PDI}" in out
    assert ltr_rel in out
    assert f"{FSI}{ltr_rel}{PDI}" not in out
    assert "\x1b[8l" not in out


def test_rich_tree_and_csv_table_and_summary_panel_rtl_isolation(tmp_path: Path) -> None:
    """Verify RichTreeFormatter, CsvTableFormatter, tag badges, and summary panel isolate RTL runs."""
    files = _rtl_sample_files(tmp_path)
    tree_out = RichTreeFormatter(
        console_width=120,
        show_user=True,
        show_size=True,
        human_readable=True,
        accumulate_size=True,
    ).format(files)

    assert f"📁 {FSI}دليل_عربي{PDI}" in tree_out
    assert f"📄 {FSI}مَرْحَبًا.py{PDI}" in tree_out
    assert f"📁 {FSI}תיקייה{PDI}" in tree_out
    assert f"📄 {FSI}שָׁלוֹם.md{PDI}" in tree_out
    assert "📁 src" in tree_out
    assert f"📁 {FSI}src{PDI}" not in tree_out
    assert f"{FSI}[أحمد]{PDI}" in tree_out

    csv_table_out = CsvTableFormatter(console_width=140).format(files[:2])
    csv_frames = [line for line in csv_table_out.splitlines() if line.startswith(("╭", "│", "├", "╰"))]
    assert len({cell_width(line) for line in csv_frames}) == 1
    assert f"{FSI}{Path('دليل_عربي') / 'مَرْحَبًا.py'}{PDI}" in csv_table_out

    assert format_tag_badge("python") == "[black on bright_blue] python [/]"
    assert format_tag_badge("عربي") == f"[black on cyan] {FSI}عربي{PDI} [/]"

    panel = format_summary_panel(2, Counter({"عربي": 2}), total_bytes=2048)
    rendered_panel = str(panel.renderable)
    assert f"{FSI}عربي{PDI}" in rendered_panel


def test_bidi_override_security_403_preserved_with_rtl_filenames(tmp_path: Path) -> None:
    """Verify #403 masks untrusted Cf overrides before balanced FSI/PDI isolation is applied."""
    spoofed = "ملف_\u202e\u2066gnp.py"
    p = tmp_path / "safe.py"
    p.write_text("x = 1\n", encoding="utf-8")
    info = FileInfo(
        path=p,
        relative_path=Path(spoofed),
        tags=frozenset({"python"}),
        size_bytes=6,
    )
    assert mask_control_characters(spoofed) == "ملف_??gnp.py"

    tbl_out = RichTableFormatter(console_width=120).format([info])
    assert "\u202e" not in tbl_out
    assert "\u2066" not in tbl_out
    assert f"{FSI}ملف_??gnp.py{PDI}" in tbl_out

    tree_out = RichTreeFormatter(console_width=120).format([info])
    assert "\u202e" not in tree_out
    assert "\u2066" not in tree_out
    assert f"{FSI}ملف_??gnp.py{PDI}" in tree_out

    html_out = HtmlFormatter().format([info])
    assert "\u202e" not in html_out
    assert "\u2066" not in html_out
    assert "<bdi>ملف_??gnp.py</bdi>" in html_out


@pytest.mark.parametrize(
    ("locale_tag", "expected_dir"),
    [
        ("ar", "rtl"),
        ("ar_SA", "rtl"),
        ("ar-EG.UTF-8", "rtl"),
        ("ar-u-nu-latn", "rtl"),
        ("ur", "rtl"),
        ("ur_PK", "rtl"),
        ("fa", "rtl"),
        ("fa_IR", "rtl"),
        ("he", "rtl"),
        ("he-IL", "rtl"),
        ("ckb", "rtl"),
        ("ckb_IQ", "rtl"),
        ("ku_Arab", "rtl"),
        ("ku-Arab-IQ", "rtl"),
        ("ku@arab", "rtl"),
        ("nqo", "rtl"),
        ("pa_Arab", "rtl"),
        ("ku", "ltr"),
        ("ku_TR", "ltr"),
        ("ku_Latn", "ltr"),
        ("ku-Latn-TR", "ltr"),
        ("ku@latin", "ltr"),
        ("ar_Latn", "ltr"),
        ("ar-apc-Latn", "ltr"),
        ("en", "ltr"),
        ("en-x-arab", "ltr"),
        ("en_GB", "ltr"),
        ("zh_CN", "ltr"),
        ("hi", "ltr"),
        ("C", "ltr"),
        ("C.UTF-8", "ltr"),
        ("", "ltr"),
        ("---", "ltr"),
    ],
)
def test_get_html_dir_script_aware_resolution(locale_tag: str, expected_dir: str) -> None:
    """Verify get_html_dir resolves RTL vs LTR locales and script overrides accurately."""
    assert get_html_dir(locale_tag) == expected_dir


def test_html_formatter_rtl_dir_and_bdi_path_isolation(tmp_path: Path) -> None:
    """Verify HtmlFormatter emits script-aware dir=rtl/ltr, logical CSS, and <bdi> wrapped paths."""
    files = _rtl_sample_files(tmp_path)[:2]

    with override_locale("ar_SA"):
        html_out = HtmlFormatter(base_href="https://example.com/repo").format(files)
        assert '<html lang="ar-SA" dir="rtl">' in html_out
        assert "direction: ltr;" in html_out
        assert "margin-inline-start:" in html_out
        assert "<bdi>دليل_عربي</bdi>" in html_out
        assert "<bdi>مَرْحَبًا.py</bdi>" in html_out
        assert "<bdi>שָׁלוֹם.md</bdi>" in html_out

        stream_buf = io.StringIO()
        HtmlFormatter(no_links=True).stream(files, stream_buf)
        streamed = stream_buf.getvalue()
        assert '<html lang="ar-SA" dir="rtl">' in streamed
        assert '<span class="dir"><bdi>دليل_عربي</bdi></span>' in streamed
        assert '<span class="file"><bdi>مَرْحَبًا.py</bdi></span>' in streamed

    with override_locale("ku_Arab"):
        ku_arab_out = HtmlFormatter().format(files[:1])
        assert '<html lang="ku-Arab" dir="rtl">' in ku_arab_out

    with override_locale("ku_Latn"):
        ku_latn_out = HtmlFormatter().format(files[:1])
        assert '<html lang="ku-Latn" dir="ltr">' in ku_latn_out

    with override_locale("ku"):
        ku_out = HtmlFormatter().format(files[:1])
        assert '<html lang="ku" dir="ltr">' in ku_out
