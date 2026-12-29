"""Polish (pl) catalog, 3-form plurals, Polish diacritics, formatting, and CLI tests (#250)."""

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


@pytest.mark.parametrize("pl_tag", ["pl", "pl_PL", "pl-PL", "pl_PL.UTF-8"])
def test_polish_catalog_and_candidates(pl_tag: str) -> None:
    """Verify compiled Polish .mo loads across tags with PL candidates."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "pl" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "pl" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "pl_PL.UTF-8" in build_locale_candidates("pl")

    with override_locale(pl_tag) as resolved:
        assert resolved == pl_tag
        assert get_current_locale() == pl_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "niezainstalowany"
        assert _("Directory Tree") == "Drzewo katalogów"
        assert _("Output Formatting") == "Formatowanie wyjścia"
        assert _("Permissions") == "Uprawnienia"
        assert _("Device") == "Urządzenie"
        assert _("user config") == "konfiguracja użytkownika"
        assert _("findfmt Files") == "Pliki findfmt"


@pytest.mark.parametrize(
    ("num", "expected_match", "expected_unit"),
    [
        # Form 0: strictly n == 1
        (1, "Dopasowany plik:", "bajt"),
        # Form 1: ends in 2..4 except 12..14
        (2, "Dopasowane pliki:", "bajty"),
        (3, "Dopasowane pliki:", "bajty"),
        (4, "Dopasowane pliki:", "bajty"),
        (22, "Dopasowane pliki:", "bajty"),
        (23, "Dopasowane pliki:", "bajty"),
        (24, "Dopasowane pliki:", "bajty"),
        (102, "Dopasowane pliki:", "bajty"),
        (104, "Dopasowane pliki:", "bajty"),
        # Form 2: 0, 5..21, 25..31, 100, 101, 112..114, 121 (unlike Russian, 21/101/121 use form 2)
        (0, "Dopasowanych plików:", "bajtów"),
        (5, "Dopasowanych plików:", "bajtów"),
        (10, "Dopasowanych plików:", "bajtów"),
        (11, "Dopasowanych plików:", "bajtów"),
        (12, "Dopasowanych plików:", "bajtów"),
        (13, "Dopasowanych plików:", "bajtów"),
        (14, "Dopasowanych plików:", "bajtów"),
        (15, "Dopasowanych plików:", "bajtów"),
        (20, "Dopasowanych plików:", "bajtów"),
        (21, "Dopasowanych plików:", "bajtów"),
        (25, "Dopasowanych plików:", "bajtów"),
        (100, "Dopasowanych plików:", "bajtów"),
        (101, "Dopasowanych plików:", "bajtów"),
        (112, "Dopasowanych plików:", "bajtów"),
        (121, "Dopasowanych plików:", "bajtów"),
    ],
)
def test_polish_three_form_plurals(num: int, expected_match: str, expected_unit: str) -> None:
    """Verify Polish 3-form plural rules map 1, 2..4 (not 12..14), and 0/5..21/other accurately."""
    with override_locale("pl"):
        assert ngettext("Matched file:", "Matched files:", num) == expected_match
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"przekracza maksymalny rozmiar wynoszący {num} {expected_unit}"


def test_polish_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Polish decimal comma, NBSP thousands grouping [3, 3, 0], sizes, and DD.MM.YYYY fallback."""
    ts_val = dt.datetime(2026, 12, 29, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("pl"):
        assert format_integer(3456789, grouping=True) == "3\u00a0456\u00a0789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6\u00a0543\u00a0210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%d.%m.%Y %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert ".12.2026 " in formatted_ts


def test_polish_diacritics_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Polish diacritics (ą, ć, ę, ł, ń, ó, ś, ź, ż) align in tables/trees and emit lang=pl."""
    pl_dir = tmp_path / "źródło_główne"
    pl_dir.mkdir()
    py_path = pl_dir / "zażółć_gęślą.py"
    md_path = tmp_path / "jaźń_ścieżka.md"
    py_path.write_text("print('Cześć świecie')\n", encoding="utf-8")
    md_path.write_text("# Przegląd źródeł\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("źródło_główne/zażółć_gęślą.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("jaźń_ścieżka.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("pl"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "Pliki findfmt" in tbl
        assert "zażółć_gęślą.py" in tbl
        assert "jaźń_ścieżka.md" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "źródło_główne" in tree_out
        assert "jaźń_ścieżka.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="pl" dir="ltr">' in html_out
        assert "<title>Drzewo katalogów</title>" in html_out
        assert "<bdi>zażółć_gęślą.py</bdi>" in html_out


def test_polish_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale pl and LANG=pl_PL.UTF-8 localize summary plurals, diagnostics, and errors."""
    (tmp_path / "skrypt_1.py").write_text("x = 1\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        one_res = cli_runner.invoke(app, ["--locale", "pl", "--summary", str(tmp_path)])
        assert one_res.exit_code == 0
        assert "podsumowanie findfmt" in one_res.output
        assert "Dopasowany plik:" in one_res.output

        (tmp_path / "skrypt_2.py").write_text("x = 2\n", encoding="utf-8")
        two_res = cli_runner.invoke(app, ["--locale", "pl", "--summary", str(tmp_path)])
        assert two_res.exit_code == 0
        assert "Dopasowane pliki:" in two_res.output

        for idx in (3, 4, 5):
            (tmp_path / f"skrypt_{idx}.py").write_text(f"x = {idx}\n", encoding="utf-8")

        five_res = cli_runner.invoke(app, ["--locale", "pl", "--summary", str(tmp_path)])
        assert five_res.exit_code == 0
        assert "Dopasowanych plików:" in five_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "pl_PL.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Silnik:" in diag_res.output
        assert "Konfiguracja:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "pl", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Błąd:" in conflict_res.output
        assert "Nie można określić jednocześnie --dirsfirst i --filesfirst." in conflict_res.output
