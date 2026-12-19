"""Comprehensive Simplified Chinese (zh_CN) localization & CJK rendering tests (#216)."""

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


@pytest.mark.parametrize("locale_tag", ["zh_CN", "zh-CN", "zh_CN.UTF-8"])
def test_zh_cn_catalog_loads_gnu_translations(locale_tag: str) -> None:
    """Verify zh_CN compiled .mo catalog loads for POSIX and BCP-47 locale tags."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "zh_CN" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "zh_CN" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "未安装"
        assert _("Directory Tree") == "目录树"
        assert _("Backend: {backend}").format(backend="rust") == "后端\uff1arust"


def test_zh_cn_pluralization_single_form_counts() -> None:
    """Verify nplurals=1; plural=0; maps 0, 1, 2, and 100 to the single Chinese form."""
    with override_locale("zh_CN"):
        for count in (0, 1, 2, 100):
            assert ngettext("Matched file:", "Matched files:", count) == "匹配的文件\uff1a"
            msg = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                count,
            ).format(limit=count)
            assert msg == f"超出最大大小限制 {count} 字节"


def test_zh_cn_numeric_file_size_and_timestamp_formatting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify zh_CN numeric separators, IEC/SI sizes, and fallback strftime pattern."""
    ts = dt.datetime(2026, 12, 18, 9, 15, 30, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _loc: False)

    with override_locale("zh_CN"):
        assert format_integer(1234567, grouping=True) == "1,234,567"
        assert format_number(1234.5, decimals=1, grouping=True) == "1,234.5"
        assert format_size(2048, human_readable=True) == "2.0 KiB"
        assert format_size(2000, si=True) == "2.0 kB"
        assert resolve_time_format() == "%Y年%m月%d日 %H:%M:%S"
        rendered_ts = format_timestamp(ts)
        assert "年" in rendered_ts
        assert "月" in rendered_ts
        assert "日" in rendered_ts


def test_zh_cn_cjk_double_width_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Simplified Chinese headers and CJK filenames render cleanly in table, tree, and HTML."""
    cn_dir = tmp_path / "中文目录"
    cn_dir.mkdir()
    cn_file = cn_dir / "示例脚本.py"
    ascii_file = tmp_path / "readme.md"
    cn_file.write_text("print('你好')\n", encoding="utf-8")
    ascii_file.write_text("# readme\n", encoding="utf-8")

    files = [
        FileInfo(
            path=cn_file,
            relative_path=Path("中文目录/示例脚本.py"),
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

    with override_locale("zh_CN"):
        table_output = RichTableFormatter(
            show_size=True,
            human_readable=True,
        ).format(files)
        assert "findfmt 文件" in table_output
        assert "路径" in table_output
        assert "标签" in table_output
        assert "大小" in table_output
        assert str(Path("中文目录/示例脚本.py")) in table_output
        border_lines = [line for line in table_output.splitlines() if line.startswith(("╭", "╰", "┌", "└"))]
        assert len(border_lines) == 2
        assert cell_width(border_lines[0]) == cell_width(border_lines[1])

        tree_output = RichTreeFormatter(show_size=True, human_readable=True).format(files)
        assert "中文目录" in tree_output
        assert "示例脚本.py" in tree_output

        html_output = HtmlFormatter(base_href="https://example.com/repo").format(files)
        assert '<html lang="zh-CN" dir="ltr">' in html_output
        assert "<title>目录树</title>" in html_output
        assert "<h1>目录树</h1>" in html_output
        assert "示例脚本.py" in html_output


def test_zh_cn_cli_flag_and_env_override(tmp_path: Path) -> None:
    """Verify CLI --locale zh_CN and LANG=zh_CN localize summary, diagnostics, and errors."""
    sample_file = tmp_path / "测试.py"
    sample_file.write_text("x = 1\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        res_summary = runner.invoke(app, ["--locale", "zh_CN", "--summary", str(tmp_path)])
        assert res_summary.exit_code == 0
        assert "findfmt 摘要" in res_summary.stderr
        assert "匹配的文件\uff1a" in res_summary.stderr
        assert "总大小\uff1a" in res_summary.stderr

        res_env = runner.invoke(
            app,
            ["--summary", str(tmp_path)],
            env={"LANG": "zh_CN.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_env.exit_code == 0
        assert "findfmt 摘要" in res_env.stderr

        res_diag = runner.invoke(app, ["--locale", "zh_CN", "--diagnostics", "--no-config"])
        assert res_diag.exit_code == 0
        assert "后端\uff1a" in res_diag.output
        assert "配置\uff1a无" in res_diag.output

        res_err = runner.invoke(
            app,
            ["--locale", "zh_CN", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "不能同时指定 --dirsfirst 和 --filesfirst" in res_err.stderr
