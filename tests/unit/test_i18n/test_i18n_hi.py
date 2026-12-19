"""Comprehensive Hindi (hi) localization, Devanagari, and South Asian numbering tests (#217)."""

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


@pytest.mark.parametrize("locale_tag", ["hi", "hi_IN", "hi-IN", "hi_IN.UTF-8"])
def test_hi_catalog_loads_gnu_translations(locale_tag: str) -> None:
    """Verify Hindi compiled .mo catalog loads for short, POSIX, and BCP-47 locale tags."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "hi" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "hi" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "इंस्टॉल नहीं है"
        assert _("Directory Tree") == "निर्देशिका ट्री"
        assert _("Backend: {backend}").format(backend="rust") == "बैकएंड: rust"


def test_hi_pluralization_two_form_zero_singular() -> None:
    """Verify nplurals=2; plural=(n > 1); uses singular for 0 and 1, plural for 2+."""
    with override_locale("hi"):
        for count in (0, 1):
            assert ngettext("Matched file:", "Matched files:", count) == "मिलान फ़ाइल:"
            msg = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                count,
            ).format(limit=count)
            assert msg == f"अधिकतम आकार सीमा {count} बाइट से अधिक है"

        for count in (2, 5, 100):
            assert ngettext("Matched file:", "Matched files:", count) == "मिलान फ़ाइलें:"
            msg = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                count,
            ).format(limit=count)
            assert msg == f"अधिकतम आकार सीमा {count} बाइट्स से अधिक है"


def test_hi_south_asian_numbering_file_size_and_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Hindi lakh/crore grouping [3, 2, 0], IEC/SI sizes, and DD/MM/YYYY fallback."""
    ts = dt.datetime(2026, 12, 18, 9, 15, 30, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _loc: False)

    with override_locale("hi"):
        assert format_integer(1234567, grouping=True) == "12,34,567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "12,34,567.5"
        assert format_size(2048, human_readable=True) == "2.0 KiB"
        assert format_size(2000, si=True) == "2.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        rendered_ts = format_timestamp(ts)
        assert "/2026 " in rendered_ts


def test_hi_devanagari_conjuncts_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Devanagari headers, conjuncts, and combining marks render cleanly across formatters."""
    hi_dir = tmp_path / "निर्देशिका"
    hi_dir.mkdir()
    hi_file = hi_dir / "स्क्रिप्ट.py"
    ascii_file = tmp_path / "readme.md"
    hi_file.write_text("print('नमस्ते')\n", encoding="utf-8")
    ascii_file.write_text("# readme\n", encoding="utf-8")

    files = [
        FileInfo(
            path=hi_file,
            relative_path=Path("निर्देशिका/स्क्रिप्ट.py"),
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

    with override_locale("hi"):
        table_output = RichTableFormatter(
            show_size=True,
            human_readable=True,
        ).format(files)
        assert "findfmt फ़ाइलें" in table_output
        assert "पथ" in table_output
        assert "टैग" in table_output
        assert "आकार" in table_output
        assert str(Path("निर्देशिका/स्क्रिप्ट.py")) in table_output
        border_lines = [line for line in table_output.splitlines() if line.startswith(("╭", "╰", "┌", "└"))]
        assert len(border_lines) == 2
        assert cell_width(border_lines[0]) == cell_width(border_lines[1])

        tree_output = RichTreeFormatter(show_size=True, human_readable=True).format(files)
        assert "निर्देशिका" in tree_output
        assert "स्क्रिप्ट.py" in tree_output

        html_output = HtmlFormatter(base_href="https://example.com/repo").format(files)
        assert '<html lang="hi" dir="ltr">' in html_output
        assert "<title>निर्देशिका ट्री</title>" in html_output
        assert "<h1>निर्देशिका ट्री</h1>" in html_output
        assert "स्क्रिप्ट.py" in html_output


def test_hi_cli_flag_and_env_override(tmp_path: Path) -> None:
    """Verify CLI --locale hi and LANG=hi_IN.UTF-8 localize summary, diagnostics, and errors."""
    one_dir = tmp_path / "one"
    one_dir.mkdir()
    (one_dir / "पहली.py").write_text("x = 1\n", encoding="utf-8")
    two_dir = tmp_path / "two"
    two_dir.mkdir()
    (two_dir / "पहली.py").write_text("x = 1\n", encoding="utf-8")
    (two_dir / "दूसरी.py").write_text("y = 2\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        res_one = runner.invoke(app, ["--locale", "hi", "--summary", str(one_dir)])
        assert res_one.exit_code == 0
        assert "findfmt सारांश" in res_one.stderr
        assert "मिलान फ़ाइल:" in res_one.stderr
        assert "कुल आकार:" in res_one.stderr

        res_two = runner.invoke(
            app,
            ["--summary", str(two_dir)],
            env={"LANG": "hi_IN.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_two.exit_code == 0
        assert "मिलान फ़ाइलें:" in res_two.stderr

        res_diag = runner.invoke(app, ["--locale", "hi", "--diagnostics", "--no-config"])
        assert res_diag.exit_code == 0
        assert "बैकएंड:" in res_diag.output
        assert "कॉन्फ़िगरेशन: कोई नहीं" in res_diag.output

        res_err = runner.invoke(
            app,
            ["--locale", "hi", "--dirsfirst", "--filesfirst", str(one_dir)],
        )
        assert res_err.exit_code == 2
        assert "--dirsfirst और --filesfirst" in res_err.stderr
