"""Korean (ko) catalog, single-form plurals, Hangul CJK width, formatting, and CLI tests (#258)."""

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


@pytest.mark.parametrize("ko_tag", ["ko", "ko_KR", "ko-KR", "ko_KR.UTF-8"])
def test_korean_catalog_josa_and_candidates(ko_tag: str) -> None:
    """Verify compiled Korean .mo loads across tags with KR candidates and natural josa."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "ko" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "ko" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()
    assert "ko_KR.UTF-8" in build_locale_candidates("ko")

    with override_locale(ko_tag) as resolved:
        assert resolved == ko_tag
        assert get_current_locale() == ko_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "설치되지 않음"
        assert _("Directory Tree") == "디렉터리 트리"
        assert _("Output Formatting") == "출력 형식 지정"
        assert _("user config") == "사용자 구성"
        assert _("findfmt Files") == "findfmt 파일 목록"
        assert "을(를)" in _("Error: Input file '{path}' not found.").format(path="sample.py")


@pytest.mark.parametrize("num", [0, 1, 2, 5, 100])
def test_korean_single_form_plurals(num: int) -> None:
    """Verify nplurals=1; plural=0; maps all counts to a single Korean grammatical form."""
    with override_locale("ko"):
        assert ngettext("Matched file:", "Matched files:", num) == "일치한 파일:"
        limit_text = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            num,
        ).format(limit=num)
        assert limit_text == f"최대 크기({num}바이트)를 초과했습니다"


def test_korean_numbers_sizes_and_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Korean decimal dot, thousands comma [3, 3, 0], sizes, and YYYY년 MM월 DD일 fallback."""
    ts_val = dt.datetime(2026, 12, 23, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("ko"):
        assert format_integer(3456789, grouping=True) == "3,456,789"
        assert format_number(6543210.75, decimals=2, grouping=True) == "6,543,210.75"
        assert format_size(6144, human_readable=True) == "6.0 KiB"
        assert format_size(6000, si=True) == "6.0 kB"
        assert resolve_time_format() == "%Y년 %m월 %d일 %H:%M:%S"
        formatted_ts = format_timestamp(ts_val)
        assert "2026년 12월 " in formatted_ts
        assert "일 " in formatted_ts


def test_korean_hangul_cjk_alignment_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Hangul double-width glyphs align cleanly in tables/trees and emit lang=ko."""
    assert cell_width("한글") == 4
    assert cell_width("설정_파일.py") == 12

    ko_dir = tmp_path / "문서_모음"
    ko_dir.mkdir()
    py_path = ko_dir / "핵심_모듈.py"
    md_path = tmp_path / "안내서.md"
    py_path.write_text("print('안녕')\n", encoding="utf-8")
    md_path.write_text("# 안내\n", encoding="utf-8")

    records = [
        FileInfo(
            path=py_path,
            relative_path=Path("문서_모음/핵심_모듈.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=6144,
        ),
        FileInfo(
            path=md_path,
            relative_path=Path("안내서.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=128,
        ),
    ]

    with override_locale("ko"):
        tbl = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "findfmt 파일 목록" in tbl
        assert "핵심_모듈.py" in tbl
        border_rows = [row for row in tbl.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))]
        assert len({cell_width(row) for row in border_rows}) == 1

        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(records)
        assert "문서_모음" in tree_out
        assert "안내서.md" in tree_out

        html_out = HtmlFormatter().format(records)
        assert '<html lang="ko" dir="ltr">' in html_out
        assert "<title>디렉터리 트리</title>" in html_out
        assert "<bdi>핵심_모듈.py</bdi>" in html_out


def test_korean_cli_flag_and_lang_env(tmp_path: Path) -> None:
    """Verify --locale ko and LANG=ko_KR.UTF-8 localize summary, diagnostics, and errors."""
    (tmp_path / "예제.py").write_text("x = 42\n", encoding="utf-8")
    cli_runner = CliRunner()

    with override_locale("C"):
        summary_res = cli_runner.invoke(app, ["--locale", "ko", "--summary", str(tmp_path)])
        assert summary_res.exit_code == 0
        assert "findfmt 요약" in summary_res.output
        assert "일치한 파일:" in summary_res.output

        diag_res = cli_runner.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "ko_KR.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_res.exit_code == 0
        assert "백엔드:" in diag_res.output
        assert "구성:" in diag_res.output

        conflict_res = cli_runner.invoke(
            app,
            ["--locale", "ko", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_res.exit_code == 2
        assert "오류:" in conflict_res.output
        assert "--dirsfirst와 --filesfirst 옵션은 동시에 지정할 수 없습니다" in conflict_res.output
