"""Unit tests for tools/i18n.py catalog CLI, starter catalogs, sphinx-intl, and path hygiene."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import tools.i18n
from tools.i18n import (
    _get_working_dir,
    _sanitize_po_locations,
    _to_rel_path_str,
    compile_catalogs,
    extract_messages,
    init_catalog,
    main,
    update_catalogs,
)

from findfmt.i18n import _, override_locale
from tests.unit.conftest import REPO_ROOT

PROJECT_ROOT = REPO_ROOT


def test_tools_i18n_extract_messages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify extract_messages with pybabel, xgettext, and failure fallback."""
    pot_file = tmp_path / "findfmt.pot"
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "sample.py").write_text('_("hello")\n', encoding="utf-8")
    # 1. pybabel path
    mock_run = MagicMock(return_value=MagicMock(returncode=0))
    monkeypatch.setattr(subprocess, "run", mock_run)
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "pybabel" else None,
    )
    assert extract_messages(source_dir=src_dir, pot_file=pot_file) == 0
    # 2. xgettext path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "xgettext" else None,
    )
    assert extract_messages(source_dir=src_dir, pot_file=pot_file) == 0
    # 3. Neither found
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    assert extract_messages(source_dir=src_dir, pot_file=pot_file) == 1


def test_tools_i18n_init_catalog(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify init_catalog with pybabel, msginit, and fallback."""
    pot_file = tmp_path / "findfmt.pot"
    locale_dir = tmp_path / "locale"
    # Missing POT file error
    assert init_catalog("fr", pot_file=pot_file, locale_dir=locale_dir) == 1
    pot_file.write_text('msgid ""\nmsgstr ""\n"Language: \\n"\n', encoding="utf-8")
    mock_run = MagicMock(return_value=MagicMock(returncode=0))
    monkeypatch.setattr(subprocess, "run", mock_run)
    # 1. pybabel path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "pybabel" else None,
    )
    assert init_catalog("fr", pot_file=pot_file, locale_dir=locale_dir) == 0
    # 2. msginit path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "msginit" else None,
    )
    assert init_catalog("fr", pot_file=pot_file, locale_dir=locale_dir) == 0
    # 3. Pure Python fallback
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    assert init_catalog("de", pot_file=pot_file, locale_dir=locale_dir) == 0
    de_po = locale_dir / "de" / "LC_MESSAGES" / "findfmt.po"
    assert de_po.is_file()
    assert "Language: de" in de_po.read_text(encoding="utf-8")


def test_tools_i18n_update_catalogs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify update_catalogs with pybabel, msgmerge, and fallback."""
    pot_file = tmp_path / "findfmt.pot"
    locale_dir = tmp_path / "locale"
    # Missing POT file error
    assert update_catalogs(pot_file=pot_file, locale_dir=locale_dir) == 1
    pot_file.touch()
    mock_run = MagicMock(return_value=MagicMock(returncode=0))
    monkeypatch.setattr(subprocess, "run", mock_run)
    # 1. pybabel path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "pybabel" else None,
    )
    assert update_catalogs(pot_file=pot_file, locale_dir=locale_dir) == 0
    # 2. msgmerge path
    po_file = locale_dir / "es" / "LC_MESSAGES" / "findfmt.po"
    po_file.parent.mkdir(parents=True)
    po_file.touch()
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "msgmerge" else None,
    )
    assert update_catalogs(pot_file=pot_file, locale_dir=locale_dir) == 0
    # msgmerge error propagation
    mock_err_run = MagicMock(return_value=MagicMock(returncode=2))
    monkeypatch.setattr(subprocess, "run", mock_err_run)
    assert update_catalogs(pot_file=pot_file, locale_dir=locale_dir) == 2
    # 3. Neither found
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    assert update_catalogs(pot_file=pot_file, locale_dir=locale_dir) == 0


def test_tools_i18n_compile_catalogs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify compile_catalogs with pybabel, msgfmt, and fallback."""
    locale_dir = tmp_path / "locale"
    po_file = locale_dir / "es" / "LC_MESSAGES" / "findfmt.po"
    po_file.parent.mkdir(parents=True)
    po_file.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Language: es\\n"\n'
        '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n'
        'msgid "hi"\n'
        'msgstr "hola"\n',
        encoding="utf-8",
    )
    mock_run = MagicMock(return_value=MagicMock(returncode=0))
    monkeypatch.setattr(subprocess, "run", mock_run)
    # 1. pybabel path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "pybabel" else None,
    )
    assert compile_catalogs(locale_dir=locale_dir) == 0
    # 2. msgfmt path
    monkeypatch.setattr(
        "shutil.which",
        lambda cmd: "/usr/bin/" + cmd if cmd == "msgfmt" else None,
    )
    assert compile_catalogs(locale_dir=locale_dir) == 0
    # msgfmt error propagation
    mock_err_run = MagicMock(return_value=MagicMock(returncode=3))
    monkeypatch.setattr(subprocess, "run", mock_err_run)
    assert compile_catalogs(locale_dir=locale_dir) == 3
    # 3. Pure Python fallback via hatch_build
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    assert compile_catalogs(locale_dir=locale_dir) == 0
    assert (locale_dir / "es" / "LC_MESSAGES" / "findfmt.mo").is_file()
    # 4. Error during fallback compilation
    monkeypatch.setattr(
        tools.i18n,
        "compile_po_to_mo",
        MagicMock(side_effect=RuntimeError("Fail")),
    )
    assert compile_catalogs(locale_dir=locale_dir) == 1


def test_tools_i18n_main_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify tools/i18n.py main CLI dispatcher."""
    monkeypatch.setattr(tools.i18n, "extract_messages", MagicMock(return_value=0))
    monkeypatch.setattr(tools.i18n, "init_catalog", MagicMock(return_value=0))
    monkeypatch.setattr(tools.i18n, "update_catalogs", MagicMock(return_value=0))
    monkeypatch.setattr(tools.i18n, "compile_catalogs", MagicMock(return_value=0))
    assert main(["extract"]) == 0
    assert main(["init", "es"]) == 0
    assert main(["update"]) == 0
    assert main(["compile"]) == 0
    assert main(["all"]) == 0
    # Test failure propagation in 'all'
    monkeypatch.setattr(tools.i18n, "extract_messages", MagicMock(return_value=1))
    assert main(["all"]) == 1
    monkeypatch.setattr(tools.i18n, "extract_messages", MagicMock(return_value=0))
    monkeypatch.setattr(tools.i18n, "update_catalogs", MagicMock(return_value=2))
    assert main(["all"]) == 2


def test_starter_locale_catalogs_exist_and_translate(tmp_path: Path) -> None:
    """Verify all shipped catalogs (en..pl, 24 locales) exist and translate cleanly."""
    src_locale_dir = PROJECT_ROOT / "src" / "findfmt" / "locale"
    assert (src_locale_dir / "findfmt.pot").is_file()
    locale_dir = tmp_path / "locale"
    shutil.copytree(src_locale_dir, locale_dir)
    # Compile catalogs into temporary directory to test runtime loading
    compile_catalogs(locale_dir=locale_dir)
    expected_translations = {
        "en": ("not installed", "not installed"),
        "en_GB": ("1. Output Serialization & Styling", "1. Output Serialisation & Styling"),
        "es": ("not installed", "no instalado"),
        "fr": ("not installed", "non installé"),
        "de": ("not installed", "nicht installiert"),
        "ja": ("not installed", "未インストール"),
        "zh_CN": ("not installed", "未安装"),
        "zh_TW": ("not installed", "未安裝"),
        "hi": ("not installed", "इंस्टॉल नहीं है"),
        "bn": ("not installed", "ইনস্টল করা নেই"),
        "ur": ("not installed", "انسٹال نہیں ہے"),
        "pt": ("not installed", "não instalado"),
        "pt_BR": ("findfmt Files", "Arquivos findfmt"),
        "ar": ("not installed", "غير مثبت"),
        "ru": ("not installed", "не установлен"),
        "id": ("not installed", "tidak terpasang"),
        "pa": ("not installed", "ਇੰਸਟਾਲ ਨਹੀਂ ਹੈ"),
        "it": ("not installed", "non installato"),
        "ko": ("not installed", "설치되지 않음"),
        "tr": ("not installed", "kurulu değil"),
        "vi": ("not installed", "chưa cài đặt"),
        "nl": ("not installed", "niet geïnstalleerd"),
        "sv": ("not installed", "inte installerad"),
        "pl": ("not installed", "niezainstalowany"),
    }
    for lang, (msgid, expected_msgstr) in expected_translations.items():
        po_path = locale_dir / lang / "LC_MESSAGES" / "findfmt.po"
        mo_path = locale_dir / lang / "LC_MESSAGES" / "findfmt.mo"
        assert po_path.is_file(), f"Missing PO file for {lang}"
        assert mo_path.is_file(), f"Missing MO file for {lang}"
        with override_locale(lang, localedir=locale_dir):
            assert _(msgid) == expected_msgstr


def test_sphinx_intl_configuration() -> None:
    """Verify sphinx-intl configuration in docs/source/locale."""
    docs_locale = PROJECT_ROOT / "docs" / "source" / "locale"
    assert docs_locale.is_dir()
    for lang in (
        "en",
        "en_GB",
        "es",
        "fr",
        "de",
        "ja",
        "zh_CN",
        "zh_TW",
        "hi",
        "bn",
        "ur",
        "pt",
        "ar",
        "ru",
        "id",
        "pa",
        "pt_BR",
        "it",
        "ko",
        "tr",
        "vi",
        "nl",
        "sv",
        "pl",
    ):
        lang_dir = docs_locale / lang / "LC_MESSAGES"
        assert lang_dir.is_dir(), f"Missing Sphinx docs locale for {lang}"
        po_files = list(lang_dir.glob("*.po"))
        assert len(po_files) > 0, f"No Sphinx PO files found for {lang}"


def test_sanitize_po_locations(tmp_path: Path) -> None:
    """Verify _sanitize_po_locations strips absolute prefixes and normalizes locations."""
    # 1. Non-existent file handled without error
    _sanitize_po_locations(tmp_path / "nonexistent.po")
    # 2. File with various location formats and non-location lines
    sample_po = tmp_path / "sample.po"
    content = (
        '# Header comment with /home/user/path\nmsgid "/not/a/location/file.py"\n'
        'msgstr "/also/not/a/location"\n#: /home/user/git/findfmt/src/findfmt/diagnostics.py:78\n'
        'msgid "test1"\nmsgstr "test1"\n'
        "#: /home/user/git/findfmt/src/findfmt/a.py:10 /home/user/git/findfmt/src/findfmt/b.py:20\n"
        'msgid "test2"\nmsgstr "test2"\n#: C:\\Users\\user\\findfmt\\src\\findfmt\\c.py:30\n'
        'msgid "test3"\nmsgstr "test3"\n#: src/findfmt/already_clean.py:40\n'
        'msgid "test4"\nmsgstr "test4"\n'
    )
    sample_po.write_text(content, encoding="utf-8")
    _sanitize_po_locations(sample_po, root=Path("/home/user/git/findfmt"))
    cleaned = sample_po.read_text(encoding="utf-8")
    assert "#: src/findfmt/diagnostics.py:78" in cleaned
    assert "#: src/findfmt/a.py:10 src/findfmt/b.py:20" in cleaned
    assert "#: src/findfmt/c.py:30" in cleaned
    assert "#: src/findfmt/already_clean.py:40" in cleaned
    assert "# Header comment with /home/user/path" in cleaned
    assert 'msgid "/not/a/location/file.py"' in cleaned
    assert "/home/user/git/findfmt" not in cleaned


def test_i18n_path_helpers(tmp_path: Path) -> None:
    """Verify _to_rel_path_str and _get_working_dir behaviors."""
    assert _to_rel_path_str(PROJECT_ROOT / "src" / "findfmt") == "src/findfmt"
    assert _to_rel_path_str(tmp_path) == str(tmp_path)
    assert _get_working_dir(PROJECT_ROOT / "src", PROJECT_ROOT / "tests") == PROJECT_ROOT
    assert _get_working_dir(PROJECT_ROOT / "src", tmp_path) is None


def _is_windows_drive_location(token: str) -> bool:
    """Return whether a gettext location token begins with a Windows drive path."""
    path_part = token.rsplit(":", 1)[0]
    return len(path_part) > 2 and path_part[1] == ":" and path_part[2] in "/\\"


def test_no_absolute_paths_in_tracked_locale_catalogs() -> None:
    """Verify no tracked PO/POT catalogs contain absolute path comments."""
    assert _is_windows_drive_location("C:\\Users\\user\\findfmt\\src\\findfmt\\c.py:30")
    assert not _is_windows_drive_location("src/findfmt/c.py:30")
    locale_dir = PROJECT_ROOT / "src" / "findfmt" / "locale"
    pot_file = locale_dir / "findfmt.pot"
    assert pot_file.is_file()
    catalogs = [pot_file, *list(locale_dir.glob("*/LC_MESSAGES/*.po"))]
    assert len(catalogs) >= 25  # pot + 24 shipped languages
    for catalog in catalogs:
        lines = catalog.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, start=1):
            if line.startswith("#: "):
                assert not line.startswith(
                    "#: /",
                ), f"Absolute path location comment found in {catalog.name}:{idx}: {line}"
                tokens = line[3:].split()
                for token in tokens:
                    path_part = token.rsplit(":", 1)[0]
                    assert not path_part.startswith(
                        "/",
                    ), f"Absolute path token found in {catalog.name}:{idx}: {token}"
                    assert not _is_windows_drive_location(
                        token,
                    ), f"Windows absolute path found in {catalog.name}:{idx}: {token}"
