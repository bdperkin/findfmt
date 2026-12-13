"""Unit tests for shipped canonical (en, de, es, fr, ja) gettext catalogs at runtime."""

from __future__ import annotations

import gettext
from typing import TYPE_CHECKING

from tools.i18n_validation import parse_po_catalog

from findfmt.i18n import (
    _,
    get_current_locale,
    get_current_translation,
    ngettext,
    override_locale,
)
from tests.unit.conftest import REPO_ROOT
from tests.unit.test_i18n.test_i18n_runtime import _generate_mo_bytes

if TYPE_CHECKING:
    from pathlib import Path


def test_english_canonical_catalog_runtime() -> None:
    """Verify English (en) catalog loads GNUTranslations and handles overrides."""
    with override_locale("en") as loc:
        assert loc == "en"
        assert get_current_locale() == "en"
        trans = get_current_translation()
        assert isinstance(trans, gettext.GNUTranslations)
        assert _("not installed") == "not installed"
        assert _("not found") == "not found"
        assert _("Total size:") == "Total size:"
        for n in (0, 2, 5, 100):
            assert ngettext("file", "files", n) == "files"

        assert ngettext("file", "files", 1) == "file"


def test_german_canonical_catalog_runtime(tmp_path: Path) -> None:
    """Verify German (de) catalog coverage, compound nouns, umlauts/eszett, and plurals (#215)."""
    de_po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "de" / "LC_MESSAGES" / "findfmt.po"
    entries = parse_po_catalog(de_po_path.read_text(encoding="utf-8"))
    assert len(entries) >= 145
    assert all(e.msgstrs and all(bool(s) for s in e.msgstrs) for e in entries)

    with override_locale("de") as loc:
        assert loc == "de"
        assert get_current_locale() == "de"
        trans = get_current_translation()
        assert isinstance(trans, gettext.GNUTranslations)

        # Diagnostics and German compound nouns / umlauts / eszett
        assert _("not installed") == "nicht installiert"
        assert _("not found") == "nicht gefunden"
        assert _("none") == "keine"
        assert _("Total size:") == "Gesamtgröße:"
        assert _("Traversal Controls") == "Verzeichnisdurchlauf"
        assert _("Output Formatting") == "Ausgabeformatierung"

        err_msg = _("Error: Cannot specify both --dirsfirst and --filesfirst.")
        assert err_msg.startswith("Fehler:")
        assert "--dirsfirst" in err_msg

        # Pluralization rules: nplurals=2; plural=(n != 1);
        sg = "[bold]Matched file:[/] [cyan]{count}[/]"
        pl = "[bold]Matched files:[/] [cyan]{count}[/]"
        assert ngettext(sg, pl, 1) == "[bold]Passende Datei:[/] [cyan]{count}[/]"
        for n in (0, 2, 5, 100):
            assert ngettext(sg, pl, n) == "[bold]Passende Dateien:[/] [cyan]{count}[/]"

    mo_dir = tmp_path / "de" / "LC_MESSAGES"
    mo_dir.mkdir(parents=True, exist_ok=True)
    (mo_dir / "findfmt.mo").write_bytes(
        _generate_mo_bytes(
            {
                "": "Content-Type: text/plain; charset=UTF-8\n",
                "File size check": "Dateigrößenprüfung",
            },
        ),
    )
    with override_locale("de_DE.UTF-8", localedir=tmp_path):
        assert _("File size check") == "Dateigrößenprüfung"


def test_spanish_canonical_catalog_runtime(tmp_path: Path) -> None:
    """Verify Spanish (es) catalog coverage, gender agreement, inverted punctuation, and plurals."""
    es_po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "es" / "LC_MESSAGES" / "findfmt.po"
    entries = parse_po_catalog(es_po_path.read_text(encoding="utf-8"))
    assert len(entries) >= 145
    assert all(e.msgstrs and all(bool(s) for s in e.msgstrs) for e in entries)

    with override_locale("es") as loc:
        assert loc == "es"
        assert get_current_locale() == "es"
        trans = get_current_translation()
        assert isinstance(trans, gettext.GNUTranslations)

        # Gender agreement in diagnostics (identify -> masculino, Git -> masculino, Config -> fem.)
        assert _("not installed") == "no instalado"
        assert _("not found") == "no encontrado"
        assert _("none") == "ninguna"

        # Inverted exclamation marks in Spanish error reporting
        err_msg = _("Error: Cannot specify both --dirsfirst and --filesfirst.")
        assert err_msg.startswith("¡Error:")
        assert err_msg.endswith("!")

        # Pluralization rules: nplurals=2; plural=(n != 1);
        sg = "[bold]Matched file:[/] [cyan]{count}[/]"
        pl = "[bold]Matched files:[/] [cyan]{count}[/]"
        assert ngettext(sg, pl, 1) == "[bold]Archivo coincidente:[/] [cyan]{count}[/]"
        for n in (0, 2, 5, 100):
            assert ngettext(sg, pl, n) == "[bold]Archivos coincidentes:[/] [cyan]{count}[/]"

    # Verify inverted question and exclamation marks (¿, ¡) in custom error catalog
    mo_dir = tmp_path / "es" / "LC_MESSAGES"
    mo_dir.mkdir(parents=True, exist_ok=True)
    (mo_dir / "findfmt.mo").write_bytes(
        _generate_mo_bytes(
            {
                "": "Content-Type: text/plain; charset=UTF-8\n",
                "Retry operation?": "¿Reintentar la operación?",
                "Operation failed!": "¡Falló la operación!",
            },
        ),
    )
    with override_locale("es_ES.UTF-8", localedir=tmp_path):
        assert _("Retry operation?") == "¿Reintentar la operación?"
        assert _("Operation failed!") == "¡Falló la operación!"


def test_french_canonical_catalog_runtime(tmp_path: Path) -> None:
    """Verify French (fr) catalog coverage, non-breaking spaces, elisions, and plurals (#222)."""
    fr_po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "fr" / "LC_MESSAGES" / "findfmt.po"
    entries = parse_po_catalog(fr_po_path.read_text(encoding="utf-8"))
    assert len(entries) >= 145
    assert all(e.msgstrs and all(bool(s) for s in e.msgstrs) for e in entries)

    with override_locale("fr") as loc:
        assert loc == "fr"
        assert get_current_locale() == "fr"
        trans = get_current_translation()
        assert isinstance(trans, gettext.GNUTranslations)

        # Diagnostics, French typography (non-breaking space before ':'), and elisions
        assert _("not installed") == "non installé"
        assert _("not found") == "non trouvé"
        assert _("none") == "aucune"
        assert _("Total size:") == "Taille totale\u00a0:"
        assert _("[bold]Top tags:[/]") == "[bold]Principales balises\u00a0:[/]"
        assert _("Invert the active sort order.") == "Inverser l'ordre de tri actif."

        err_msg = _("Error: Cannot specify both --dirsfirst and --filesfirst.")
        assert err_msg.startswith("Erreur\u00a0:")
        assert "--dirsfirst" in err_msg

        # French pluralization rules: nplurals=2; plural=(n > 1); (0 and 1 are singular)
        sg = "[bold]Matched file:[/] [cyan]{count}[/]"
        pl = "[bold]Matched files:[/] [cyan]{count}[/]"
        for n in (0, 1):
            assert ngettext(sg, pl, n) == "[bold]Fichier correspondant\u00a0:[/] [cyan]{count}[/]"

        for n in (2, 5, 100):
            assert ngettext(sg, pl, n) == "[bold]Fichiers correspondants\u00a0:[/] [cyan]{count}[/]"

    mo_dir = tmp_path / "fr" / "LC_MESSAGES"
    mo_dir.mkdir(parents=True, exist_ok=True)
    (mo_dir / "findfmt.mo").write_bytes(
        _generate_mo_bytes(
            {
                "": "Content-Type: text/plain; charset=UTF-8\n",
                "Operation failed!": "Échec de l'opération\u00a0!",
            },
        ),
    )
    with override_locale("fr_FR.UTF-8", localedir=tmp_path):
        assert _("Operation failed!") == "Échec de l'opération\u00a0!"


def test_japanese_canonical_catalog_runtime(tmp_path: Path) -> None:
    """Verify Japanese (ja) catalog coverage, single-form plurals, and CJK/ASCII balance (#228)."""
    ja_po_path = REPO_ROOT / "src" / "findfmt" / "locale" / "ja" / "LC_MESSAGES" / "findfmt.po"
    entries = parse_po_catalog(ja_po_path.read_text(encoding="utf-8"))
    assert len(entries) >= 145
    assert all(e.msgstrs and all(bool(s) for s in e.msgstrs) for e in entries)

    with override_locale("ja") as loc:
        assert loc == "ja"
        assert get_current_locale() == "ja"
        trans = get_current_translation()
        assert isinstance(trans, gettext.GNUTranslations)

        # Diagnostics, half-width ASCII units, and Japanese full-width prose
        assert _("not installed") == "未インストール"
        assert _("not found") == "見つかりません"
        assert _("none") == "なし"
        assert _("Total size:") == "合計サイズ:"
        assert _("[bold]Top tags:[/]") == "[bold]上位のタグ:[/]"
        assert _("KiB") == "KiB"
        assert _("MB") == "MB"

        err_msg = _("Error: Cannot specify both --dirsfirst and --filesfirst.")
        assert err_msg.startswith("エラー:")
        assert "--dirsfirst" in err_msg

        # Japanese single-form pluralization: nplurals=1; plural=0;
        sg = "[bold]Matched file:[/] [cyan]{count}[/]"
        pl = "[bold]Matched files:[/] [cyan]{count}[/]"
        for n in (0, 1, 2, 5, 100):
            assert ngettext(sg, pl, n) == "[bold]一致したファイル:[/] [cyan]{count}[/]"

    mo_dir = tmp_path / "ja" / "LC_MESSAGES"
    mo_dir.mkdir(parents=True, exist_ok=True)
    (mo_dir / "findfmt.mo").write_bytes(
        _generate_mo_bytes(
            {
                "": "Content-Type: text/plain; charset=UTF-8\n",
                "Operation failed!": "操作に失敗しました。",
            },
        ),
    )
    with override_locale("ja_JP.UTF-8", localedir=tmp_path):
        assert _("Operation failed!") == "操作に失敗しました。"
