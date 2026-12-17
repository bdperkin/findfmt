"""Regression tests for #971: plural header regex, hatch_build .mo compiler, and catalog helpers."""

from __future__ import annotations

import importlib.metadata
import json
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from tools.hatch_build import _parse_po_entries
from tools.i18n_catalog_helpers import (
    init_po_pure_python,
    prune_untranslated_obsolete,
    resolve_package_version,
    sanitize_po_locations,
)
from tools.i18n_po_format import is_untranslated_block
from tools.i18n_po_parser import parse_po_catalog, parse_po_header
from tools.i18n_prompts import (
    build_plural_prompt,
    build_system_prompt,
    get_plural_rule_spec,
    parse_plural_forms_header,
)
from tools.i18n_translate import TranslationConfig, translate_po_file
from tools.i18n_validation import mask_plural_placeholders, validate_po_file

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("header", "expected_n", "expected_expr"),
    [
        ("Plural-Forms: nplurals=2; plural=(n != 1);\\n", 2, "(n != 1)"),
        ("Plural-Forms: nplurals=2; plural=(n > 1);\n", 2, "(n > 1)"),
        ("Plural-Forms: nplurals=1; plural=0", 1, "0"),
        (
            (
                "Plural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : "
                "n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\\n"
            ),
            3,
            "(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2)",
        ),
        (
            (
                "Plural-Forms: nplurals=4; plural=(n % 100 == 1 ? 0 : n % 100 == 2 ? 1 : "
                "(n % 100 == 3 || n % 100 == 4) ? 2 : 3);\\n"
            ),
            4,
            "(n % 100 == 1 ? 0 : n % 100 == 2 ? 1 : (n % 100 == 3 || n % 100 == 4) ? 2 : 3)",
        ),
        (
            (
                "Plural-Forms: nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : "
                "n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5);\\n"
            ),
            6,
            "(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5)",
        ),
    ],
)
def test_parse_plural_forms_header_preserves_n_expressions(
    header: str,
    expected_n: int,
    expected_expr: str,
) -> None:
    """Verify _PLURAL_HEADER_RE never truncates plural expressions containing literal 'n'."""
    assert parse_plural_forms_header(header) == (expected_n, expected_expr)


@pytest.mark.parametrize(
    ("locale_tag", "expected_family", "expected_n"),
    [
        ("pt-BR", "two-form-zero-singular", 2),
        ("zh-CN", "one-form", 1),
        ("hi", "two-form-zero-singular", 2),
        ("bn", "two-form-zero-singular", 2),
        ("pa", "two-form-zero-singular", 2),
        ("ur", "two-form-standard", 2),
        ("cs", "three-form-czech", 3),
        ("sk", "three-form-czech", 3),
        ("he", "three-form-hebrew", 3),
        ("ro", "three-form-romanian", 3),
        ("lt", "three-form-lithuanian", 3),
        ("lv", "three-form-latvian", 3),
        ("sl", "four-form-slovenian", 4),
        ("ar", "six-form-arabic", 6),
    ],
)
def test_plural_rule_specs_bcp47_and_tier_1_3(
    locale_tag: str,
    expected_family: str,
    expected_n: int,
) -> None:
    """Verify BCP-47 hyphen normalization and Tier 1-3 plural family mappings."""
    spec = get_plural_rule_spec(locale_tag)
    assert spec.family == expected_family
    assert spec.nplurals == expected_n
    assert len(spec.form_descriptions) == expected_n
    assert "enlace simbólico" in build_system_prompt("es-ES")


def test_hatch_build_skips_fuzzy_and_empty_plurals() -> None:
    """Verify _parse_po_entries skips fuzzy entries and untranslated multi-form plural slots."""
    po_text = (
        "#, fuzzy\n"
        'msgid ""\n'
        'msgstr "Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        "#, fuzzy\n"
        '#~ msgid "old"\n'
        '#~ msgstr "viejo"\n\n'
        'msgid "Clean"\n'
        'msgstr "Limpio"\n\n'
        "#, fuzzy, python-brace-format\n"
        'msgid "Fuzzy {x}"\n'
        'msgstr "Borroso {x}"\n\n'
        'msgid "Empty plural"\n'
        'msgid_plural "Empty plurals"\n'
        'msgstr[0] ""\n'
        'msgstr[1] ""\n\n'
        'msgid "Empty arabic"\n'
        'msgid_plural "Empty arabics"\n'
        'msgstr[0] ""\n'
        'msgstr[1] ""\n'
        'msgstr[2] ""\n'
        'msgstr[3] ""\n'
        'msgstr[4] ""\n'
        'msgstr[5] ""\n\n'
        'msgid "One file"\n'
        'msgid_plural "{n} files"\n'
        'msgstr[0] "Un archivo"\n'
        'msgstr[1] "{n} archivos"\n\n'
        'msgid "Spaced"\n'
        "\n"
        'msgstr "Espaciado"\n'
    )
    entries = _parse_po_entries(po_text)
    assert "" in entries
    assert entries["Clean"] == "Limpio"
    assert "Fuzzy {x}" not in entries
    assert "Empty plural\x00Empty plurals" not in entries
    assert "Empty arabic\x00Empty arabics" not in entries
    assert entries["One file\x00{n} files"] == "Un archivo\x00{n} archivos"
    assert entries["Spaced"] == "Espaciado"


def test_plural_placeholder_masking_and_incomplete_arity_translation(tmp_path: Path) -> None:
    """Verify disjoint __PH_N__ masking across singular/plural and incomplete arity detection."""
    m_s, m_p, combined = mask_plural_placeholders("File {a}", "Files {b} and {c}")
    assert m_s == "File __PH_0__"
    assert m_p == "Files __PH_1__ and __PH_2__"
    assert combined == {"__PH_0__": "{a}", "__PH_1__": "{b}", "__PH_2__": "{c}"}

    prompt = build_plural_prompt("File {a}", "Files {b}", "ru")
    assert "__PH_0__" in prompt
    assert "__PH_1__" in prompt

    partial_ar_block = 'msgid "One {a}"\nmsgid_plural "Many {b}"\nmsgstr[0] "x {a}"\nmsgstr[1] "y {b}"\n'
    assert is_untranslated_block(partial_ar_block, expected_nplurals=6) is not None
    assert is_untranslated_block(partial_ar_block, expected_nplurals=2) is None

    po_path = tmp_path / "es.po"
    po_path.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Language: es\\n"\n'
        '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n'
        'msgid "File {a}"\n'
        'msgid_plural "Files {b}"\n'
        'msgstr[0] ""\n'
        'msgstr[1] ""\n',
        encoding="utf-8",
    )

    def _transport(_sys: str, _usr: str, _cfg: TranslationConfig) -> str:
        return json.dumps(["Archivo __PH_0__", "Archivos __PH_1__"])

    res = translate_po_file(po_path, "es", TranslationConfig(transport=_transport))
    assert res.translated_entries == 1
    parsed = parse_po_catalog(po_path.read_text(encoding="utf-8"))
    assert parsed[0].msgstrs == ("Archivo {a}", "Archivos {b}")


def test_catalog_helpers_version_sanitization_init_and_prune(tmp_path: Path) -> None:
    """Verify dynamic version fallback, isolated/UNC path sanitization, pure-Python init, and prune."""
    assert resolve_package_version() != "0.8.0"
    fake_root = tmp_path / "proj"
    fake_root.mkdir()
    (fake_root / "pyproject.toml").write_text(
        '[tool.hatch.version]\nfallback-version = "9.8.7"\n',
        encoding="utf-8",
    )
    no_ver_root = tmp_path / "proj_no_ver"
    no_ver_root.mkdir()
    (no_ver_root / "pyproject.toml").write_text("[project]\nname = 'findfmt'\n", encoding="utf-8")
    with patch(
        "tools.i18n_catalog_helpers.importlib.metadata.version",
        side_effect=importlib.metadata.PackageNotFoundError("findfmt"),
    ):
        assert resolve_package_version(fake_root) == "9.8.7"
        assert resolve_package_version(no_ver_root) == "0.0.0"
        assert resolve_package_version(tmp_path / "empty") == "0.0.0"

    loc_po = tmp_path / "loc.po"
    loc_po.write_text(
        "#: \u2068/workspace/my repo/findfmt/src/findfmt/cli.py\u2069:12 "
        "\u2068/workspace/my repo/findfmt/src/findfmt/my file.py\u2069:34\n"
        "#: \\\\server\\share\\findfmt\\src\\findfmt\\core.py:56\n"
        'msgid "ok"\nmsgstr "ok"\n',
        encoding="utf-8",
    )
    sanitize_po_locations(loc_po, root=tmp_path)
    sanitized = loc_po.read_text(encoding="utf-8")
    assert "src/findfmt/cli.py:12" in sanitized
    assert "\u2068src/findfmt/my file.py\u2069:34" in sanitized
    assert "src/findfmt/core.py:56" in sanitized
    assert "\\\\server" not in sanitized

    pot_path = tmp_path / "findfmt.pot"
    pot_path.write_text(
        "#, fuzzy, c-format\n"
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=CHARSET\\n"\n\n'
        'msgid "One"\n'
        'msgid_plural "{n} items"\n'
        'msgstr[0] ""\n'
        'msgstr[1] ""\n',
        encoding="utf-8",
    )
    ar_po = tmp_path / "ar" / "LC_MESSAGES" / "findfmt.po"
    init_po_pure_python("ar", pot_path, ar_po)
    ar_text = ar_po.read_text(encoding="utf-8")
    assert "fuzzy" not in ar_text
    assert "#, c-format" in ar_text
    headers = parse_po_header(ar_text)
    assert headers is not None
    assert headers["language"] == "ar"
    assert headers["plural-forms"].startswith("nplurals=6;")
    assert validate_po_file(ar_po) == []
    assert parse_po_catalog(ar_text)[0].msgstr_indices == (0, 1, 2, 3, 4, 5)

    # Pure-Python init also updates existing Language and Plural-Forms header lines cleanly.
    pot_existing = tmp_path / "existing.pot"
    pot_existing.write_text(
        "#, fuzzy\n"
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=CHARSET\\n"\n'
        '"Language: \\n"\n'
        '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n'
        'msgid "Hello"\n'
        'msgstr ""\n',
        encoding="utf-8",
    )
    ja_po = tmp_path / "ja" / "LC_MESSAGES" / "findfmt.po"
    init_po_pure_python("ja", pot_existing, ja_po)
    ja_headers = parse_po_header(ja_po.read_text(encoding="utf-8"))
    assert ja_headers is not None
    assert ja_headers["language"] == "ja"
    assert ja_headers["plural-forms"] == "nplurals=1; plural=0;"

    # Prune preserves EOF newline and handles empty files.
    prune_po = tmp_path / "prune.po"
    prune_po.write_text(
        'msgid "Keep"\nmsgstr "Mantener"\n\n#~ msgid "Drop"\n#~ msgstr ""\n',
        encoding="utf-8",
    )
    assert prune_untranslated_obsolete(prune_po) == 1
    assert prune_po.read_text(encoding="utf-8").endswith("\n")
    empty_po = tmp_path / "empty.po"
    empty_po.write_text("", encoding="utf-8")
    assert prune_untranslated_obsolete(empty_po) == 0
