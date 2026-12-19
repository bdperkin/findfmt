"""Comprehensive British English (en_GB) localization, UK dates, and flag-swap tests (#234)."""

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
from findfmt.utils.strings import format_timestamp
from tests.unit.conftest import REPO_ROOT


@pytest.mark.parametrize("locale_tag", ["en_GB", "en-GB", "en_GB.UTF-8"])
def test_en_gb_catalog_loads_uk_spellings(locale_tag: str) -> None:
    """Verify en_GB compiled .mo catalog loads and applies UK spelling adaptations."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "en_GB" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "en_GB" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("1. Output Serialization & Styling") == "1. Output Serialisation & Styling"
        us_color = "col" + "or"
        ansi_policy_msgid = f'ANSI {us_color} policy ("auto", "always", "never", or boolean).'
        assert _(ansi_policy_msgid) == 'ANSI colour policy ("auto", "always", "never", or boolean).'
        assert (
            _("All default entries below are commented out; uncomment to customize.")
            == "All default entries below are commented out; uncomment to customise."
        )


def test_en_gb_pluralization_and_uk_date_numeric_formatting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify en_GB n!=1 plurals, UK DD/MM/YYYY fallback (distinct from en_US), and numbers."""
    ts = dt.datetime(2026, 12, 18, 9, 15, 30, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _loc: False)

    with override_locale("en_GB"):
        assert ngettext("Matched file:", "Matched files:", 0) == "Matched files:"
        assert ngettext("Matched file:", "Matched files:", 1) == "Matched file:"
        assert ngettext("Matched file:", "Matched files:", 2) == "Matched files:"
        assert format_integer(1234567, grouping=True) == "1,234,567"
        assert format_number(1234.5, decimals=1, grouping=True) == "1,234.5"
        assert format_size(2048, human_readable=True) == "2.0 KiB"
        assert format_size(2000, si=True) == "2.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(ts)

    with override_locale("en_US"):
        assert resolve_time_format() == "%b %d %H:%M"


def test_en_gb_cli_html_and_flag_swap(tmp_path: Path) -> None:
    """Verify CLI --locale en_GB, LANG=en_GB.UTF-8, HTML lang=en-GB, and US/UK flag swap."""
    sample_file = tmp_path / "script.py"
    sample_file.write_text("x = 1\n", encoding="utf-8")
    runner = CliRunner()

    with override_locale("C"):
        res_cfg = runner.invoke(app, ["--locale", "en_GB", "--generate-config"])
        assert res_cfg.exit_code == 0
        assert "1. Output Serialisation & Styling" in res_cfg.output
        assert "ANSI colour policy" in res_cfg.output
        assert "uncomment to customise." in res_cfg.output
        us_color = "col" + "or"
        assert f'# {us_color} = "auto"' in res_cfg.output

        res_help = runner.invoke(
            app,
            ["--help-all"],
            env={"LANG": "en_GB.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_help.exit_code == 0
        assert "suppresses coloured output" in res_help.output
        assert "NO_COLOR" in res_help.output

    with override_locale("en_GB"):
        html_output = HtmlFormatter(base_href="https://example.com/repo").format(
            [
                FileInfo(
                    path=sample_file,
                    relative_path=Path("script.py"),
                    tags=frozenset({"python"}),
                    size_bytes=6,
                ),
            ],
        )
        assert '<html lang="en-GB" dir="ltr">' in html_output

    flags_dir = REPO_ROOT / "docs" / "source" / "_static" / "flags"
    us_svg = (flags_dir / "en.svg").read_text(encoding="utf-8")
    uk_svg = (flags_dir / "en_GB.svg").read_text(encoding="utf-8")
    assert "#3C3B6E" in us_svg
    assert "uk-clip" not in us_svg
    assert "uk-clip" in uk_svg
    assert "#012169" in uk_svg
