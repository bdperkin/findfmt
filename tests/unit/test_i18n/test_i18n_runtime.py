"""Unit tests for internationalization (i18n) runtime engine and pluralization rules."""

from __future__ import annotations

import gettext
import locale
import struct
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from findfmt.i18n import (
    _,
    _try_apply_locale_candidate,
    detect_locale,
    detect_locales,
    get_current_locale,
    get_current_translation,
    locale_callback,
    ngettext,
    override_locale,
    reset_locale,
    set_locale,
)

if TYPE_CHECKING:
    from pathlib import Path


def _generate_mo_bytes(entries: dict[str, str]) -> bytes:
    """Generate binary GNU gettext .mo file payload in pure Python.

    Args:
        entries: Mapping of msgid to msgstr.

    Returns:
        Bytes representing a valid binary .mo catalog.
    """
    items = sorted(entries.items())
    num_strings = len(items)
    orig_tab_offset = 28
    trans_tab_offset = orig_tab_offset + num_strings * 8
    strings_offset = trans_tab_offset + num_strings * 8
    orig_tab: list[tuple[int, int]] = []
    trans_tab: list[tuple[int, int]] = []
    data = bytearray()
    for orig, _msgstr in items:
        orig_bytes = orig.encode("utf-8") + b"\x00"
        orig_tab.append((len(orig_bytes) - 1, strings_offset + len(data)))
        data.extend(orig_bytes)

    for _orig, trans in items:
        trans_bytes = trans.encode("utf-8") + b"\x00"
        trans_tab.append((len(trans_bytes) - 1, strings_offset + len(data)))
        data.extend(trans_bytes)

    header = struct.pack(
        "<7I",
        0x950412DE,  # magic
        0,  # format revision
        num_strings,
        orig_tab_offset,
        trans_tab_offset,
        0,  # hash table size
        0,  # hash table offset
    )
    tab1 = b"".join(struct.pack("<2I", length, offset) for length, offset in orig_tab)
    tab2 = b"".join(struct.pack("<2I", length, offset) for length, offset in trans_tab)
    return header + tab1 + tab2 + bytes(data)


def _create_plural_catalog(
    tmp_path: Path,
    lang: str,
    plural_header: str,
    forms: list[str],
) -> Path:
    """Create a temporary .mo catalog with custom plural forms header."""
    po_dir = tmp_path / lang / "LC_MESSAGES"
    po_dir.mkdir(parents=True, exist_ok=True)
    mo_path = po_dir / "findfmt.mo"
    mo_data = _generate_mo_bytes(
        {
            "": f"Content-Type: text/plain; charset=UTF-8\nPlural-Forms: {plural_header}\n",
            "file\x00files": "\x00".join(forms),
        },
    )
    mo_path.write_bytes(mo_data)
    return tmp_path


def test_detect_locale_posix_precedence() -> None:
    """Verify standard POSIX precedence order: LANGUAGE -> LC_ALL -> LC_MESSAGES -> LANG -> C."""
    env1 = {
        "LANGUAGE": "es_ES:es",
        "LC_ALL": "fr_FR",
        "LC_MESSAGES": "de_DE",
        "LANG": "it_IT",
    }
    assert detect_locale(env1) == "es_ES"
    env2 = {"LC_ALL": "fr_FR", "LC_MESSAGES": "de_DE", "LANG": "it_IT"}
    assert detect_locale(env2) == "fr_FR"
    env3 = {"LC_MESSAGES": "de_DE", "LANG": "it_IT"}
    assert detect_locale(env3) == "de_DE"
    env4 = {"LANG": "it_IT"}
    assert detect_locale(env4) == "it_IT"
    env5 = {"LANGUAGE": "", "LC_ALL": "", "LC_MESSAGES": "", "LANG": ""}
    assert detect_locale(env5) == "C"
    assert detect_locale({}) == "C"
    detected = detect_locale()
    assert isinstance(detected, str)
    assert len(detected) > 0


def test_detect_locales_deduplication_and_order() -> None:
    """Verify detect_locales handles colon-separated lists and deduplication."""
    env = {
        "LANGUAGE": "es_ES:es:es_ES",
        "LC_ALL": "fr_FR",
        "LC_MESSAGES": "de_DE",
        "LANG": "es",
    }
    locales = detect_locales(env)
    assert locales == ["es_ES", "es", "fr_FR", "de_DE"]
    assert detect_locales({}) == ["C"]
    active_locales = detect_locales()
    assert isinstance(active_locales, list)
    assert len(active_locales) >= 1


def test_get_current_locale_and_translation() -> None:
    """Verify get_current_locale and get_current_translation return active state."""
    with override_locale("C"):
        assert get_current_locale() == "C"
        trans = get_current_translation()
        assert isinstance(trans, gettext.NullTranslations)


def test_set_locale_explicit_c_and_posix() -> None:
    """Verify setting C or POSIX initializes NullTranslations without disk lookup."""
    assert set_locale("C") == "C"
    assert isinstance(get_current_translation(), gettext.NullTranslations)
    assert set_locale("POSIX") == "POSIX"
    assert isinstance(get_current_translation(), gettext.NullTranslations)


def test_set_locale_none_and_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify set_locale(None) and reset_locale detect from environment."""
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("LANGUAGE", "ja_JP")
    res = reset_locale()
    assert res == "ja_JP"
    assert get_current_locale() == "ja_JP"
    monkeypatch.delenv("LANGUAGE", raising=False)
    monkeypatch.setenv("LC_ALL", "C")
    assert reset_locale() == "C"


def test_override_locale_context_manager() -> None:
    """Verify override_locale temporarily modifies locale and restores original on exit."""
    set_locale("C")
    assert get_current_locale() == "C"
    with override_locale("fr_FR") as active:
        assert active == "fr_FR"
        assert get_current_locale() == "fr_FR"

    assert get_current_locale() == "C"

    def _raise_error() -> None:
        msg = "test error"
        raise RuntimeError(msg)

    with override_locale("de_DE"):
        assert get_current_locale() == "de_DE"
        with pytest.raises(RuntimeError, match="test error"):
            _raise_error()

    assert get_current_locale() == "C"


def test_locale_callback() -> None:
    """Verify Typer eager callback sets the active locale when given."""
    with override_locale("C"):
        assert locale_callback("es_ES") == "es_ES"
        assert get_current_locale() == "es_ES"
        assert locale_callback(None) is None
        assert get_current_locale() == "es_ES"


def test_gettext_and_ngettext_fallback() -> None:
    """Verify _ and ngettext work with English fallback when no catalog is present."""
    with override_locale("C"):
        assert _("Hello world") == "Hello world"
        assert ngettext("{n} file", "{n} files", 1) == "{n} file"
        assert ngettext("{n} file", "{n} files", 0) == "{n} files"
        assert ngettext("{n} file", "{n} files", 5) == "{n} files"


def test_catalog_translation_with_mo(tmp_path: Path) -> None:
    """Verify translation lookup using an active mock MO catalog."""
    _create_plural_catalog(
        tmp_path,
        "es",
        "nplurals=2; plural=(n != 1);",
        ["archivo", "archivos"],
    )
    with override_locale("es", localedir=tmp_path):
        assert _("Unknown message") == "Unknown message"
        assert ngettext("file", "files", 1) == "archivo"
        assert ngettext("file", "files", 2) == "archivos"


def test_detect_locale_empty_tokens() -> None:
    """Verify detect_locale skips empty tokens in LANGUAGE and honors POSIX C precedence."""
    env1 = {"LANGUAGE": " : : ", "LC_ALL": "es_ES"}
    assert detect_locale(env1) == "es_ES"
    env2 = {"LANGUAGE": "::", "LC_ALL": "   "}
    assert detect_locale(env2) == "C"
    assert detect_locale({"LANGUAGE": "es:fr", "LC_ALL": "C"}) == "C"
    assert detect_locale({"LANGUAGE": "es:fr", "LC_ALL": "C.UTF-8"}) == "C.UTF-8"
    assert detect_locale({"LANGUAGE": "es:fr", "LANG": "C.utf8"}) == "C.utf8"


def test_set_locale_logs_or_raises_on_undecodable_catalog(tmp_path: Path) -> None:
    """Verify set_locale issues a warning and falls back when catalog has undecodable strings."""
    mo_path = tmp_path / "de" / "LC_MESSAGES" / "findfmt.mo"
    mo_path.parent.mkdir(parents=True, exist_ok=True)
    mo_bytes = _generate_mo_bytes({"size": "Größe"})
    mo_path.write_bytes(mo_bytes)
    with override_locale(None):
        with pytest.warns(UserWarning, match="Failed to load translation catalog"):
            active = set_locale("de", localedir=tmp_path)

        assert active == "de"
        assert get_current_translation().gettext("size") == "size"


def test_failed_locale_candidate_leaves_categories_unchanged() -> None:
    """Verify a failing candidate in _try_apply_locale_candidate leaves categories unchanged."""
    before_time = locale.setlocale(locale.LC_TIME)
    before_num = locale.setlocale(locale.LC_NUMERIC)
    calls: list[tuple[int, str | None]] = []

    def fake_setlocale(cat: int, val: str | None = None) -> str:
        calls.append((cat, val))
        err_msg = "unsupported locale"
        raise locale.Error(err_msg)

    with patch("findfmt.i18n.locale.setlocale", side_effect=fake_setlocale):
        assert _try_apply_locale_candidate("nonexistent_locale_xyz") is False

    assert calls == [(locale.LC_ALL, "nonexistent_locale_xyz")]
    assert locale.setlocale(locale.LC_TIME) == before_time
    assert locale.setlocale(locale.LC_NUMERIC) == before_num
