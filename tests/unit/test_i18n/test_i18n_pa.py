"""Punjabi (pa) Gurmukhi catalog, South Asian numbering, and CLI localization tests (#220)."""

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


@pytest.mark.parametrize("locale_tag", ["pa", "pa_IN", "pa-IN", "pa_IN.UTF-8"])
def test_punjabi_catalog_loading_and_territory_resolution(locale_tag: str) -> None:
    """Ensure Gurmukhi Punjabi .po/.mo files load across tag forms and map to IN territory."""
    po_file = REPO_ROOT / "src" / "findfmt" / "locale" / "pa" / "LC_MESSAGES" / "findfmt.po"
    mo_file = findfmt.i18n.DEFAULT_LOCALE_DIR / "pa" / "LC_MESSAGES" / "findfmt.mo"
    assert po_file.is_file()
    assert mo_file.is_file()
    assert "pa_IN.UTF-8" in build_locale_candidates("pa")

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "ਇੰਸਟਾਲ ਨਹੀਂ ਹੈ"
        assert _("Directory Tree") == "ਡਾਇਰੈਕਟਰੀ ਟ੍ਰੀ"
        assert _("Backend: {backend}").format(backend="rust") == "ਬੈਕਐਂਡ: rust"
        assert _("Configuration: {status}").format(status="default") == "ਸੰਰਚਨਾ: default"


@pytest.mark.parametrize(
    ("count", "expected_matched", "expected_limit"),
    [
        (0, "ਮੇਲ ਖਾਂਦੀ ਫਾਈਲ:", "ਵੱਧ ਤੋਂ ਵੱਧ ਆਕਾਰ ਸੀਮਾ ਤੋਂ ਵੱਧ ਹੈ: 0 ਬਾਈਟ"),
        (1, "ਮੇਲ ਖਾਂਦੀ ਫਾਈਲ:", "ਵੱਧ ਤੋਂ ਵੱਧ ਆਕਾਰ ਸੀਮਾ ਤੋਂ ਵੱਧ ਹੈ: 1 ਬਾਈਟ"),
        (2, "ਮੇਲ ਖਾਂਦੀਆਂ ਫਾਈਲਾਂ:", "ਵੱਧ ਤੋਂ ਵੱਧ ਆਕਾਰ ਸੀਮਾ ਤੋਂ ਵੱਧ ਹੈ: 2 ਬਾਈਟਾਂ"),
        (5, "ਮੇਲ ਖਾਂਦੀਆਂ ਫਾਈਲਾਂ:", "ਵੱਧ ਤੋਂ ਵੱਧ ਆਕਾਰ ਸੀਮਾ ਤੋਂ ਵੱਧ ਹੈ: 5 ਬਾਈਟਾਂ"),
        (10, "ਮੇਲ ਖਾਂਦੀਆਂ ਫਾਈਲਾਂ:", "ਵੱਧ ਤੋਂ ਵੱਧ ਆਕਾਰ ਸੀਮਾ ਤੋਂ ਵੱਧ ਹੈ: 10 ਬਾਈਟਾਂ"),
    ],
)
def test_punjabi_two_form_zero_singular_plurals(
    count: int,
    expected_matched: str,
    expected_limit: str,
) -> None:
    """Verify CLDR/Babel nplurals=2; plural=(n > 1); maps 0 and 1 to singular and 2+ to plural."""
    with override_locale("pa"):
        assert ngettext("Matched file:", "Matched files:", count) == expected_matched
        limit_msg = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            count,
        ).format(limit=count)
        assert limit_msg == expected_limit


def test_punjabi_lakh_crore_numbers_sizes_and_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify South Asian [3, 2, 0] lakh/crore grouping, IEC/SI sizes, and DD/MM/YYYY dates."""
    fixed_ts = dt.datetime(2026, 12, 21, 9, 45, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("pa"):
        assert format_integer(9876543, grouping=True) == "98,76,543"
        assert format_number(4567890.25, decimals=2, grouping=True) == "45,67,890.25"
        assert format_size(5120, human_readable=True) == "5.0 KiB"
        assert format_size(5000, si=True) == "5.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/12/2026 " in format_timestamp(fixed_ts)

    with override_locale("pa_IN"):
        assert format_integer(9876543, grouping=True) == "98,76,543"

    with override_locale("pa_PK"):
        assert format_integer(9876543, grouping=True) == "9,876,543"


def test_punjabi_gurmukhi_rendering_in_table_tree_and_html(tmp_path: Path) -> None:
    """Verify Gurmukhi vowel signs and combining marks keep table borders and HTML LTR aligned."""
    src_dir = tmp_path / "ਪੰਜਾਬੀ_ਦਸਤਾਵੇਜ਼"
    src_dir.mkdir()
    script_path = src_dir / "ਸਕ੍ਰਿਪਟ.py"
    readme_path = tmp_path / "readme.txt"
    script_path.write_text("print('ਪੰਜਾਬੀ')\n", encoding="utf-8")
    readme_path.write_text("hello\n", encoding="utf-8")

    entries = [
        FileInfo(
            path=script_path,
            relative_path=Path("ਪੰਜਾਬੀ_ਦਸਤਾਵੇਜ਼/ਸਕ੍ਰਿਪਟ.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=readme_path,
            relative_path=Path("readme.txt"),
            tags=frozenset({"text"}),
            size_bytes=64,
        ),
    ]

    with override_locale("pa"):
        rendered_table = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "findfmt ਫਾਈਲਾਂ" in rendered_table
        assert "ਸਕ੍ਰਿਪਟ.py" in rendered_table
        box_lines = [
            row for row in rendered_table.splitlines() if row.startswith(("╭", "│", "├", "╰", "┌", "└"))
        ]
        assert len({cell_width(row) for row in box_lines}) == 1

        rendered_tree = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(entries)
        assert "ਪੰਜਾਬੀ_ਦਸਤਾਵੇਜ਼" in rendered_tree
        assert "ਸਕ੍ਰਿਪਟ.py" in rendered_tree

        rendered_html = HtmlFormatter().format(entries)
        assert '<html lang="pa" dir="ltr">' in rendered_html
        assert "<title>ਡਾਇਰੈਕਟਰੀ ਟ੍ਰੀ</title>" in rendered_html
        assert "<bdi>ਸਕ੍ਰਿਪਟ.py</bdi>" in rendered_html


def test_punjabi_cli_invocation_flag_and_env(tmp_path: Path) -> None:
    """Verify --locale pa and LANG=pa_IN.UTF-8 localize CLI output, diagnostics, and errors."""
    (tmp_path / "demo.py").write_text("x = 1\n", encoding="utf-8")
    cli = CliRunner()

    with override_locale("C"):
        summary_out = cli.invoke(app, ["--locale", "pa", "--summary", str(tmp_path)])
        assert summary_out.exit_code == 0
        assert "findfmt ਸੰਖੇਪ" in summary_out.output
        assert "ਮੇਲ ਖਾਂਦੀ ਫਾਈਲ:" in summary_out.output

        env_diag = cli.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "pa_IN.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert env_diag.exit_code == 0
        assert "ਬੈਕਐਂਡ:" in env_diag.output
        assert "ਸੰਰਚਨਾ:" in env_diag.output

        conflict_err = cli.invoke(
            app,
            ["--locale", "pa", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_err.exit_code == 2
        assert "ਗਲਤੀ:" in conflict_err.output
        assert "--dirsfirst" in conflict_err.output
