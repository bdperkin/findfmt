"""Vietnamese (vi) catalog, 1-form plurals, stacked diacritics, formatting, and CLI tests (#267)."""

from __future__ import annotations

import datetime as dt
import gettext
import locale
import unicodedata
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


@pytest.mark.parametrize("vi_tag", ["vi", "vi_VN", "vi-VN", "vi_VN.UTF-8"])
def test_vietnamese_catalog_and_candidates(vi_tag: str) -> None:
    """Verify compiled Vietnamese .mo loads across tags with VN candidates."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "vi" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "vi" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "vi_VN.UTF-8" in build_locale_candidates("vi")

    with override_locale(vi_tag) as resolved:
        assert resolved == vi_tag
        assert get_current_locale() == vi_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "chưa cài đặt"
        assert _("Directory Tree") == "Cây thư mục"
        assert _("Output Formatting") == "Định dạng đầu ra"
        assert _("Permissions") == "Quyền hạn"
        assert _("Device") == "Thiết bị"
        assert _("user config") == "cấu hình người dùng"
        assert _("findfmt Files") == "Tệp findfmt"


@pytest.mark.parametrize("num", [0, 1, 2, 10, 100])
def test_vietnamese_single_form_plurals(num: int) -> None:
    """Verify nplurals=1; plural=0; maps all counts to a single Vietnamese grammatical form."""
    with override_locale("vi"):
        assert ngettext("Matched file:", "Matched files:", num) == "Tệp khớp:"
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"vượt quá kích thước tối đa {num} byte"


def test_vietnamese_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Vietnamese decimal comma, thousands dot [3, 3, 0], sizes, and DD/MM/YYYY fallback."""
    ts_val = dt.datetime(2026, 12, 27, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("vi"):
        assert format_integer(3456789, grouping=True) == "3.456.789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6.543.210,75"
        assert format_size(6144, human_readable=True) == "6,0 KiB"
        assert format_size(6000, si=True) == "6,0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert "/12/2026 " in formatted_ts


def test_vietnamese_stacked_diacritics_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify NFC/NFD Vietnamese stacked diacritics align cleanly in tables/trees and emit lang=vi."""
    nfc_label = "Tiếng Việt"
    nfd_label = unicodedata.normalize("NFD", nfc_label)
    assert len(nfd_label) > len(nfc_label)
    assert cell_width(nfc_label) == 10
    assert cell_width(nfd_label) == 10

    vi_dir = tmp_path / "tài_liệu"
    vi_dir.mkdir()
    py_path = vi_dir / "cấu_hình_tệp.py"
    md_path = tmp_path / "đường_dẫn_mẫu.md"
    py_path.write_text("print('Xin chào')\n", encoding="utf-8")
    md_path.write_text("# Tổng quan\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("tài_liệu/cấu_hình_tệp.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("đường_dẫn_mẫu.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("vi"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "Tệp findfmt" in tbl
        assert "cấu_hình_tệp.py" in tbl
        assert "đường_dẫn_mẫu.md" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "tài_liệu" in tree_out
        assert "đường_dẫn_mẫu.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="vi" dir="ltr">' in html_out
        assert "<title>Cây thư mục</title>" in html_out
        assert "<bdi>cấu_hình_tệp.py</bdi>" in html_out


def test_vietnamese_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale vi and LANG=vi_VN.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "mẫu.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "vi", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "tóm tắt findfmt" in summary_res.output
        assert "Tệp khớp:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "vi_VN.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "Bộ xử lý:" in diag_res.output
        assert "Cấu hình:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "vi", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "Lỗi:" in conflict_res.output
        assert "Không thể chỉ định đồng thời --dirsfirst và --filesfirst" in conflict_res.output
