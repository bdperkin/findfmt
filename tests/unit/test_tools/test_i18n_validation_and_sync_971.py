"""Regression tests for #971: PO header/arity/BiDi/Rich-stack validation and sync checks."""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from tools.i18n_po_checks import are_rich_tags_balanced
from tools.i18n_po_parser import parse_po_catalog, parse_po_header
from tools.i18n_sync import (
    check_catalog_completeness,
    discover_locales,
    find_fuzzy_entries,
    find_obsolete_entries,
    scan_source_entries,
    scan_source_msgids,
    sync_pending_locales,
)
from tools.i18n_sync_checks import (
    _extract_call_msgid,
    check_relative_po_locations,
)
from tools.i18n_sync_checks import (
    scan_source_msgids as scan_source_msgids_direct,
)
from tools.i18n_validation import validate_message_pair, validate_po_file

if TYPE_CHECKING:
    from pathlib import Path


def _header(lang: str, nplurals: int, expr: str) -> str:
    """Build a valid gettext PO header block for test catalogs."""
    return (
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        f'"Language: {lang}\\n"\n'
        f'"Plural-Forms: nplurals={nplurals}; plural={expr};\\n"\n\n'
    )


def test_po_header_and_plural_arity_validation(tmp_path: Path) -> None:
    """Verify mandatory header checks and exact contiguous 0..nplurals-1 arity enforcement."""
    # Header edge cases: non-colon line ignored, duplicate empty msgid ignored.
    dup_header_text = (
        'msgid ""\nmsgstr ""\n"no-colon-line\\n"\n"Language: es\\n"\n\nmsgid ""\nmsgstr "Language: fr\\n"\n'
    )
    parsed_hdr = parse_po_header(dup_header_text)
    assert parsed_hdr == {"language": "es"}

    no_hdr = tmp_path / "no_hdr.po"
    no_hdr.write_text('msgid "Hi"\nmsgstr "Hola"\n', encoding="utf-8")
    assert any("missing PO header" in err for err in validate_po_file(no_hdr))

    bad_hdr = tmp_path / "bad_hdr.po"
    bad_hdr.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=ASCII\\n"\n'
        '"Language: \\n"\n'
        '"Plural-Forms: nplurals=0; plural=0;\\n"\n',
        encoding="utf-8",
    )
    hdr_errs = validate_po_file(bad_hdr)
    assert any("Content-Type" in err for err in hdr_errs)
    assert any("Language" in err for err in hdr_errs)
    assert any("Plural-Forms" in err for err in hdr_errs)

    # Gap in indices [0, 2] on 3-form Slavic catalog fails arity check.
    gap_ru = tmp_path / "ru_gap.po"
    gap_ru.write_text(
        _header("ru", 3, "(n%10==1 && n%100!=11 ? 0 : 1)")
        + 'msgid "One"\nmsgid_plural "Many"\nmsgstr[0] "Один"\nmsgstr[2] "Много"\n',
        encoding="utf-8",
    )
    entries = parse_po_catalog(gap_ru.read_text(encoding="utf-8"))
    assert entries[0].msgstr_indices == (0, 2)
    assert any("expected [0, 1, 2]" in err for err in validate_po_file(gap_ru))


@pytest.mark.parametrize(
    ("lang", "nplurals", "expr"),
    [
        ("ja", 1, "0"),
        ("es", 2, "(n != 1)"),
        ("ru", 3, "(n%10==1 && n%100!=11 ? 0 : 1)"),
        ("sl", 4, "(n%100==1 ? 0 : n%100==2 ? 1 : n%100==3 || n%100==4 ? 2 : 3)"),
        ("ar", 6, "(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : 4)"),
    ],
)
def test_validate_po_file_accepts_valid_1_2_3_4_6_form_plurals(
    tmp_path: Path,
    lang: str,
    nplurals: int,
    expr: str,
) -> None:
    """Verify 1-, 2-, 3-, 4-, and 6-form plural catalogs validate cleanly when complete."""
    po_path = tmp_path / f"{lang}.po"
    slots = "".join(f'msgstr[{i}] "form {i}: {{n}}"\n' for i in range(nplurals))
    po_path.write_text(
        _header(lang, nplurals, expr) + 'msgid "One: {n}"\nmsgid_plural "Many: {n}"\n' + slots,
        encoding="utf-8",
    )
    assert validate_po_file(po_path) == []


def test_validate_message_pair_flags_bidi_rich_stack_and_numeric_formats() -> None:
    """Verify CLI flag checks, BiDi control rejection, stacked Rich balance, and numeric format specs."""
    # CLI flag preservation in validate_message_pair (singular, plural, and CJK-adjacent flags)
    flag_errs = validate_message_pair("Use --format json", "Usar --formato json")
    assert any("Missing or translated CLI flag" in err for err in flag_errs)
    assert validate_message_pair("Use -t and --format", "-tオプションと--format形式") == []
    assert (
        validate_message_pair(
            "One file",
            "Un archivo",
            msgid_plural="{n} files (see --limit)",
        )
        == []
    )

    # BiDi override/isolate controls rejected unless present in source
    bidi_errs = validate_message_pair("Hello", "Hola \u202eoverride")
    assert any("Unexpected BiDi control" in err and "U+202E" in err for err in bidi_errs)
    assert validate_message_pair("Hi \u200e", "Hola \u200e", msgid_plural="His \u200e") == []

    # Stacked Rich tag matching catches cross-nesting and mismatched closing names
    assert are_rich_tags_balanced(["[bold]", "[cyan]", "[/cyan]", "[/bold]"]) is True
    assert are_rich_tags_balanced(["[link=https://example.com]", "[/link]"]) is True
    assert are_rich_tags_balanced(["[bold]", "[cyan]", "[/bold]", "[/cyan]"]) is False
    assert are_rich_tags_balanced(["[bold]", "[/cyan]"]) is False
    cross_errs = validate_message_pair(
        "[bold][cyan]Hi[/cyan][/bold]",
        "[bold][cyan]Hola[/bold][/cyan]",
    )
    assert any("Unbalanced Rich markup tags" in err for err in cross_errs)

    # Numeric-safe trial formatting accepts integer, grouping, float, and string specs
    assert validate_message_pair("{n:d} {n:,} {x:.1f} {s:>5s}", "{n:d} {n:,} {x:.1f} {s:>5s}") == []
    assert validate_message_pair("One item", "Un elemento", msgid_plural="{n} items") == []
    assert validate_message_pair("One item", "{n} elementos", msgid_plural="{n} items") == []
    union_errs = validate_message_pair("One {name}", "{name}: {count}", msgid_plural="{count} files")
    assert any("does not match singular" in err for err in union_errs)


def test_sync_checks_bidirectional_drift_fuzzy_lines_obsolete_and_autodiscovery(
    tmp_path: Path,
) -> None:
    """Verify N_()/ngettext extraction, bidirectional drift, file-level fuzzy lines, and #~ detection."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text(
        'a = N_("Deferred")\nb = ngettext("One file", "{n} files", count)\nc = _("Active")\n',
        encoding="utf-8",
    )
    assert scan_source_entries(src_dir) == {
        ("Deferred", None),
        ("One file", "{n} files"),
        ("Active", None),
    }
    assert scan_source_msgids(src_dir) == {"Deferred", "One file", "Active"}
    assert scan_source_msgids_direct(src_dir) == {"Deferred", "One file", "Active"}
    call_node = ast.parse('x = N_("Hi")\n').body[0]
    assert isinstance(call_node, ast.Assign)
    assert isinstance(call_node.value, ast.Call)
    assert _extract_call_msgid(call_node.value) == "Hi"
    non_call = ast.parse('x = other("Hi")\n').body[0]
    assert isinstance(non_call, ast.Assign)
    assert isinstance(non_call.value, ast.Call)
    assert _extract_call_msgid(non_call.value) is None

    # Accurate 1-based file-level line numbers for fuzzy and obsolete entries
    po_text = (
        _header("ru", 3, "(n%10==1 && n%100!=11 ? 0 : 1)")
        + 'msgid "Active"\nmsgstr "Активно"\n\n'
        + "#, fuzzy\n"
        + 'msgid "Deferred"\nmsgstr "Отложено"\n\n'
        + '#~ msgid "Legacy"\n#~ msgstr "Устаревшее"\n'
    )
    lines = po_text.splitlines()
    expected_fuzzy_line = lines.index('msgid "Deferred"') + 1
    expected_obs_line = lines.index('#~ msgid "Legacy"') + 1
    assert find_fuzzy_entries(po_text) == [(expected_fuzzy_line, "Deferred")]
    assert find_obsolete_entries(po_text) == [(expected_obs_line, "Legacy")]
    multiline_obs = (
        '#~ msgid ""\n'
        '#~ "Line one "\n'
        '#~ "line two"\n'
        '#~ msgstr "Old"\n\n'
        '#~ msgid "Adjacent1"\n'
        '#~ msgid "Adjacent2"\n'
    )
    assert find_obsolete_entries(multiline_obs) == [
        (1, "Line one line two"),
        (6, "Adjacent1"),
        (7, "Adjacent2"),
    ]

    # Relative location check handles empty #: lines and missing files
    loc_file = tmp_path / "empty_loc.po"
    loc_file.write_text("#:\n#: src/findfmt/cli.py:1\n", encoding="utf-8")
    assert check_relative_po_locations(loc_file) == []
    assert check_relative_po_locations(tmp_path / "missing.po") == []

    # Bidirectional drift + auto-discovered locale + obsolete entry reporting
    loc_dir = tmp_path / "locale"
    loc_dir.mkdir()
    (loc_dir / "findfmt.pot").write_text(
        _header("en", 2, "(n != 1)")
        + 'msgid "Active"\nmsgstr ""\n\n'
        + 'msgid "One file"\nmsgid_plural "{n} files_stale"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
        + 'msgid "Stale POT"\nmsgstr ""\n',
        encoding="utf-8",
    )
    ru_po = loc_dir / "ru" / "LC_MESSAGES" / "findfmt.po"
    ru_po.parent.mkdir(parents=True)
    ru_po.write_text(po_text, encoding="utf-8")
    assert discover_locales(loc_dir, "findfmt") == ("ru",)

    errs = check_catalog_completeness(loc_dir, source_dir=src_dir)
    assert any("missing source string 'Deferred'" in e for e in errs)
    assert any("stale POT entry 'Stale POT'" in e for e in errs)
    assert any("stale PO entry 'Deferred'" in e for e in errs)
    assert any(f":{expected_fuzzy_line}: fuzzy entry 'Deferred'" in e for e in errs)
    assert any(f":{expected_obs_line}: obsolete entry 'Legacy'" in e for e in errs)

    # Explicit complete_locales override in sync_pending_locales
    with patch("tools.i18n_sync.translate_catalogs", return_value=0) as mock_tr:
        assert sync_pending_locales(loc_dir, complete_locales=("en", "ru")) == 0
        mock_tr.assert_not_called()
