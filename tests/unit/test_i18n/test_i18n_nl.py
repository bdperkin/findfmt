"""Dutch (nl) catalog, 2-form plurals, regional formatting, and CLI localization tests (#235)."""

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
from findfmt.utils._time_format import resolve_time_format
from findfmt.utils.strings import cell_width, format_timestamp
from tests.unit.conftest import REPO_ROOT


@pytest.mark.parametrize("nl_tag", ["nl", "nl_NL", "nl-NL", "nl_NL.UTF-8"])
def test_dutch_catalog_and_candidates(nl_tag: str) -> None:
    """Verify compiled Dutch .mo loads across tags with NL candidates."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "nl" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "nl" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "nl_NL.UTF-8" in build_locale_candidates("nl")

    with override_locale(nl_tag) as resolved:
        assert resolved == nl_tag
        assert get_current_locale() == nl_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "niet geïnstalleerd"
        assert _("Directory Tree") == "Mappenstructuur"
        assert _("Output Formatting") == "Uitvoeropmaak"
        assert _("Permissions") == "Rechten"
        assert _("Device") == "Apparaat"
        assert _("user config") == "gebruikersconfiguratie"
        assert _("findfmt Files") == "findfmt-bestanden"


@pytest.mark.parametrize(
    ("num", "expected_match", "expected_unit"),
    [
        (0, "Overeenkomende bestanden:", "bytes"),
        (1, "Overeenkomend bestand:", "byte"),
        (2, "Overeenkomende bestanden:", "bytes"),
        (10, "Overeenkomende bestanden:", "bytes"),
        (100, "Overeenkomende bestanden:", "bytes"),
    ],
)
def test_dutch_two_form_plurals(
    num: int,
    expected_match: str,
    expected_unit: str,
) -> None:
    """Verify nplurals=2; plural=(n != 1); maps singular (1) vs plural (0, 2+) in Dutch."""
    with override_locale("nl"):
        assert ngettext("Matched file:", "Matched files:", num) == expected_match
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"overschrijdt de maximale grootte van {num} {expected_unit}"


def test_dutch_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Dutch decimal comma, thousands dot [3, 3, 0], sizes, and DD-MM-YYYY fallback."""
    ts_val = dt.datetime(2026, 12, 29, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("nl"):
        assert format_integer(3456789, grouping=True) == "3.456.789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6.543.210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%d-%m-%Y %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert "-12-2026 " in formatted_ts


def test_dutch_diacritics_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Dutch diacritics align cleanly in tables/trees and emit lang=nl in HTML."""
    nl_dir = tmp_path / "ideeën"
    nl_dir.mkdir()
    py_path = nl_dir / "coördinatie_bestand.py"
    md_path = tmp_path / "café_overzicht.md"
    py_path.write_text("print('Hallo wereld')\n", encoding="utf-8")
    md_path.write_text("# Overzicht\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("ideeën/coördinatie_bestand.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("café_overzicht.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("nl"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "findfmt-bestanden" in tbl
        assert "coördinatie_bestand.py" in tbl
        assert "café_overzicht.md" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "ideeën" in tree_out
        assert "café_overzicht.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="nl" dir="ltr">' in html_out
        assert "<title>Mappenstructuur</title>" in html_out
        assert "<bdi>coördinatie_bestand.py</bdi>" in html_out


def test_dutch_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale nl and LANG=nl_NL.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "voorbeeld.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "nl", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "findfmt-samenvatting" in summary_res.output
        assert "Overeenkomend bestand:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "nl_NL.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Backend:" in diag_res.output
        assert "Configuratie:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "nl", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Fout:" in conflict_res.output
        assert "Kan --dirsfirst en --filesfirst niet tegelijk opgeven." in conflict_res.output
