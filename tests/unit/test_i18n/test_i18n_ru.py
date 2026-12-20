"""Russian (ru) localization, Slavic 3-form plurals, NBSP formatting, and Cyrillic tests (#226)."""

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


@pytest.mark.parametrize("locale_tag", ["ru", "ru_RU", "ru-RU", "ru_RU.UTF-8"])
def test_ru_catalog_artifacts_and_tag_resolution(locale_tag: str) -> None:
    """Verify Russian PO/MO catalogs exist and resolve across POSIX and BCP-47 tags."""
    src_po = REPO_ROOT / "src" / "findfmt" / "locale" / "ru" / "LC_MESSAGES" / "findfmt.po"
    compiled_mo = findfmt.i18n.DEFAULT_LOCALE_DIR / "ru" / "LC_MESSAGES" / "findfmt.mo"
    assert src_po.is_file()
    assert compiled_mo.is_file()

    with override_locale(locale_tag) as resolved:
        assert resolved == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "не установлен"
        assert _("Directory Tree") == "Дерево каталогов"
        assert _("Backend: {backend}").format(backend="rust") == "Движок: rust"


@pytest.mark.parametrize(
    ("n", "matched_label", "byte_unit"),
    [
        (0, "Совпавших файлов:", "байтов"),
        (1, "Совпавший файл:", "байт"),
        (2, "Совпавших файла:", "байта"),
        (3, "Совпавших файла:", "байта"),
        (4, "Совпавших файла:", "байта"),
        (5, "Совпавших файлов:", "байтов"),
        (11, "Совпавших файлов:", "байтов"),
        (12, "Совпавших файлов:", "байтов"),
        (14, "Совпавших файлов:", "байтов"),
        (21, "Совпавший файл:", "байт"),
        (22, "Совпавших файла:", "байта"),
        (24, "Совпавших файла:", "байта"),
        (25, "Совпавших файлов:", "байтов"),
        (101, "Совпавший файл:", "байт"),
        (111, "Совпавших файлов:", "байтов"),
        (112, "Совпавших файлов:", "байтов"),
    ],
)
def test_ru_slavic_three_form_plurals(n: int, matched_label: str, byte_unit: str) -> None:
    """Verify Slavic 3-form Russian pluralization (1, 2-4, 5-0 and teens 11-14)."""
    with override_locale("ru"):
        assert ngettext("Matched file:", "Matched files:", n) == matched_label
        rendered_limit = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            n,
        ).format(limit=n)
        assert rendered_limit == f"превышает максимальный размер {n} {byte_unit}"


def test_ru_nbsp_grouping_comma_decimal_and_dotted_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Russian NBSP thousands grouping, comma decimal, and DD.MM.YYYY fallback."""
    fixed_epoch = dt.datetime(2026, 12, 20, 15, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _loc: False)

    with override_locale("ru"):
        assert format_integer(1234567, grouping=True) == "1\u00a0234\u00a0567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "1\u00a0234\u00a0567,5"
        assert format_size(3072, human_readable=True) == "3,0 KiB"
        assert format_size(3000, si=True) == "3,0 kB"
        assert resolve_time_format() == "%d.%m.%Y %H:%M:%S"
        assert ".2026 " in format_timestamp(fixed_epoch)


def test_ru_cyrillic_renderers_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Cyrillic paths and Russian labels render aligned in table, tree, and HTML."""
    proj_dir = tmp_path / "проект"
    proj_dir.mkdir()
    script_py = proj_dir / "скрипт.py"
    report_md = tmp_path / "отчёт.md"
    script_py.write_text("print('привет')\n", encoding="utf-8")
    report_md.write_text("# Отчёт\n", encoding="utf-8")

    items = [
        FileInfo(
            path=script_py,
            relative_path=Path("проект/скрипт.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=report_md,
            relative_path=Path("отчёт.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("ru"):
        table_rendered = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "Файлы findfmt" in table_rendered
        assert "скрипт.py" in table_rendered
        assert "отчёт.md" in table_rendered
        border_lines = [
            row for row in table_rendered.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))
        ]
        assert len({cell_width(row) for row in border_lines}) == 1

        tree_rendered = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "проект" in tree_rendered
        assert "скрипт.py" in tree_rendered

        html_rendered = HtmlFormatter().format(items)
        assert '<html lang="ru" dir="ltr">' in html_rendered
        assert "<title>Дерево каталогов</title>" in html_rendered
        assert "<bdi>скрипт.py</bdi>" in html_rendered
        assert "<bdi>отчёт.md</bdi>" in html_rendered


def test_ru_cli_invocation_flags_and_env(tmp_path: Path) -> None:
    """Verify --locale ru and LANG=ru_RU.UTF-8 localize CLI output, diagnostics, and errors."""
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    cli = CliRunner()

    with override_locale("C"):
        res_sum = cli.invoke(app, ["--locale", "ru", "--summary", str(tmp_path)])
        assert res_sum.exit_code == 0
        assert "сводка findfmt" in res_sum.output
        assert "Совпавший файл:" in res_sum.output

        res_diag = cli.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "ru_RU.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_diag.exit_code == 0
        assert "Движок:" in res_diag.output
        assert "Конфигурация:" in res_diag.output

        res_err = cli.invoke(
            app,
            ["--locale", "ru", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "Ошибка:" in res_err.output
        assert "--dirsfirst" in res_err.output
