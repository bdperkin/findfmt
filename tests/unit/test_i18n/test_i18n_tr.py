"""Turkish (tr) catalog, dotted/dotless I, 2-form plurals, formatting, and CLI tests (#261)."""

from __future__ import annotations

import datetime as dt
import gettext
import locale
from pathlib import Path

import pytest
from typer.testing import CliRunner

import findfmt.i18n
from findfmt._i18n_locale import build_locale_candidates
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
from findfmt.traversal.patterns import compile_pattern_spec
from findfmt.utils._time_format import resolve_time_format
from findfmt.utils.strings import cell_width, format_timestamp
from tests.unit.conftest import REPO_ROOT


@pytest.mark.parametrize("tr_tag", ["tr", "tr_TR", "tr-TR", "tr_TR.UTF-8"])
def test_turkish_catalog_orthography_and_candidates(tr_tag: str) -> None:
    """Verify compiled Turkish .mo loads across tags with TR candidates and dotted/dotless I."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "tr" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "tr" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "tr_TR.UTF-8" in build_locale_candidates("tr")

    with override_locale(tr_tag) as resolved:
        assert resolved == tr_tag
        assert get_current_locale() == tr_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "kurulu değil"
        assert _("Directory Tree") == "Dizin Ağac\u0131"
        assert _("Output Formatting") == "Ç\u0131kt\u0131 Biçimlendirme"
        assert _("Permissions") == "İzinler"
        assert _("Device") == "Ayg\u0131t"
        assert _("user config") == "kullan\u0131c\u0131 yap\u0131land\u0131rmas\u0131"
        assert _("findfmt Files") == "findfmt Dosyalar\u0131"

        # Case-insensitive ASCII glob matching stays unaffected by Turkish dotted/dotless I rules.
        spec = compile_pattern_spec(["*INIT*.PY"], ignore_case=True)
        assert spec is not None
        assert spec.match_file("init_script.py")
        assert spec.match_file("INIT_SCRIPT.PY")


@pytest.mark.parametrize(
    ("num", "expected_header"),
    [
        (0, "Eşleşen dosyalar:"),
        (1, "Eşleşen dosya:"),
        (2, "Eşleşen dosyalar:"),
        (10, "Eşleşen dosyalar:"),
    ],
)
def test_turkish_two_form_plurals(num: int, expected_header: str) -> None:
    """Verify nplurals=2; plural=(n != 1); distinguishes header forms and keeps counted nouns invariant."""
    with override_locale("tr"):
        assert ngettext("Matched file:", "Matched files:", num) == expected_header
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"maksimum {num} bayt boyut s\u0131n\u0131r\u0131n\u0131 aş\u0131yor"


def test_turkish_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Turkish decimal comma, thousands dot [3, 3, 0], sizes, and DD.MM.YYYY fallback."""
    ts_val = dt.datetime(2026, 12, 27, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("tr"):
        assert format_integer(3456789, grouping=True) == "3.456.789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6.543.210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%d.%m.%Y %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert ".12.2026 " in formatted_ts


def test_turkish_alignment_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Turkish characters align cleanly in tables/trees and emit lang=tr."""
    tr_dir = tmp_path / "yap\u0131land\u0131rma"
    tr_dir.mkdir()
    py_path = tr_dir / "çözümleme_\u0131ş\u0131k.py"
    md_path = tmp_path / "İstatistik_özeti.md"
    py_path.write_text("print('merhaba')\n", encoding="utf-8")
    md_path.write_text("# Özet\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("yap\u0131land\u0131rma/çözümleme_\u0131ş\u0131k.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("İstatistik_özeti.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("tr"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "findfmt Dosyalar\u0131" in tbl
        assert "çözümleme_\u0131ş\u0131k.py" in tbl
        assert "İstatistik_özeti.md" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "yap\u0131land\u0131rma" in tree_out
        assert "İstatistik_özeti.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="tr" dir="ltr">' in html_out
        assert "<title>Dizin Ağac\u0131</title>" in html_out
        assert "<bdi>çözümleme_\u0131ş\u0131k.py</bdi>" in html_out


def test_turkish_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale tr and LANG=tr_TR.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "örnek.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "tr", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "findfmt özeti" in summary_res.output
        assert "Eşleşen dosya:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "tr_TR.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Arka uç:" in diag_res.output
        assert "Yap\u0131land\u0131rma:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "tr", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Hata:" in conflict_res.output
        assert "--dirsfirst ve --filesfirst birlikte belirtilemez" in conflict_res.output
