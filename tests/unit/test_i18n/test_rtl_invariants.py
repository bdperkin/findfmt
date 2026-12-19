"""RTL width invariants, logical-order/zero-Cf guarantees, #403 masking, and HTML dir/bdi (#450)."""

from __future__ import annotations

import unicodedata
from collections import Counter
from typing import TYPE_CHECKING

import pytest

from findfmt.formatters.delimited import CsvFormatter, TsvFormatter
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.structured import JsonFormatter, JsonlFormatter, YamlFormatter
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter, format_summary_panel
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.i18n import override_locale
from findfmt.utils._bidi import FSI, PDI, isolate_bidi_text
from findfmt.utils.strings import cell_width
from tests.unit.test_i18n.test_rtl_snapshots import (
    ADVERSARIAL_BIDI_FILENAME,
    ADVERSARIAL_BIDI_MASKED,
    RTL_SNAPSHOT_LOCALES,
    build_rtl_fixture_files,
    build_rtl_stub_localedir,
    normalize_sep,
)

if TYPE_CHECKING:
    from pathlib import Path

_BOX_LINE_PREFIXES = ("╭", "│", "├", "╰", "┌", "└", "+", "|", "╔", "║", "╠", "╚")
_ALLOWED_VISUAL_CF = frozenset({FSI, PDI})
_ADVERSARIAL_CODEPOINTS = ("\u202e", "\u2066", "\u2067", "\u2068", "\u2069")


def _assert_balanced_visual_isolates(text: str) -> None:
    """Assert the only Cf chars in visual terminal output are balanced non-nested FSI/PDI pairs."""
    depth = 0
    for ch in text:
        if unicodedata.category(ch) == "Cf":
            assert ch in _ALLOWED_VISUAL_CF, f"Unexpected Cf U+{ord(ch):04X} in visual output"
            if ch == FSI:
                depth += 1
            else:
                depth -= 1
                assert depth >= 0

    assert depth == 0


@pytest.mark.parametrize("locale_code", RTL_SNAPSHOT_LOCALES)
@pytest.mark.parametrize("table_style", ["rounded", "grid", "ascii", "double"])
def test_rtl_table_width_invariants_across_box_styles(
    tmp_path: Path,
    locale_code: str,
    table_style: str,
) -> None:
    """Verify every RTL table border line shares an exact cell_width across box styles."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=False)

    with override_locale(locale_code, localedir=localedir):
        out = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_user=True,
            show_size=True,
            table_style=table_style,
        ).format(files)

    frame_lines = [line for line in out.splitlines() if line.startswith(_BOX_LINE_PREFIXES)]
    assert len(frame_lines) >= 8
    assert len({cell_width(line) for line in frame_lines}) == 1
    _assert_balanced_visual_isolates(out)


@pytest.mark.parametrize(
    ("marked", "unmarked"),
    [
        ("مَرْحَبًا", "مرحبا"),
        ("رِپوْرْٹ", "رپورٹ"),
        ("گُزارِش", "گزارش"),
        ("שָׁלוֹם", "שלום"),
    ],
)
def test_rtl_combining_diacritics_and_isolates_are_zero_width(marked: str, unmarked: str) -> None:
    """Verify Arabic harakat, Urdu/Persian marks, Hebrew niqqud, and FSI/PDI add zero cell width."""
    assert cell_width(marked) == cell_width(unmarked)
    assert cell_width(isolate_bidi_text(marked)) == cell_width(unmarked)


@pytest.mark.parametrize("locale_code", RTL_SNAPSHOT_LOCALES)
def test_rtl_logical_order_and_zero_cf_leakage_in_piped_outputs(
    tmp_path: Path,
    locale_code: str,
) -> None:
    """Verify logical order (no reversal, no CSI 8 l) and zero Cf injection in piped/structured outputs."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=False)
    logical_tokens = (
        "مَرْحَبًا.py",
        "رِپوْرْٹ.txt",
        "گُزارِش.json",
        "שָׁלוֹם.md",
        "cli_--format_2026.py",
    )

    with override_locale(locale_code, localedir=localedir):
        visual_outputs = [
            RichTableFormatter(console_width=130, force_color=False, show_user=True, show_size=True).format(
                files,
            ),
            RichTreeFormatter(console_width=120, force_color=False, show_user=True, show_size=True).format(
                files,
            ),
            HtmlFormatter(base_href="https://example.com/repo", show_user=True, show_size=True).format(files),
        ]
        piped_outputs = [
            TextFormatter().format(files),
            TextFormatter(show_tags=True, show_user=True, show_size=True).format(files),
            TextFormatter(literal=True).format(files),
            TextFormatter(delimiter="\0").format(files),
            JsonFormatter().format(files),
            JsonlFormatter().format(files),
            CsvFormatter().format(files),
            TsvFormatter().format(files),
            YamlFormatter().format(files),
            XmlFormatter().format(files),
        ]

    for output in visual_outputs + piped_outputs:
        assert "\x1b[8l" not in output
        for token in logical_tokens:
            assert token in output
            assert token[::-1] not in output

    for piped in piped_outputs:
        cf_chars = [ch for ch in piped if unicodedata.category(ch) == "Cf"]
        assert cf_chars == []


@pytest.mark.parametrize("locale_code", RTL_SNAPSHOT_LOCALES)
def test_adversarial_bidi_overrides_403_masked_alongside_rtl_filenames(
    tmp_path: Path,
    locale_code: str,
) -> None:
    """Verify #403 masks U+202E and U+2066..U+2069 while preserving legitimate RTL filenames."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=True)

    with override_locale(locale_code, localedir=localedir):
        table_out = normalize_sep(
            RichTableFormatter(console_width=140, force_color=False, show_user=True, show_size=True).format(
                files,
            ),
        )
        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_user=True,
            show_size=True,
        ).format(files)
        text_out = normalize_sep(TextFormatter(show_tags=True).format(files))
        html_out = HtmlFormatter(base_href="https://example.com/repo").format(files)
        literal_out = normalize_sep(TextFormatter(literal=True).format(files))
        nul_out = normalize_sep(TextFormatter(delimiter="\0").format(files))

    for out in (table_out, tree_out, text_out, html_out):
        assert "\u202e" not in out
        assert "\u2066" not in out
        assert "\u2067" not in out
        assert ADVERSARIAL_BIDI_MASKED in out
        assert "مَرْحَبًا.py" in out
        assert "שָׁלוֹם.md" in out

    assert f"{FSI}دليل_عربي/{ADVERSARIAL_BIDI_MASKED}{PDI}" in table_out
    assert f"📄 {FSI}{ADVERSARIAL_BIDI_MASKED}{PDI}" in tree_out
    assert f"<bdi>{ADVERSARIAL_BIDI_MASKED}</bdi>" in html_out
    _assert_balanced_visual_isolates(table_out)
    _assert_balanced_visual_isolates(tree_out)
    assert all(ch not in text_out for ch in _ADVERSARIAL_CODEPOINTS)

    assert ADVERSARIAL_BIDI_FILENAME in literal_out
    assert ADVERSARIAL_BIDI_FILENAME in nul_out


@pytest.mark.parametrize(
    ("locale_code", "expected_lang", "expected_dir"),
    [
        ("ar", "ar", "rtl"),
        ("ur", "ur", "rtl"),
        ("fa", "fa", "rtl"),
        ("he", "he", "rtl"),
        ("ku_Arab", "ku-Arab", "rtl"),
        ("ckb", "ckb", "rtl"),
        ("ku", "ku", "ltr"),
        ("ku_Latn", "ku-Latn", "ltr"),
    ],
)
def test_html_formatter_script_aware_dir_and_bdi_isolation(
    tmp_path: Path,
    locale_code: str,
    expected_lang: str,
    expected_dir: str,
) -> None:
    """Verify HtmlFormatter emits script-aware dir=rtl/ltr, logical CSS, and <bdi> path isolation."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=False)

    with override_locale(locale_code, localedir=localedir):
        html_out = HtmlFormatter(base_href="https://example.com/repo", show_size=True).format(files)

    assert f'<html lang="{expected_lang}" dir="{expected_dir}">' in html_out
    assert "margin-inline-start:" in html_out
    assert "margin-inline-end:" in html_out
    assert "direction: ltr;" in html_out
    assert "unicode-bidi: isolate;" in html_out
    for expected_bdi in (
        "<bdi>دليل_عربي</bdi>",
        "<bdi>مَرْحَبًا.py</bdi>",
        "<bdi>پاکِسْتان</bdi>",
        "<bdi>رِپوْرْٹ.txt</bdi>",
        "<bdi>فارسی</bdi>",
        "<bdi>گُزارِش.json</bdi>",
        "<bdi>תיקייה</bdi>",
        "<bdi>שָׁלוֹם.md</bdi>",
        "<bdi>src</bdi>",
        "<bdi>cli_--format_2026.py</bdi>",
    ):
        assert expected_bdi in html_out


@pytest.mark.parametrize(
    ("locale_code", "count", "expected_label"),
    [
        ("ar", 0, "لا ملفات مطابقة:"),
        ("ar", 1, "ملف مطابق:"),
        ("ar", 2, "ملفان مطابقان:"),
        ("ar", 5, "ملفات مطابقة:"),
        ("ar", 11, "ملفاً مطابقاً:"),
        ("ar", 100, "ملف مطابق:"),
        ("ur", 1, "مماثل فائل:"),
        ("ur", 2, "مماثل فائلیں:"),
        ("fa", 0, "پرونده مطابق:"),
        ("fa", 1, "پرونده مطابق:"),
        ("fa", 2, "پرونده های مطابق:"),
        ("he", 1, "קובץ תואם:"),
        ("he", 2, "שני קבצים תואמים:"),
        ("he", 5, "קבצים תואמים:"),
    ],
)
def test_rtl_summary_panel_plurals_and_bidi_isolation(
    tmp_path: Path,
    locale_code: str,
    count: int,
    expected_label: str,
) -> None:
    """Verify summary panel renders ar/ur/fa/he plural forms with balanced FSI/PDI isolation."""
    localedir = build_rtl_stub_localedir(tmp_path)
    with override_locale(locale_code, localedir=localedir):
        panel = format_summary_panel(count, Counter({"python": count}), total_bytes=256)

    rendered = str(panel.renderable)
    assert f"{FSI}{expected_label}{PDI}" in rendered
    assert isinstance(panel.title, str)
    _assert_balanced_visual_isolates(rendered)
    _assert_balanced_visual_isolates(panel.title)
