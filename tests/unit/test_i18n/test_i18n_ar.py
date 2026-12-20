"""Comprehensive Arabic (ar) localization, 6-form plurals, and RTL BiDi tests (#225)."""

from __future__ import annotations

import datetime as dt
import gettext
import locale
from pathlib import Path

import pytest
from typer.testing import CliRunner

import findfmt.i18n
from findfmt.cli.main import app
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter
from findfmt.i18n import (
    _,
    format_integer,
    format_number,
    get_current_locale,
    get_current_translation,
    ngettext,
    override_locale,
)
from findfmt.models import FileInfo
from findfmt.sizes import format_size
from findfmt.utils._time_format import resolve_time_format
from findfmt.utils.strings import cell_width, format_timestamp
from tests.unit.conftest import REPO_ROOT

FSI_MARK = "\u2068"
PDI_MARK = "\u2069"


@pytest.mark.parametrize("ar_tag", ["ar", "ar_SA", "ar_EG", "ar-SA", "ar_SA.UTF-8"])
def test_ar_catalog_loads_across_regional_tags(ar_tag: str) -> None:
    """Verify compiled Arabic .mo catalog loads across short, regional, and BCP-47 tags."""
    po_src = REPO_ROOT / "src" / "findfmt" / "locale" / "ar" / "LC_MESSAGES" / "findfmt.po"
    mo_bin = findfmt.i18n.DEFAULT_LOCALE_DIR / "ar" / "LC_MESSAGES" / "findfmt.mo"
    assert po_src.is_file()
    assert mo_bin.is_file()

    with override_locale(ar_tag) as active:
        assert active == ar_tag
        assert get_current_locale() == ar_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "غير مثبت"
        assert _("Directory Tree") == "شجرة الأدلة"
        assert _("Backend: {backend}").format(backend="rust") == "المحرك: rust"


@pytest.mark.parametrize(
    ("count", "expected_matched", "expected_unit"),
    [
        (0, "لا توجد ملفات مطابقة:", "0 بايت"),
        (1, "ملف مطابق:", "1 بايت واحد"),
        (2, "ملفان مطابقان:", "2 بايتين"),
        (3, "ملفات مطابقة:", "3 بايتات"),
        (10, "ملفات مطابقة:", "10 بايتات"),
        (105, "ملفات مطابقة:", "105 بايتات"),
        (11, "ملفًا مطابقًا:", "11 بايتًا"),
        (25, "ملفًا مطابقًا:", "25 بايتًا"),
        (99, "ملفًا مطابقًا:", "99 بايتًا"),
        (115, "ملفًا مطابقًا:", "115 بايتًا"),
        (100, "ملف مطابق:", "100 بايت"),
        (101, "ملف مطابق:", "101 بايت"),
        (102, "ملف مطابق:", "102 بايت"),
        (200, "ملف مطابق:", "200 بايت"),
    ],
)
def test_ar_six_form_pluralization_rules(
    count: int,
    expected_matched: str,
    expected_unit: str,
) -> None:
    """Verify Arabic 6-form gettext pluralization (zero, one, two, few, many, other)."""
    with override_locale("ar"):
        assert ngettext("Matched file:", "Matched files:", count) == expected_matched
        limit_msg = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            count,
        ).format(limit=count)
        assert limit_msg == f"يتجاوز الحد الأقصى للحجم وهو {expected_unit}"


def test_ar_western_numerals_sizes_and_timestamp_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Arabic ASCII digits, [3, 3, 0] grouping, IEC/SI sizes, and DD/MM/YYYY fallback."""
    epoch = dt.datetime(2026, 12, 20, 12, 0, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("ar"):
        assert format_integer(1234567, grouping=True) == "1,234,567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "1,234,567.5"
        assert format_size(3072, human_readable=True) == "3.0 KiB"
        assert format_size(3000, si=True) == "3.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(epoch)


def test_ar_rtl_harakat_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Arabic RTL script + harakat preserve FSI/PDI balance, border widths, and HTML dir=rtl."""
    ar_dir = tmp_path / "مشروع"
    ar_dir.mkdir()
    ar_py = ar_dir / "مثال.py"
    harakat_md = tmp_path / "مُلَخَّص.md"
    ar_py.write_text("print('العربية')\n", encoding="utf-8")
    harakat_md.write_text("# ملخص\n", encoding="utf-8")

    records = [
        FileInfo(
            path=ar_py,
            relative_path=Path("مشروع/مثال.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=harakat_md,
            relative_path=Path("مُلَخَّص.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("ar"):
        table_out = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "ملفات findfmt" in table_out
        assert "مثال.py" in table_out
        assert "مُلَخَّص.md" in table_out
        assert FSI_MARK in table_out
        for line in table_out.splitlines():
            assert line.count(FSI_MARK) == line.count(PDI_MARK)

        box_rows = [
            line for line in table_out.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))
        ]
        assert len({cell_width(row) for row in box_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "مشروع" in tree_out
        assert "مثال.py" in tree_out
        assert FSI_MARK in tree_out
        for line in tree_out.splitlines():
            assert line.count(FSI_MARK) == line.count(PDI_MARK)

        html_out = HtmlFormatter().format(records)
        assert '<html lang="ar" dir="rtl">' in html_out
        assert "<title>شجرة الأدلة</title>" in html_out
        assert "unicode-bidi: isolate;" in html_out
        assert "<bdi>مثال.py</bdi>" in html_out
        assert "<bdi>مُلَخَّص.md</bdi>" in html_out


def test_ar_cli_locale_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale ar and LANG=ar_SA.UTF-8 localize CLI summary, diagnostics, and errors."""
    (tmp_path / "demo.py").write_text("print('ok')\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        summary_res = runner.invoke(app, ["--locale", "ar", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "ملخص findfmt" in summary_res.output
        assert "ملف مطابق:" in summary_res.output

        diag_res = runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "ar_SA.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "المحرك:" in diag_res.output
        assert "التكوين:" in diag_res.output

        err_res = runner.invoke(
            app,
            ["--locale", "ar", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert err_res.exit_code == 2
        assert "خطأ:" in err_res.output
        assert "--dirsfirst" in err_res.output
