"""Unit tests for locale-aware timestamps, CJK formatters, plurals, and catalog parity."""

from __future__ import annotations

import datetime as dt
import locale
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from tools.i18n_validation import (
    extract_brace_placeholders,
    parse_po_catalog,
    validate_po_file,
)
from typer.testing import CliRunner

import findfmt.utils.strings
from findfmt.cli.main import app
from findfmt.formatters import RichTableFormatter, TextFormatter
from findfmt.formatters.visual import format_summary_panel
from findfmt.i18n import _, ngettext, override_locale
from findfmt.models import FileInfo
from findfmt.utils.strings import format_timestamp, resolve_time_format
from tests.unit.conftest import REPO_ROOT


def test_locale_aware_date_and_time() -> None:
    """Verify format_timestamp respects LC_TIME across supported languages."""
    # January 15, 2024 12:00:00 UTC
    fixed_ts = 1705320000.0
    # Default C / English
    with override_locale("C"):
        formatted_c = format_timestamp(fixed_ts, fmt="%b %d")
        assert "Jan" in formatted_c
    # Try Spanish if installed on host
    try:
        locale.setlocale(locale.LC_TIME, "es_ES.utf8")
        with override_locale("es"):
            formatted_es = format_timestamp(fixed_ts, fmt="%b %d")
            assert "ene" in formatted_es.lower()
    except (locale.Error, ValueError, OSError):
        pass
    finally:
        with override_locale("C"):
            pass
    # Try French if installed on host
    try:
        locale.setlocale(locale.LC_TIME, "fr_FR.utf8")
        with override_locale("fr"):
            formatted_fr = format_timestamp(fixed_ts, fmt="%b %d")
            assert ("janv" in formatted_fr.lower()) or ("jan" in formatted_fr.lower())
    except (locale.Error, ValueError, OSError):
        pass
    finally:
        with override_locale("C"):
            pass


def test_pluralization_logic() -> None:
    """Verify ngettext and format_summary_panel distinguish singular vs plural."""
    cases = [
        ("C", "Matched file:", "Matched files:"),
        ("en_GB", "Matched file:", "Matched files:"),
        ("es", "Archivo coincidente:", "Archivos coincidentes:"),
        ("fr", "Fichier correspondant\u00a0:", "Fichiers correspondants\u00a0:"),
        ("de", "Passende Datei:", "Passende Dateien:"),
        ("ja", "一致したファイル:", "一致したファイル:"),
        ("zh_CN", "匹配的文件\uff1a", "匹配的文件\uff1a"),
        ("zh_TW", "符合的檔案\uff1a", "符合的檔案\uff1a"),
        ("hi", "मिलान फ़ाइल:", "मिलान फ़ाइलें:"),
        ("bn", "মিলে যাওয়া ফাইল:", "মিলে যাওয়া ফাইলগুলো:"),
        ("ur", "مماثل فائل:", "مماثل فائلیں:"),
        ("pt", "Ficheiro correspondente:", "Ficheiros correspondentes:"),
        ("pt_BR", "Arquivo correspondente:", "Arquivos correspondentes:"),
        ("ar", "ملف مطابق:", "ملفان مطابقان:"),
        ("ru", "Совпавший файл:", "Совпавших файла:"),
        ("id", "Berkas yang cocok:", "Berkas yang cocok:"),
        ("pa", "ਮੇਲ ਖਾਂਦੀ ਫਾਈਲ:", "ਮੇਲ ਖਾਂਦੀਆਂ ਫਾਈਲਾਂ:"),
        ("it", "File corrispondente:", "File corrispondenti:"),
        ("ko", "일치한 파일:", "일치한 파일:"),
        ("tr", "Eşleşen dosya:", "Eşleşen dosyalar:"),
        ("vi", "Tệp khớp:", "Tệp khớp:"),
        ("nl", "Overeenkomend bestand:", "Overeenkomende bestanden:"),
        ("sv", "Matchande fil:", "Matchande filer:"),
        ("pl", "Dopasowany plik:", "Dopasowane pliki:"),
    ]
    for lang, singular_text, plural_text in cases:
        with override_locale(lang):
            panel_one = format_summary_panel(1, Counter({"txt": 1}))
            assert singular_text in str(panel_one.renderable)
            panel_two = format_summary_panel(2, Counter({"txt": 2}))
            assert plural_text in str(panel_two.renderable)


def test_non_ascii_cjk_output_formatters(tmp_path: Path) -> None:
    """Verify non-ASCII, accented, and CJK characters format properly in tables and text."""
    # Create files with various multilingual characters
    ja_file = tmp_path / "日本語ファイル.txt"
    es_file = tmp_path / "árbol_mañana.py"
    de_file = tmp_path / "über_größe.md"
    fr_file = tmp_path / "élève_français.json"
    for f in (ja_file, es_file, de_file, fr_file):
        f.write_text("content", encoding="utf-8")

    files = [
        FileInfo(
            path=f,
            relative_path=Path(f.name),
            tags=frozenset({tag}),
            size_bytes=7,
        )
        for f, tag in (
            (ja_file, "text"),
            (es_file, "python"),
            (de_file, "markdown"),
            (fr_file, "json"),
        )
    ]
    # Test TextFormatter handles CJK and non-ASCII names
    text_formatter = TextFormatter()
    output_text = text_formatter.format(files)
    assert "日本語ファイル.txt" in output_text
    assert "árbol_mañana.py" in output_text
    assert "über_größe.md" in output_text
    assert "élève_français.json" in output_text
    # Test RichTableFormatter renders and aligns without crash
    table_formatter = RichTableFormatter(
        show_size=True,
        show_mtime=True,
        human_readable=True,
    )
    table_output = table_formatter.format(files)
    assert "日本語ファイル.txt" in table_output
    assert "árbol_mañana.py" in table_output
    assert "über_größe.md" in table_output
    assert "élève_français.json" in table_output


@pytest.mark.parametrize(
    ("locale_code", "expected_summary_title"),
    [
        ("es", "resumen findfmt"),
        ("fr", "résumé findfmt"),
        ("de", "Zusammenfassung"),
        ("ja", "findfmt 要約"),
        ("zh_CN", "findfmt 摘要"),
        ("zh_TW", "findfmt 摘要"),
        ("hi", "findfmt सारांश"),
        ("bn", "findfmt সারাংশ"),
        ("ur", "findfmt خلاصہ"),
        ("pt", "resumo findfmt"),
        ("pt_BR", "resumo do findfmt"),
        ("ar", "ملخص findfmt"),
        ("ru", "сводка findfmt"),
        ("id", "ringkasan findfmt"),
        ("pa", "findfmt ਸੰਖੇਪ"),
        ("it", "riepilogo findfmt"),
        ("ko", "findfmt 요약"),
        ("tr", "findfmt özeti"),
        ("vi", "tóm tắt findfmt"),
        ("nl", "findfmt-samenvatting"),
        ("sv", "findfmt-sammanfattning"),
        ("pl", "podsumowanie findfmt"),
        ("en_GB", "findfmt summary"),
        ("C", "findfmt summary"),
    ],
)
def test_parameterized_cli_locales(
    tmp_path: Path,
    locale_code: str,
    expected_summary_title: str,
) -> None:
    """Verify CLI --summary and --locale flags across multiple supported locales."""
    sample_file = tmp_path / "test.py"
    sample_file.write_text("print('hello')", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [str(sample_file), "--summary", "--locale", locale_code],
    )
    assert result.exit_code == 0
    # Summary title is translated in stderr
    assert expected_summary_title in result.stderr


def test_timestamp_localization_and_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify timestamp formatting respects nl_langinfo and falls back across platforms."""
    ts = dt.datetime(2026, 10, 20, 14, 30, 0, tzinfo=dt.UTC).timestamp()
    # C / POSIX default
    with override_locale("C"):
        assert format_timestamp(ts) != "-"
        assert resolve_time_format() == "%b %d %H:%M"
    # POSIX nl_langinfo custom format (using raising=False for Windows compatibility)
    monkeypatch.setattr("findfmt.utils._time_format.is_system_locale_synced", lambda: True)
    monkeypatch.setattr(
        locale,
        "D_T_FMT",
        getattr(locale, "D_T_FMT", 131155),
        raising=False,
    )
    monkeypatch.setattr(
        locale,
        "nl_langinfo",
        lambda _code: "%Y-%m-%d %H:%M:%S",
        raising=False,
    )
    with override_locale("fr"):
        res = format_timestamp(ts)
        assert res.startswith("2026-10-20")
    # Empty lang_fmt falls through to regional fallback
    monkeypatch.setattr(locale, "nl_langinfo", lambda _code: "", raising=False)
    with override_locale("es"):
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
    # POSIX C default format falls back to DEFAULT_TIME_FORMAT
    monkeypatch.setattr(
        locale,
        "nl_langinfo",
        lambda _code: "%a %b %e %H:%M:%S %Y",
        raising=False,
    )
    with override_locale("C"):
        assert resolve_time_format() == "%b %d %H:%M"
    # Simulate platform without nl_langinfo (like Windows)
    monkeypatch.delattr(locale, "nl_langinfo", raising=False)
    with override_locale("ja"):
        fmt_ja = resolve_time_format()
        assert "年" in fmt_ja
        res_ja = format_timestamp(ts)
        assert "年" in res_ja

    with override_locale("de"):
        assert resolve_time_format() == "%d.%m.%Y %H:%M:%S"

    with override_locale("fr"):
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"

    with override_locale("es"):
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"

    with override_locale("unknown"):
        assert resolve_time_format() == "%b %d %H:%M"
    # Test ValueError in strftime falls back to DEFAULT_TIME_FORMAT
    bad_fmt_result = format_timestamp(ts, fmt="%Q %invalid")
    assert bad_fmt_result != "-"


def test_resolve_time_format_exceptions_and_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify resolve_time_format and format_timestamp handle errors gracefully."""
    ts = 1700000000.0
    monkeypatch.setattr("findfmt.utils._time_format.is_system_locale_synced", lambda: True)
    monkeypatch.setattr(
        locale,
        "D_T_FMT",
        getattr(locale, "D_T_FMT", 131155),
        raising=False,
    )
    monkeypatch.setattr(
        locale,
        "nl_langinfo",
        MagicMock(side_effect=locale.Error("nl_langinfo failed")),
        raising=False,
    )
    with override_locale("fr"):
        assert resolve_time_format() == "%d/%m/%Y %H:%M:%S"
    # Mock date_obj.strftime raising ValueError on first call then succeeding on fallback
    mock_date = MagicMock()
    mock_date.strftime.side_effect = [ValueError("Invalid format"), "fallback_time"]
    mock_dt = MagicMock()
    mock_dt.timezone.utc = dt.UTC
    mock_dt.fromtimestamp.return_value.astimezone.return_value = mock_date
    monkeypatch.setattr(findfmt.utils.strings.dt, "datetime", mock_dt)
    res = format_timestamp(ts, fmt="%unknown")
    assert res == "fallback_time"


@pytest.mark.parametrize(
    "lang",
    [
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
        "pt_BR",
        "ar",
        "ru",
        "id",
        "pa",
        "it",
        "ko",
        "tr",
        "vi",
        "nl",
        "sv",
        "pl",
    ],
)
def test_catalog_entries_placeholder_parity_and_runtime_formatting(lang: str) -> None:
    """Verify every catalog entry in every locale preserves placeholders and formats cleanly."""
    locale_root = REPO_ROOT / "src" / "findfmt" / "locale"
    po_path = locale_root / lang / "LC_MESSAGES" / "findfmt.po"
    assert validate_po_file(po_path) == []
    entries = parse_po_catalog(po_path.read_text(encoding="utf-8"))
    with override_locale(lang):
        for entry in entries:
            placeholders = extract_brace_placeholders(entry.msgid)
            if entry.msgid_plural is not None:
                placeholders |= extract_brace_placeholders(entry.msgid_plural)

            kwargs = dict.fromkeys(placeholders, "sample")
            if entry.msgid_plural is not None:
                for count in (1, 2):
                    translated = ngettext(entry.msgid, entry.msgid_plural, count)
                    assert translated.format(**kwargs)
            else:
                translated = _(entry.msgid)
                if kwargs:
                    assert translated.format(**kwargs)
