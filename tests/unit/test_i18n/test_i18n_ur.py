"""Comprehensive Urdu (ur) localization, Perso-Arabic RTL, and BiDi isolation tests (#219)."""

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

FSI = "\u2068"
PDI = "\u2069"


@pytest.mark.parametrize("locale_tag", ["ur", "ur_PK", "ur_IN", "ur-PK", "ur_PK.UTF-8"])
def test_ur_catalog_loads_for_posix_and_bcp47_tags(locale_tag: str) -> None:
    """Verify compiled Urdu .mo catalog loads across short, POSIX, and BCP-47 tags."""
    po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "ur" / "LC_MESSAGES" / "findfmt.po"
    mo_path = findfmt.i18n.DEFAULT_LOCALE_DIR / "ur" / "LC_MESSAGES" / "findfmt.mo"
    assert po_path.is_file()
    assert mo_path.is_file()

    with override_locale(locale_tag) as active:
        assert active == locale_tag
        assert get_current_locale() == locale_tag
        assert isinstance(get_current_translation(), gettext.GNUTranslations)
        assert _("not installed") == "انسٹال نہیں ہے"
        assert _("Directory Tree") == "ڈائریکٹری درخت"
        assert _("Backend: {backend}").format(backend="rust") == "بیک اینڈ: rust"


def test_ur_standard_two_form_plural_rules() -> None:
    """Verify nplurals=2; plural=(n != 1); maps 1 to singular and 0/2+ to plural."""
    with override_locale("ur"):
        assert ngettext("Matched file:", "Matched files:", 1) == "مماثل فائل:"
        one_byte = ngettext(
            "exceeds maximum size of {limit} byte",
            "exceeds maximum size of {limit} bytes",
            1,
        ).format(limit=1)
        assert one_byte == "زیادہ سے زیادہ حجم کی حد 1 بائٹ سے تجاوز کر گیا ہے"

        for count in (0, 2, 5, 100):
            assert ngettext("Matched file:", "Matched files:", count) == "مماثل فائلیں:"
            many_bytes = ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                count,
            ).format(limit=count)
            assert many_bytes == f"زیادہ سے زیادہ حجم کی حد {count} بائٹس سے تجاوز کر گیا ہے"


def test_ur_grouping_sizes_and_timestamp_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Urdu [3, 3, 0] grouping, IEC/SI sizes, and DD/MM/YYYY timestamp fallback."""
    fixed_ts = dt.datetime(2026, 12, 19, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    monkeypatch.setattr("findfmt.i18n._sync_system_locale", lambda _name: False)

    with override_locale("ur"):
        assert format_integer(1234567, grouping=True) == "1,234,567"
        assert format_number(1234567.5, decimals=1, grouping=True) == "1,234,567.5"
        assert format_size(4096, human_readable=True) == "4.0 KiB"
        assert format_size(4000, si=True) == "4.0 kB"
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
        assert "/2026 " in format_timestamp(fixed_ts)


def test_ur_rtl_table_tree_and_html_isolation(tmp_path: Path) -> None:
    """Verify Perso-Arabic RTL strings preserve logical order, FSI/PDI balance, and HTML dir=rtl."""
    ur_dir = tmp_path / "منصوبہ"
    ur_dir.mkdir()
    ur_script = ur_dir / "مثال.py"
    diacritic_doc = tmp_path / "خُلاصہ.md"
    ur_script.write_text("print('اردو')\n", encoding="utf-8")
    diacritic_doc.write_text("# خلاصہ\n", encoding="utf-8")

    items = [
        FileInfo(
            path=ur_script,
            relative_path=Path("منصوبہ/مثال.py"),
            tags=frozenset({"python", "text"}),
            size_bytes=2048,
        ),
        FileInfo(
            path=diacritic_doc,
            relative_path=Path("خُلاصہ.md"),
            tags=frozenset({"markdown", "text"}),
            size_bytes=512,
        ),
    ]

    with override_locale("ur"):
        table_rendered = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "findfmt فائلیں" in table_rendered
        assert "مثال.py" in table_rendered
        assert "خُلاصہ.md" in table_rendered
        assert FSI in table_rendered
        for line in table_rendered.splitlines():
            assert line.count(FSI) == line.count(PDI)

        border_lines = [
            line for line in table_rendered.splitlines() if line.startswith(("╭", "│", "├", "╰", "┌", "└"))
        ]
        assert len({cell_width(line) for line in border_lines}) == 1

        tree_rendered = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_size=True,
            human_readable=True,
        ).format(items)
        assert "منصوبہ" in tree_rendered
        assert "مثال.py" in tree_rendered
        assert FSI in tree_rendered
        for line in tree_rendered.splitlines():
            assert line.count(FSI) == line.count(PDI)

        html_rendered = HtmlFormatter().format(items)
        assert '<html lang="ur" dir="rtl">' in html_rendered
        assert "<title>ڈائریکٹری درخت</title>" in html_rendered
        assert "unicode-bidi: isolate;" in html_rendered
        assert "<bdi>مثال.py</bdi>" in html_rendered
        assert "<bdi>خُلاصہ.md</bdi>" in html_rendered


def test_ur_cli_locale_option_and_lang_environment(tmp_path: Path) -> None:
    """Verify --locale ur and LANG=ur_PK.UTF-8 localize CLI summary, diagnostics, and errors."""
    (tmp_path / "script.py").write_text("print('ok')\n", encoding="utf-8")
    cli = CliRunner()

    with override_locale("C"):
        summary_run = cli.invoke(app, ["--locale", "ur", "--summary", str(tmp_path)])
        assert summary_run.exit_code == 0
        assert "findfmt خلاصہ" in summary_run.output
        assert "مماثل فائل:" in summary_run.output

        diag_run = cli.invoke(
            app,
            ["--diagnostics"],
            env={"LANG": "ur_PK.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert diag_run.exit_code == 0
        assert "بیک اینڈ:" in diag_run.output
        assert "کنفیگریشن:" in diag_run.output

        conflict_run = cli.invoke(
            app,
            ["--locale", "ur", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert conflict_run.exit_code == 2
        assert "خرابی:" in conflict_run.output
        assert "--dirsfirst" in conflict_run.output
