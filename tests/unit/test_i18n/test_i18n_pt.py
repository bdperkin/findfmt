"""Comprehensive European Portuguese (pt) localization, formatting, and CLI tests (#223)."""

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


@pytest.mark.parametrize("pt_tag", ["pt", "pt_PT", "pt-PT", "pt_PT.UTF-8"])
def test_pt_european_catalog_and_terminology(pt_tag: str) -> None:
    """Verify compiled European Portuguese .mo catalog loads across POSIX and BCP-47 tags."""
    po_file = REPO_ROOT / "src" / "findfmt" / "locale" / "pt" / "LC_MESSAGES" / "findfmt.po"
    mo_file = findfmt.i18n.DEFAULT_LOCALE_DIR / "pt" / "LC_MESSAGES" / "findfmt.mo"
    assert po_file.is_file()
    assert mo_file.is_file()

    with override_locale(pt_tag) as resolved:
        assert resolved == pt_tag
        assert get_current_locale() == pt_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "não instalado"
        assert _("Directory Tree") == "Árvore de Diretórios"
        assert _("findfmt Files") == "Ficheiros findfmt"
        assert _("Symlink") == "Ligação Simbólica"


def test_pt_two_form_pluralization_rules() -> None:
    """Verify nplurals=2; plural=(n != 1); maps 1 to singular and 0/2+ to plural."""
    with override_locale("pt"):
        assert ngettext("Matched file:", "Matched files:", 1) == "Ficheiro correspondente:"
        singular_msg = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            1,
        ).format(limit=1)
        assert singular_msg.endswith("o tamanho máximo de 1 byte")
        assert "exceeds" not in singular_msg

        for total in (0, 2, 10, 100):
            assert ngettext("Matched file:", "Matched files:", total) == "Ficheiros correspondentes:"
            plural_msg = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                total,
            ).format(limit=total)
            assert plural_msg.endswith(f"o tamanho máximo de {total} bytes")
            assert "exceeds" not in plural_msg


def test_pt_decimal_comma_thousands_dot_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Portuguese decimal comma, thousands dot [3, 3, 0], sizes, and DD/MM/YYYY fallback."""
    sample_epoch = dt.datetime(2026, 12, 19, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("pt"):
        assert format_integer(1234567, grouping=True) == "1.234.567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "1.234.567,5"
        assert format_size(3072, human_readable=True) == "3,0 KiB"
        assert format_size(3000, si=True) == "3,0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(sample_epoch)


def test_pt_diacritics_across_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Portuguese diacritics and cedillas keep borders aligned across formatters."""
    sec_dir = tmp_path / "secção"
    sec_dir.mkdir()
    py_file = sec_dir / "configuração.py"
    md_file = tmp_path / "relatório_ação.md"
    py_file.write_text("print('olá')\n", encoding="utf-8")
    md_file.write_text("# relatório\n", encoding="utf-8")

    entries = [
        FileInfo(
            path=py_file,
            relative_path=Path("secção/configuração.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=3072,
        ),
        FileInfo(
            path=md_file,
            relative_path=Path("relatório_ação.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("pt"):
        table_text = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "Ficheiros findfmt" in table_text
        assert "configuração.py" in table_text
        assert "relatório_ação.md" in table_text
        rows = [line for line in table_text.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in rows}) == 1

        tree_text = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "secção" in tree_text
        assert "configuração.py" in tree_text

        html_doc = HtmlFormatter().format(entries)
        assert '<html lang="pt" dir="ltr">' in html_doc
        assert "<title>Árvore de Diretórios</title>" in html_doc
        assert "<bdi>configuração.py</bdi>" in html_doc
        assert "<bdi>relatório_ação.md</bdi>" in html_doc


def test_pt_cli_locale_and_lang_environment(tmp_path: Path) -> None:
    """Verify --locale pt and LANG=pt_PT.UTF-8 localize CLI summary, diagnostics, and errors."""
    (tmp_path / "exemplo.py").write_text("print('ok')\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        res_summary = runner.invoke(app, ["--locale", "pt", "--summary", str(tmp_path)])
        assert res_summary.exit_code == 0
        assert "resumo findfmt" in res_summary.output
        assert "Ficheiro correspondente:" in res_summary.output

        res_diag = runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "pt_PT.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_diag.exit_code == 0
        assert "Motor:" in res_diag.output
        assert "Configuração:" in res_diag.output

        res_err = runner.invoke(
            app,
            ["--locale", "pt", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "Não é possível especificar simultaneamente --dirsfirst" in res_err.output
        assert "--filesfirst" in res_err.output
