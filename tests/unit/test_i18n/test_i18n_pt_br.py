"""Brazilian Portuguese (pt_BR) regional catalog, plurals, formatting, and CLI tests (#224)."""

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


@pytest.mark.parametrize("br_locale", ["pt_BR", "pt-BR", "pt_BR.UTF-8"])
def test_pt_br_catalog_and_brazilian_terminology(br_locale: str) -> None:
    """Verify compiled pt_BR .mo loads and uses Brazilian terminology distinct from pt."""
    catalog_po = REPO_ROOT / "src" / "findfmt" / "locale" / "pt_BR" / "LC_MESSAGES" / "findfmt.po"
    catalog_mo = findfmt.i18n.DEFAULT_LOCALE_DIR / "pt_BR" / "LC_MESSAGES" / "findfmt.mo"
    assert catalog_po.is_file()
    assert catalog_mo.is_file()

    with override_locale(br_locale) as current:
        assert current == br_locale
        assert get_current_locale() == br_locale
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("findfmt Files") == "Arquivos findfmt"
        assert _("Symlink") == "Link Simbólico"
        assert _("User") == "Usuário"
        assert _("Tags") == "Tags"
        assert _("Backend: {backend}").format(backend="rust") == "Backend: rust"

    with override_locale("pt"):
        assert _("findfmt Files") == "Ficheiros findfmt"
        assert _("User") == "Utilizador"


@pytest.mark.parametrize(
    ("qty", "expected_label", "expected_unit"),
    [
        (0, "Arquivo correspondente:", "0 byte"),
        (1, "Arquivo correspondente:", "1 byte"),
        (2, "Arquivos correspondentes:", "2 bytes"),
        (5, "Arquivos correspondentes:", "5 bytes"),
        (100, "Arquivos correspondentes:", "100 bytes"),
    ],
)
def test_pt_br_zero_singular_plural_forms(qty: int, expected_label: str, expected_unit: str) -> None:
    """Verify pt_BR uses zero-singular nplurals=2; plural=(n > 1); (0 and 1 singular, 2+ plural)."""
    with override_locale("pt_BR"):
        assert ngettext("Matched file:", "Matched files:", qty) == expected_label
        msg = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            qty,
        ).format(limit=qty)
        assert msg.endswith(f"o tamanho máximo de {expected_unit}")
        assert "exceeds" not in msg


def test_pt_br_numbers_sizes_and_date_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Brazilian decimal comma, thousands dot [3, 3, 0], sizes, and DD/MM/YYYY dates."""
    epoch = dt.datetime(2026, 12, 21, 16, 45, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("pt_BR"):
        assert format_integer(2345678, grouping=True) == "2.345.678"
        assert format_number(9876543.25, decimals=2, grouping=True) == "9.876.543,25"
        assert format_size(4096, human_readable=True) == "4,0 KiB"
        assert format_size(4000, si=True) == "4,0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/12/2026 " in format_timestamp(epoch)


def test_pt_br_formatters_and_bcp47_html_lang(tmp_path: Path) -> None:
    """Verify Brazilian Portuguese diacritics align in tables/trees and HTML emits pt-BR."""
    pkg_dir = tmp_path / "módulo_padrão"
    pkg_dir.mkdir()
    code_path = pkg_dir / "integração.py"
    doc_path = tmp_path / "documentação_usuário.md"
    code_path.write_text("print('olá brasil')\n", encoding="utf-8")
    doc_path.write_text("# guia\n", encoding="utf-8")

    items = [
        FileInfo(
            path=code_path,
            relative_path=Path("módulo_padrão/integração.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=4096,
        ),
        FileInfo(
            path=doc_path,
            relative_path=Path("documentação_usuário.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=256,
        ),
    ]

    with override_locale("pt_BR"):
        table_str = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "Arquivos findfmt" in table_str
        assert "integração.py" in table_str
        frame_rows = [
            line for line in table_str.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))
        ]
        assert len({cell_width(line) for line in frame_rows}) == 1

        tree_str = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "módulo_padrão" in tree_str
        assert "documentação_usuário.md" in tree_str

        html_str = HtmlFormatter().format(items)
        assert '<html lang="pt-BR" dir="ltr">' in html_str
        assert "<title>Árvore de Diretórios</title>" in html_str
        assert "<bdi>integração.py</bdi>" in html_str


def test_pt_br_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale pt_BR and LANG=pt_BR.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "principal.py").write_text("print('ok')\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        sum_res = runner.invoke(app, ["--locale", "pt_BR", "--summary", str(tmp_path)])
        assert sum_res.exit_code == 0
        assert "resumo do findfmt" in sum_res.output
        assert "Arquivo correspondente:" in sum_res.output

        diag_res = runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "pt_BR.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Backend:" in diag_res.output
        assert "Configuração:" in diag_res.output

        err_res = runner.invoke(
            app,
            ["--locale", "pt_BR", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert err_res.exit_code == 2
        assert "Não é possível especificar --dirsfirst e --filesfirst simultaneamente" in err_res.output
