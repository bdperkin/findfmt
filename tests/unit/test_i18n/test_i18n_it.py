"""Italian (it) catalog, elisions, two-form plurals, formatting, and CLI tests (#246)."""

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


@pytest.mark.parametrize("it_tag", ["it", "it_IT", "it-IT", "it_IT.UTF-8"])
def test_italian_catalog_elisions_and_candidates(it_tag: str) -> None:
    """Verify compiled Italian .mo loads across tags with proper elisions and IT candidates."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "it" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "it" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "it_IT.UTF-8" in build_locale_candidates("it")

    with override_locale(it_tag) as resolved:
        assert resolved == it_tag
        assert get_current_locale() == it_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "non installato"
        assert _("Directory Tree") == "Albero delle Directory"
        assert _("Output Formatting") == "Formattazione dell'Output"
        assert _("user config") == "configurazione dell'utente"
        assert _("findfmt Files") == "File di findfmt"


@pytest.mark.parametrize(
    ("num", "expected_matched"),
    [
        (0, "File corrispondenti:"),
        (1, "File corrispondente:"),
        (2, "File corrispondenti:"),
        (10, "File corrispondenti:"),
    ],
)
def test_italian_two_form_plurals(num: int, expected_matched: str) -> None:
    """Verify nplurals=2; plural=(n != 1); maps 1 to singular and 0/2+ to plural."""
    with override_locale("it"):
        assert ngettext("Matched file:", "Matched files:", num) == expected_matched
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"supera la dimensione massima di {num} byte"


def test_italian_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Italian decimal comma, thousands dot [3, 3, 0], sizes, and DD/MM/YYYY fallback."""
    ts_val = dt.datetime(2026, 12, 21, 18, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("it"):
        assert format_integer(3456789, grouping=True) == "3.456.789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6.543.210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/12/2026 " in format_timestamp(ts_val)


def test_italian_accents_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Italian accented filenames align cleanly in tables/trees and emit lang=it."""
    unit_dir = tmp_path / "unità_principale"
    unit_dir.mkdir()
    py_path = unit_dir / "priorità.py"
    md_path = tmp_path / "perché_note.md"
    py_path.write_text("print('ciao')\n", encoding="utf-8")
    md_path.write_text("# guida\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("unità_principale/priorità.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("perché_note.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("it"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "File di findfmt" in tbl
        assert "priorità.py" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "unità_principale" in tree_out
        assert "perché_note.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="it" dir="ltr">' in html_out
        assert "<title>Albero delle Directory</title>" in html_out
        assert "<bdi>priorità.py</bdi>" in html_out


def test_italian_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale it and LANG=it_IT.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "esempio.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "it", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "riepilogo findfmt" in summary_res.output
        assert "File corrispondente:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "it_IT.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Backend:" in diag_res.output
        assert "Configurazione:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "it", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Errore:" in conflict_res.output
        assert "specificare contemporaneamente --dirsfirst e --filesfirst" in conflict_res.output
