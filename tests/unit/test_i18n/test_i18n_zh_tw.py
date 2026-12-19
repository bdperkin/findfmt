"""Comprehensive Traditional Chinese - Taiwan (zh_TW) localization & CJK rendering tests (#238)."""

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


@pytest.mark.parametrize("locale_tag", ["zh_TW", "zh-TW", "zh_TW.UTF-8"])
def test_zh_tw_catalog_loads_gnu_translations(locale_tag: str) -> None:
    """Verify zh_TW compiled .mo catalog loads and uses Taiwan Traditional Chinese terminology."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "zh_TW" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "zh_TW" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "未安裝"
        assert _("Directory Tree") == "目錄樹"
        assert _("Backend: {backend}").format(backend="rust") == "後端\uff1arust"
        assert _("findfmt Files") == "findfmt 檔案"
        assert _("Symlink") == "符號連結"


def test_zh_tw_pluralization_single_form_counts() -> None:
    """Verify nplurals=1; plural=0; maps 0, 1, 2, and 100 to the Taiwan Traditional Chinese form."""
    with override_locale("zh_TW"):
        for count in (0, 1, 2, 100):
            assert ngettext("Matched file:", "Matched files:", count) == "符合的檔案\uff1a"
            msg = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                count,
            ).format(limit=count)
            assert msg == f"超出最大大小限制 {count} 位元組"


def test_zh_tw_numeric_file_size_and_timestamp_formatting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify zh_TW numeric separators, IEC/SI sizes, and fallback strftime pattern."""
    ts = dt.datetime(2026, 12, 18, 9, 15, 30, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _loc: False)

    with override_locale("zh_TW"):
        assert format_integer(1234567, grouping=True) == "1,234,567"
        assert format_number(1234.5, decimals=1, grouping=True) == "1,234.5"
        assert format_size(2048, human_readable=True) == "2.0 KiB"
        assert format_size(2000, si=True) == "2.0 kB"
        assert resolve_time_format() == "%Y年%m月%d日 %H:%M:%S"
        rendered_ts = format_timestamp(ts)
        assert "年" in rendered_ts
        assert "月" in rendered_ts
        assert "日" in rendered_ts


def test_zh_tw_cjk_double_width_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Traditional Chinese headers and CJK filenames render cleanly in table, tree, and HTML."""
    tw_dir = tmp_path / "繁體目錄"
    tw_dir.mkdir()
    tw_file = tw_dir / "範例程式.py"
    ascii_file = tmp_path / "readme.md"
    tw_file.write_text("print('哈囉')\n", encoding="utf-8")
    ascii_file.write_text("# readme\n", encoding="utf-8")

    files = [
        FileInfo(
            path=tw_file,
            relative_path=Path("繁體目錄/範例程式.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=ascii_file,
            relative_path=Path("readme.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("zh_TW"):
        table_output = RichTableFormatter(
            show_size=True,
            human_readable=True,
        ).format(files)
        assert "findfmt 檔案" in table_output
        assert "路徑" in table_output
        assert "標籤" in table_output
        assert "大小" in table_output
        assert str(Path("繁體目錄/範例程式.py")) in table_output
        border_lines = [line for line in table_output.splitlines() if line.startswith(("╭", "╰", "┌", "└"))]
        assert len(border_lines) == 2
        assert cell_width(border_lines[0]) == cell_width(border_lines[1])

        tree_output = RichTreeFormatter(show_size=True, human_readable=True).format(files)
        assert "繁體目錄" in tree_output
        assert "範例程式.py" in tree_output

        html_output = HtmlFormatter(base_href="https://example.com/repo").format(files)
        assert '<html lang="zh-TW" dir="ltr">' in html_output
        assert "<title>目錄樹</title>" in html_output
        assert "<h1>目錄樹</h1>" in html_output
        assert "範例程式.py" in html_output


def test_zh_tw_cli_flag_and_env_override(tmp_path: Path) -> None:
    """Verify CLI --locale zh_TW and LANG=zh_TW localize summary, diagnostics, and errors."""
    sample_file = tmp_path / "測試.py"
    sample_file.write_text("x = 1\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        res_summary = runner.invoke(app, ["--locale", "zh_TW", "--summary", str(tmp_path)])
        assert res_summary.exit_code == 0
        assert "findfmt 摘要" in res_summary.stderr
        assert "符合的檔案\uff1a" in res_summary.stderr
        assert "總大小\uff1a" in res_summary.stderr

        res_env = runner.invoke(
            app,
            ["--summary", str(tmp_path)],
            env={"LANG": "zh_TW.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_env.exit_code == 0
        assert "findfmt 摘要" in res_env.stderr

        res_diag = runner.invoke(app, ["--locale", "zh_TW", "--diagnostics", "--no-config"])
        assert res_diag.exit_code == 0
        assert "後端\uff1a" in res_diag.output
        assert "設定\uff1a無" in res_diag.output

        res_err = runner.invoke(
            app,
            ["--locale", "zh_TW", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "無法同時指定 --dirsfirst 與 --filesfirst" in res_err.stderr
