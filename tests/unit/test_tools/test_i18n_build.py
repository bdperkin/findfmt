"""Unit tests for gettext catalog extraction, Hatchling build hook, and sphinx-intl."""

from __future__ import annotations

import gettext
import io
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import tools.hatch_build
from tools.hatch_build import (
    CatalogBuildHook,
    _compile_po_pure_python,
    _generate_mo_bytes,
    _parse_po_entries,
    _unescape_po_str,
    compile_po_to_mo,
)

from tests.unit.conftest import REPO_ROOT

PROJECT_ROOT = REPO_ROOT


def test_unescape_po_str() -> None:
    """Verify PO string unescaping handles valid, escaped, and unquoted strings."""
    assert _unescape_po_str('"hello"') == "hello"
    assert _unescape_po_str('"line1\\nline2"') == "line1\nline2"
    assert _unescape_po_str('"tab\\tspace"') == "tab\tspace"
    assert _unescape_po_str("unquoted") == "unquoted"
    assert _unescape_po_str('  "spaced"  ') == "spaced"
    # Fallback on invalid escape / syntax error
    assert _unescape_po_str('"unclosed') == '"unclosed'


def test_parse_po_entries() -> None:
    """Verify parsing PO content into message identifier and translation pairs."""
    po_text = """
    # Translation header or comment
    msgid ""
    msgstr ""
    "Content-Type: text/plain; charset=UTF-8\\n"

    # Comment 1
    msgid "hello"
    msgstr "hola"

    # Multi-line string
    msgid "multi"
    "line"
    msgstr "multi"
    "linea"

    # Plural form
    msgid "file"
    msgid_plural "files"
    msgstr[0] "archivo"
    msgstr[1] "archivos"
    """
    entries = _parse_po_entries(po_text)
    assert entries["hello"] == "hola"
    assert entries["multiline"] == "multilinea"
    assert entries["file\x00files"] == "archivo\x00archivos"
    assert "" in entries
    assert "charset=UTF-8" in entries[""]


def test_generate_mo_bytes_and_pure_python_compile(tmp_path: Path) -> None:
    """Verify pure-Python MO binary generator creates valid gettext catalogs."""
    entries = {
        "apple": "manzana",
        "orange": "naranja",
    }
    mo_bytes = _generate_mo_bytes(entries)
    assert mo_bytes.startswith(b"\xde\x12\x04\x95")  # Little-endian magic
    po_file = tmp_path / "messages.po"
    mo_file = tmp_path / "messages.mo"
    po_file.write_text(
        'msgid "apple"\nmsgstr "manzana"\n\nmsgid "orange"\nmsgstr "naranja"\n',
        encoding="utf-8",
    )
    _compile_po_pure_python(po_file, mo_file)
    assert mo_file.is_file()
    with mo_file.open("rb") as f:
        catalog = gettext.GNUTranslations(f)

    assert catalog.gettext("apple") == "manzana"
    assert catalog.gettext("orange") == "naranja"
    assert catalog.gettext("banana") == "banana"


def test_compile_po_to_mo_babel_and_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify compile_po_to_mo functions with Babel and falls back gracefully."""
    po_file = tmp_path / "test.po"
    mo_file1 = tmp_path / "test1.mo"
    mo_file2 = tmp_path / "test2.mo"
    po_file.write_text(
        'msgid ""\nmsgstr ""\n\nmsgid "hello"\nmsgstr "bonjour"\n',
        encoding="utf-8",
    )
    # Standard path (uses Babel)
    compile_po_to_mo(po_file, mo_file1)
    assert mo_file1.is_file()
    # Trigger fallback by simulating ImportError
    monkeypatch.setitem(sys.modules, "babel.messages", None)
    compile_po_to_mo(po_file, mo_file2)
    assert mo_file2.is_file()
    with mo_file2.open("rb") as f:
        catalog = gettext.GNUTranslations(f)

    assert catalog.gettext("hello") == "bonjour"


def test_catalog_build_hook_initialize_and_clean(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CatalogBuildHook initializes catalogs and cleans them."""
    hook = CatalogBuildHook(
        root=str(tmp_path),
        config={},
        build_config=MagicMock(),
        metadata=MagicMock(),
        directory=str(tmp_path),
        target_name="wheel",
    )
    # Test initialize when locale root does not exist
    build_data: dict[str, list[str]] = {}
    hook.initialize("0.8.0", build_data)
    assert "artifacts" not in build_data
    # Test clean when locale root does not exist
    hook.clean([])
    # Create dummy locale catalog structure
    po_dir = tmp_path / "src" / "findfmt" / "locale" / "es" / "LC_MESSAGES"
    po_dir.mkdir(parents=True)
    po_file = po_dir / "findfmt.po"
    po_file.write_text('msgid "test"\nmsgstr "prueba"\n', encoding="utf-8")
    hook.initialize("0.8.0", build_data)
    mo_file = po_dir / "findfmt.mo"
    assert mo_file.is_file()
    assert str(mo_file) in build_data["artifacts"]
    # Test clean removes .mo files
    hook.clean([])
    assert not mo_file.is_file()
    # Test clean error handling when unlink fails
    mo_file.touch()
    monkeypatch.setattr(
        Path,
        "unlink",
        MagicMock(side_effect=OSError("Permission denied")),
    )
    hook.clean([])  # Should not raise exception


def test_pure_python_compiler_emits_charset_header(tmp_path: Path) -> None:
    """Verify _compile_po_pure_python emits charset header so gettext decodes UTF-8."""
    po_file = tmp_path / "test.po"
    mo_file = tmp_path / "test.mo"
    po_file.write_text('msgid "size"\nmsgstr "Größe"\n', encoding="utf-8")
    _compile_po_pure_python(po_file, mo_file)
    mo_data = mo_file.read_bytes()
    translations = gettext.GNUTranslations(io.BytesIO(mo_data))
    assert translations.gettext("size") == "Größe"
    assert "charset=UTF-8" in translations.info()["content-type"]


SHIPPED_PO_FILES = sorted(
    (PROJECT_ROOT / "src" / "findfmt" / "locale").glob("*/LC_MESSAGES/findfmt.po"),
)


@pytest.mark.parametrize(
    "po_path",
    SHIPPED_PO_FILES,
    ids=lambda p: p.parent.parent.name,
)
def test_pure_python_and_babel_compilers_agree(tmp_path: Path, po_path: Path) -> None:
    """Verify pure-Python fallback and Babel produce identical translations for all shipped POs."""
    if tools.hatch_build.pofile is None or tools.hatch_build.mofile is None:
        pytest.skip("Babel is not installed")

    pure_mo = tmp_path / "pure.mo"
    babel_mo = tmp_path / "babel.mo"
    _compile_po_pure_python(po_path, pure_mo)
    with po_path.open("r", encoding="utf-8") as f_in:
        catalog = tools.hatch_build.pofile.read_po(f_in)

    with babel_mo.open("wb") as f_out:
        tools.hatch_build.mofile.write_mo(f_out, catalog)

    with pure_mo.open("rb") as f_pure:
        pure_t = gettext.GNUTranslations(f_pure)

    with babel_mo.open("rb") as f_babel:
        babel_t = gettext.GNUTranslations(f_babel)

    entries = _parse_po_entries(po_path.read_text(encoding="utf-8"))
    for msgid in entries:
        if not msgid:
            continue

        if "\x00" in msgid:
            singular, plural = msgid.split("\x00", 1)
            for n in (0, 1, 2, 5):
                assert pure_t.ngettext(singular, plural, n) == babel_t.ngettext(
                    singular,
                    plural,
                    n,
                )
        else:
            assert pure_t.gettext(msgid) == babel_t.gettext(msgid)
