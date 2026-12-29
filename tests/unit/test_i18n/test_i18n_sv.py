"""Swedish (sv) catalog, 2-form plurals, Nordic characters, formatting, and CLI tests (#236)."""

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


@pytest.mark.parametrize("sv_tag", ["sv", "sv_SE", "sv-SE", "sv_SE.UTF-8"])
def test_swedish_catalog_and_candidates(sv_tag: str) -> None:
    """Verify compiled Swedish .mo loads across tags with SE candidates."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "sv" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "sv" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "sv_SE.UTF-8" in build_locale_candidates("sv")

    with override_locale(sv_tag) as resolved:
        assert resolved == sv_tag
        assert get_current_locale() == sv_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "inte installerad"
        assert _("Directory Tree") == "Katalogträd"
        assert _("Output Formatting") == "Utdataformatering"
        assert _("Permissions") == "Behörigheter"
        assert _("Device") == "Enhet"
        assert _("user config") == "användarkonfiguration"
        assert _("findfmt Files") == "findfmt-filer"


@pytest.mark.parametrize(
    ("num", "expected_match"),
    [
        (0, "Matchande filer:"),
        (1, "Matchande fil:"),
        (2, "Matchande filer:"),
        (10, "Matchande filer:"),
        (100, "Matchande filer:"),
    ],
)
def test_swedish_two_form_plurals(num: int, expected_match: str) -> None:
    """Verify nplurals=2; plural=(n != 1); maps singular (1) vs plural (0, 2+) in Swedish."""
    with override_locale("sv"):
        assert ngettext("Matched file:", "Matched files:", num) == expected_match
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"överskrider den maximala storleken på {num} byte"


def test_swedish_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Swedish decimal comma, NBSP thousands grouping [3, 3, 0], sizes, and ISO fallback."""
    ts_val = dt.datetime(2026, 12, 29, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("sv"):
        assert format_integer(3456789, grouping=True) == "3\u00a0456\u00a0789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6\u00a0543\u00a0210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%Y-%m-%d %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert formatted_ts.startswith("2026-12-")


def test_swedish_nordic_characters_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Swedish å/ä/ö align cleanly in tables/trees and emit lang=sv in HTML."""
    sv_dir = tmp_path / "källkod_översikt"
    sv_dir.mkdir()
    py_path = sv_dir / "åtgärd_sökväg.py"
    md_path = tmp_path / "förklaring_ägare.md"
    py_path.write_text("print('Hej världen')\n", encoding="utf-8")
    md_path.write_text("# Översikt\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("källkod_översikt/åtgärd_sökväg.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("förklaring_ägare.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("sv"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "findfmt-filer" in tbl
        assert "åtgärd_sökväg.py" in tbl
        assert "förklaring_ägare.md" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "källkod_översikt" in tree_out
        assert "förklaring_ägare.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="sv" dir="ltr">' in html_out
        assert "<title>Katalogträd</title>" in html_out
        assert "<bdi>åtgärd_sökväg.py</bdi>" in html_out


def test_swedish_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale sv and LANG=sv_SE.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "provfil.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "sv", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "findfmt-sammanfattning" in summary_res.output
        assert "Matchande fil:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "sv_SE.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Motor:" in diag_res.output
        assert "Konfiguration:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "sv", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Fel:" in conflict_res.output
        assert "Kan inte ange både --dirsfirst och --filesfirst." in conflict_res.output
