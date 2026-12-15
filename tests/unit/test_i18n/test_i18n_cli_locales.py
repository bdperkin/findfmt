"""Unit tests for end-to-end CLI localization across en, es, de, fr, and ja catalogs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.i18n import get_current_locale, override_locale

if TYPE_CHECKING:
    from pathlib import Path


def test_cli_flags_locale_english(tmp_path: Path) -> None:
    """Verify CLI execution with --locale en and --lang en_US applies English catalog."""
    test_file = tmp_path / "sample.txt"
    test_file.write_text("hello\n", encoding="utf-8")
    runner = CliRunner()
    with override_locale("C"):
        res = runner.invoke(app, ["--locale", "en", "--summary", str(tmp_path)])
        assert res.exit_code == 0
        assert "Matched file: 1" in res.output
        assert "Total size:" in res.output
        assert get_current_locale() == "en"
        res_us = runner.invoke(app, ["--lang", "en_US", "--summary", str(tmp_path)])
        assert res_us.exit_code == 0
        assert "Matched file: 1" in res_us.output
        assert get_current_locale() == "en_US"


def test_cli_flags_locale_spanish(tmp_path: Path) -> None:
    """Verify CLI execution with --locale es and LANG=es applies full Spanish catalog."""
    file1 = tmp_path / "uno.py"
    file1.write_text("print(1)\n", encoding="utf-8")
    runner = CliRunner()
    with override_locale("C"):
        # Singular summary (1 file)
        res_single = runner.invoke(app, ["--locale", "es", "--summary", str(tmp_path)])
        assert res_single.exit_code == 0
        assert "Archivo coincidente: 1" in res_single.output
        assert "Tamaño total:" in res_single.output
        assert "resumen findfmt" in res_single.output
        assert get_current_locale() == "es"
        # Plural summary (2 files) and LANG=es environment variable
        file2 = tmp_path / "dos.py"
        file2.write_text("print(2)\n", encoding="utf-8")
        res_plural = runner.invoke(
            app,
            ["--summary", "--format", "table", "--size", str(tmp_path)],
            env={"LANG": "es", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_plural.exit_code == 0
        assert "Archivos coincidentes: 2" in res_plural.output
        assert "Ruta" in res_plural.output
        assert "Tamaño" in res_plural.output
        # Diagnostics and error message localization
        res_diag = runner.invoke(
            app,
            ["--locale", "es", "--diagnostics", "--no-config"],
        )
        assert res_diag.exit_code == 0
        assert "Configuration: ninguna" in res_diag.output
        res_err = runner.invoke(
            app,
            ["--locale", "es", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "¡Error:" in res_err.output


def test_cli_flags_locale_german(tmp_path: Path) -> None:
    """Verify CLI execution with --locale de and LANG=de applies full German catalog (#215)."""
    file1 = tmp_path / "eins.py"
    file1.write_text("print(1)\n", encoding="utf-8")
    runner = CliRunner()
    with override_locale("C"):
        # Singular summary (1 file)
        res_single = runner.invoke(app, ["--locale", "de", "--summary", str(tmp_path)])
        assert res_single.exit_code == 0
        assert "Passende Datei: 1" in res_single.output
        assert "Gesamtgröße:" in res_single.output
        assert "findfmt Zusammenfassung" in res_single.output
        assert get_current_locale() == "de"
        # Plural summary (2 files) and LANG=de environment variable
        file2 = tmp_path / "zwei.py"
        file2.write_text("print(2)\n", encoding="utf-8")
        res_plural = runner.invoke(
            app,
            ["--summary", "--format", "table", "--size", str(tmp_path)],
            env={"LANG": "de", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_plural.exit_code == 0
        assert "Passende Dateien: 2" in res_plural.output
        assert "Pfad" in res_plural.output
        assert "Größe" in res_plural.output
        # Diagnostics and error message localization
        res_diag = runner.invoke(
            app,
            ["--locale", "de", "--diagnostics", "--no-config"],
        )
        assert res_diag.exit_code == 0
        assert "Configuration: keine" in res_diag.output
        res_err = runner.invoke(
            app,
            ["--locale", "de", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "Fehler:" in res_err.output


def test_cli_flags_locale_french(tmp_path: Path) -> None:
    """Verify CLI execution with --locale fr and LANG=fr applies full French catalog (#222)."""
    file1 = tmp_path / "un.py"
    file1.write_text("print(1)\n", encoding="utf-8")
    runner = CliRunner()
    with override_locale("C"):
        # Singular summary (1 file)
        res_single = runner.invoke(app, ["--locale", "fr", "--summary", str(tmp_path)])
        assert res_single.exit_code == 0
        assert "Fichier correspondant\u00a0: 1" in res_single.output
        assert "Taille totale\u00a0:" in res_single.output
        assert "résumé findfmt" in res_single.output
        assert get_current_locale() == "fr"
        # Plural summary (2 files) and LANG=fr environment variable
        file2 = tmp_path / "deux.py"
        file2.write_text("print(2)\n", encoding="utf-8")
        res_plural = runner.invoke(
            app,
            ["--summary", "--format", "table", "--size", str(tmp_path)],
            env={"LANG": "fr", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_plural.exit_code == 0
        assert "Fichiers correspondants\u00a0: 2" in res_plural.output
        assert "Chemin" in res_plural.output
        assert "Taille" in res_plural.output
        # Diagnostics and error message localization
        res_diag = runner.invoke(
            app,
            ["--locale", "fr", "--diagnostics", "--no-config"],
        )
        assert res_diag.exit_code == 0
        assert "Configuration: aucune" in res_diag.output
        res_err = runner.invoke(
            app,
            ["--locale", "fr", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "Erreur\u00a0:" in res_err.output


def test_cli_flags_locale_japanese(tmp_path: Path) -> None:
    """Verify CLI execution with --locale ja and LANG=ja applies full Japanese catalog (#228)."""
    file1 = tmp_path / "ichi.py"
    file1.write_text("print(1)\n", encoding="utf-8")
    runner = CliRunner()
    with override_locale("C"):
        # Singular summary (1 file)
        res_single = runner.invoke(app, ["--locale", "ja", "--summary", str(tmp_path)])
        assert res_single.exit_code == 0
        assert "一致したファイル: 1" in res_single.output
        assert "合計サイズ:" in res_single.output
        assert "findfmt 要約" in res_single.output
        assert get_current_locale() == "ja"
        # Plural summary (2 files) and LANG=ja environment variable
        file2 = tmp_path / "ni.py"
        file2.write_text("print(2)\n", encoding="utf-8")
        res_plural = runner.invoke(
            app,
            ["--summary", "--format", "table", "--size", str(tmp_path)],
            env={"LANG": "ja", "LC_ALL": "", "LC_MESSAGES": "", "LANGUAGE": ""},
        )
        assert res_plural.exit_code == 0
        assert "一致したファイル: 2" in res_plural.output
        assert "パス" in res_plural.output
        assert "サイズ" in res_plural.output
        # Diagnostics and error message localization
        res_diag = runner.invoke(
            app,
            ["--locale", "ja", "--diagnostics", "--no-config"],
        )
        assert res_diag.exit_code == 0
        assert "Configuration: なし" in res_diag.output
        res_err = runner.invoke(
            app,
            ["--locale", "ja", "--dirsfirst", "--filesfirst", str(tmp_path)],
        )
        assert res_err.exit_code == 2
        assert "エラー:" in res_err.output
