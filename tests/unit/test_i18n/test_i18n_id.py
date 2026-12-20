"""Indonesian (id) localization, single-form plurals, and formatting tests (#227)."""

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


@pytest.mark.parametrize("tag", ["id", "id_ID", "id-ID", "id_ID.UTF-8"])
def test_id_catalog_loading_and_tags(tag: str) -> None:
    """Verify Indonesian PO/MO catalogs exist and load across regional and BCP-47 tags."""
    po_file = REPO_ROOT / "src" / "findfmt" / "locale" / "id" / "LC_MESSAGES" / "findfmt.po"
    mo_file = findfmt.i18n.DEFAULT_LOCALE_DIR / "id" / "LC_MESSAGES" / "findfmt.mo"
    assert po_file.is_file()
    assert mo_file.is_file()

    with override_locale(tag) as current:
        assert current == tag
        assert get_current_locale() == tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "tidak terpasang"
        assert _("Directory Tree") == "Pohon Direktori"
        assert _("Backend: {backend}").format(backend="rust") == "Backend: rust"


@pytest.mark.parametrize("qty", [0, 1, 2, 5, 11, 21, 100])
def test_id_single_form_pluralization(qty: int) -> None:
    """Verify Indonesian invariant single-form pluralization across all counts."""
    with override_locale("id"):
        assert ngettext("Matched file:", "Matched files:", qty) == "Berkas yang cocok:"
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            qty,
        ).format(limit=qty)
        assert limit_text == f"melebihi ukuran maksimum {qty} bita"


def test_id_period_thousands_comma_decimal_and_slash_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Indonesian period thousands grouping, comma decimal, and DD/MM/YYYY fallback."""
    sample_ts = dt.datetime(2026, 12, 20, 16, 45, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _val: False)

    with override_locale("id"):
        assert format_integer(1234567, grouping=True) == "1.234.567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "1.234.567,5"
        assert format_size(3072, human_readable=True) == "3,0 KiB"
        assert format_size(3000, si=True) == "3,0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(sample_ts)


def test_id_table_tree_and_html_formatting(tmp_path: Path) -> None:
    """Verify Indonesian labels and paths render cleanly across table, tree, and HTML."""
    folder = tmp_path / "proyek"
    folder.mkdir()
    py_file = folder / "skrip.py"
    md_file = tmp_path / "laporan.md"
    py_file.write_text("print('halo')\n", encoding="utf-8")
    md_file.write_text("# Laporan\n", encoding="utf-8")

    entries = [
        FileInfo(
            path=py_file,
            relative_path=Path("proyek/skrip.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=md_file,
            relative_path=Path("laporan.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("id"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "Berkas findfmt" in tbl
        assert "skrip.py" in tbl
        assert "laporan.md" in tbl
        frame_rows = [ln for ln in tbl.splitlines() if ln.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(ln) for ln in frame_rows}) == 1

        tree = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "proyek" in tree
        assert "skrip.py" in tree

        html_doc = HtmlFormatter().format(entries)
        assert '<html lang="id" dir="ltr">' in html_doc
        assert "<title>Pohon Direktori</title>" in html_doc
        assert "<bdi>skrip.py</bdi>" in html_doc
        assert "<bdi>laporan.md</bdi>" in html_doc


def test_id_cli_locale_and_env_override(tmp_path: Path) -> None:
    """Verify --locale id and LANG=id_ID.UTF-8 localize CLI summary, diagnostics, and errors."""
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        summary_out = runner.invoke(app, ["--locale", "id", "--summary", str(tmp_path)])
        assert summary_out.exit_code == 0
        assert "ringkasan findfmt" in summary_out.output
        assert "Berkas yang cocok:" in summary_out.output

        diag_out = runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "id_ID.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_out.exit_code == 0
        assert "Backend:" in diag_out.output
        assert "Konfigurasi:" in diag_out.output

        conflict_out = runner.invoke(
            app,
            ["--locale", "id", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_out.exit_code == 2
        assert "Kesalahan:" in conflict_out.output
        assert "--dirsfirst" in conflict_out.output
