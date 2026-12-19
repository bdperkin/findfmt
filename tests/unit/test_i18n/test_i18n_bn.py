"""Comprehensive Bengali (bn) localization, Bengali script, and South Asian numbering tests (#218)."""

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


@pytest.mark.parametrize("tag", ["bn", "bn_BD", "bn_IN", "bn-BD", "bn_BD.UTF-8"])
def test_bn_catalog_loads_and_translates(tag: str) -> None:
    """Verify compiled Bengali .mo catalog loads for short, POSIX, and BCP-47 tags."""
    bn_po = REPO_ROOT / "src" / "findfmt" / "locale" / "bn" / "LC_MESSAGES" / "findfmt.po"
    bn_mo = findfmt.i18n.DEFAULT_LOCALE_DIR / "bn" / "LC_MESSAGES" / "findfmt.mo"
    assert bn_po.is_file()
    assert bn_mo.is_file()

    with override_locale(tag) as current:
        assert current == tag
        assert get_current_locale() == tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "ইনস্টল করা নেই"
        assert _("Directory Tree") == "ডিরেক্টরি ট্রি"
        assert _("Backend: {backend}").format(backend="rust") == "ব্যাকএন্ড: rust"


def test_bn_zero_singular_plural_rules() -> None:
    """Verify nplurals=2; plural=(n > 1); maps 0 and 1 to singular and 2+ to plural."""
    with override_locale("bn"):
        for n in (0, 1):
            assert ngettext("Matched file:", "Matched files:", n) == "মিলে যাওয়া ফাইল:"
            text = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                n,
            ).format(limit=n)
            assert text == f"সর্বোচ্চ আকারের সীমা {n} বাইট অতিক্রম করেছে"

        for n in (2, 7, 100):
            assert ngettext("Matched file:", "Matched files:", n) == "মিলে যাওয়া ফাইলগুলো:"
            text = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                n,
            ).format(limit=n)
            assert text == f"সর্বোচ্চ আকারের সীমা {n} বাইটসমূহ অতিক্রম করেছে"


def test_bn_numbering_sizes_and_timestamp_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Bengali lakh/crore grouping [3, 2, 0], IEC/SI sizes, and DD/MM/YYYY fallback."""
    sample_ts = dt.datetime(2026, 12, 19, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("bn"):
        assert format_integer(2500000, grouping=True) == "25,00,000"
        assert format_number(1234567.5, decimals=1, grouping=True) == "12,34,567.5"
        assert format_size(3072, human_readable=True) == "3.0 KiB"
        assert format_size(3000, si=True) == "3.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(sample_ts)


def test_bn_script_conjuncts_across_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Bengali conjuncts and vowel signs render with aligned borders across formatters."""
    bn_folder = tmp_path / "প্রকল্প"
    bn_folder.mkdir()
    bn_script = bn_folder / "যুক্তাক্ষর.py"
    plain_doc = tmp_path / "notes.md"
    bn_script.write_text("print('বাংলা')\n", encoding="utf-8")
    plain_doc.write_text("# notes\n", encoding="utf-8")

    records = [
        FileInfo(
            path=bn_script,
            relative_path=Path("প্রকল্প/যুক্তাক্ষর.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=1024,
        ),
        FileInfo(
            path=plain_doc,
            relative_path=Path("notes.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=256,
        ),
    ]

    with override_locale("bn"):
        table_out = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "findfmt ফাইলগুলো" in table_out
        assert "যুক্তাক্ষর.py" in table_out
        borders = [line for line in table_out.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(line) for line in borders}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "প্রকল্প" in tree_out
        assert "যুক্তাক্ষর.py" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="bn" dir="ltr">' in html_out
        assert "<title>ডিরেক্টরি ট্রি</title>" in html_out
        assert "<bdi>যুক্তাক্ষর.py</bdi>" in html_out


def test_bn_cli_locale_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale bn and LANG=bn localize CLI summary, diagnostics, and error output."""
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        summary_res = runner.invoke(app, ["--locale", "bn", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "findfmt সারাংশ" in summary_res.output
        assert "মিলে যাওয়া ফাইল:" in summary_res.output

        diag_res = runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "bn_BD.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "ব্যাকএন্ড:" in diag_res.output
        assert "কনফিগারেশন:" in diag_res.output

        err_res = runner.invoke(
            app,
            ["--locale", "bn", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert err_res.exit_code == 2
        assert "ত্রুটি:" in err_res.output
        assert "--dirsfirst" in err_res.output
