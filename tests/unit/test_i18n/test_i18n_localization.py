"""Unit tests for locale-aware formatting, plurals, and multi-locale CLI behavior."""

from __future__ import annotations

import locale
from collections import Counter
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

from findfmt._i18n_numbers import get_numeric_conventions
from findfmt.formatters.visual import format_summary_panel
from findfmt.i18n import (
    _format_grouped_digits,
    _sync_system_locale,
    format_integer,
    format_number,
    get_current_locale,
    override_locale,
)
from findfmt.sizes import format_size, format_size_binary, format_size_si

if TYPE_CHECKING:
    import pytest


def test_format_integer_and_number() -> None:
    """Verify format_integer and format_number formatting and fallbacks."""
    # Grouping false
    assert format_integer(12345, grouping=False) == "12345"
    assert format_integer(0, grouping=False) == "0"
    # Grouping true under C locale
    with override_locale("C"):
        assert format_integer(12345, grouping=True) in ("12345", "12,345")
        assert format_number(12.3456, decimals=2) == "12.35"
        assert format_number(0.0, decimals=1) == "0.0"
    # Error fallbacks
    real_format_string = locale.format_string
    mock_fmt = MagicMock(side_effect=ValueError("Mock format error"))
    try:
        # type: ignore[assignment] - monkeypatch stdlib formatter
        locale.format_string = mock_fmt
        assert format_integer(999, grouping=True) == "999"
        assert format_number(1.23, decimals=1) == "1.2"
    finally:
        # type: ignore[assignment] - restore stdlib formatter
        locale.format_string = real_format_string


def test_sync_system_locale_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify _sync_system_locale handles None, C/POSIX, 2-letter codes, and fallbacks."""
    calls: list[tuple[int, str]] = []

    def mock_setlocale(category: int, loc: str | None = None) -> str:
        if loc is not None:
            calls.append((category, loc))

        return "C"

    monkeypatch.setattr(locale, "setlocale", mock_setlocale)
    _sync_system_locale(None)
    assert (locale.LC_ALL, "") in calls
    calls.clear()
    _sync_system_locale("C")
    assert (locale.LC_ALL, "C") in calls
    calls.clear()
    _sync_system_locale("POSIX")
    assert (locale.LC_ALL, "C") in calls
    calls.clear()
    _sync_system_locale("es")
    assert (locale.LC_ALL, "es") in calls
    # Test candidate iteration when first candidate fails and second succeeds
    calls.clear()

    def mock_failing_setlocale(category: int, loc: str | None = None) -> str:
        if loc is not None:
            calls.append((category, loc))

        if loc == "es":
            err_msg = "unsupported"
            raise locale.Error(err_msg)

        return "C"

    monkeypatch.setattr(locale, "setlocale", mock_failing_setlocale)
    _sync_system_locale("es")
    assert calls == [(locale.LC_ALL, "es"), (locale.LC_ALL, "es.UTF-8")]


def test_override_locale_saved_system_locale_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify override_locale when initial setlocale raises an error."""

    def mock_setlocale(_category: int, loc: str | None = None) -> str:
        if loc is None:
            err_msg = "initial failure"
            raise locale.Error(err_msg)

        return "C"

    monkeypatch.setattr(locale, "setlocale", mock_setlocale)
    with override_locale("C") as loc:
        assert loc == "C"


def test_locale_aware_numbers_and_sizes() -> None:
    """Verify format_size, format_size_binary, and format_size_si format decimal separators."""
    # Under C / POSIX, period decimal separator
    with override_locale("C"):
        assert format_size_binary(1536) == "1.5 KiB"
        assert format_size_si(1500) == "1.5 kB"
        assert format_size(1536, human_readable=True) == "1.5 KiB"
        assert format_size(1500, si=True) == "1.5 kB"
        assert format_size(1536 * 1024) == "1.5 MiB"
    # Under German locale (if installed), comma decimal separator
    try:
        locale.setlocale(locale.LC_NUMERIC, "de_DE.utf8")
        assert format_size_binary(1536) == "1,5 KiB"
        assert format_size_si(1500) == "1,5 kB"
        assert format_size(1536, human_readable=True) == "1,5 KiB"
        assert format_size(1500, si=True) == "1,5 kB"
        assert format_size(1536 * 1024) == "1,5 MiB"
    except (locale.Error, ValueError, OSError):
        pass
    finally:
        locale.setlocale(locale.LC_ALL, "C")


def test_south_asian_and_regional_groupings() -> None:
    """Verify regional numbering systems including South Asian lakh/crore and European periods."""
    # South Asian lakh/crore grouping (hi, bn)
    with override_locale("hi"):
        assert format_integer(1234567, grouping=True) == "12,34,567"
        assert format_integer(500, grouping=True) == "500"
        assert format_integer(-1234567, grouping=True) == "-12,34,567"
        assert format_number(1234567.89, decimals=2, grouping=True) == "12,34,567.89"
        assert format_number(12.4, decimals=1) == "12.4"

    with override_locale("bn"):
        assert format_integer(12345678, grouping=True) == "1,23,45,678"
    # Spanish period-separated thousands and comma decimal
    with override_locale("es"):
        assert format_integer(1234567, grouping=True) == "1.234.567"
        assert format_number(1234567.89, decimals=2, grouping=True) == "1.234.567,89"
        assert format_number(12.4, decimals=1) == "12,4"
        assert format_number(42.0, decimals=0) == "42"
    # German period-separated thousands and comma decimal
    with override_locale("de"):
        assert format_integer(1234567, grouping=True) == "1.234.567"
        assert format_number(12.4, decimals=1) == "12,4"
    # French narrow no-break space thousands and comma decimal
    with override_locale("fr"):
        assert format_integer(1234567, grouping=True) in (
            "1\u202f234\u202f567",
            "1 234 567",
        )
        assert format_number(12.4, decimals=1) == "12,4"
        assert format_number(-12.4, decimals=1) == "-12,4"
    # Grouping helpers edge cases
    assert _format_grouped_digits("123", "", []) == "123"
    assert _format_grouped_digits("12345", ",", [3, 2]) == "12,345"
    assert _format_grouped_digits("123456", ",", [2, 0]) == "12,34,56"


def test_format_number_and_integer_mock_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify mock locale fallbacks when system locale cannot be loaded or raises error."""
    # Mock localeconv returning custom conventions
    monkeypatch.setattr(
        locale,
        "localeconv",
        lambda: {"decimal_point": "#", "thousands_sep": "_", "grouping": [3, 3, 0]},
    )
    assert get_numeric_conventions(get_current_locale()) == ("#", "_", [3, 3, 0])
    # Mock format_string failure in format_integer and format_number
    monkeypatch.setattr(
        locale,
        "format_string",
        MagicMock(side_effect=locale.Error("mock err")),
    )
    assert format_integer(1234567, grouping=True) == "1_234_567"
    assert format_number(1234.5, decimals=1, grouping=True) == "1_234#5"
    assert format_number(42.0, decimals=0) == "42"
    assert format_number(-42.5, decimals=1) == "-42#5"


def test_sync_system_locale_all_candidates_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify _sync_system_locale handles the case where all candidate locales fail."""
    monkeypatch.setattr(
        locale,
        "setlocale",
        MagicMock(side_effect=locale.Error("fail")),
    )
    _sync_system_locale("xx_YY")


def test_summary_panel_total_bytes_localized() -> None:
    """Verify format_summary_panel includes localized total size when total_bytes provided."""
    bytes_12_4_mb = int(12.4 * 1024 * 1024)
    # In French
    with override_locale("fr"):
        panel = format_summary_panel(
            15,
            Counter({"python": 10}),
            total_bytes=bytes_12_4_mb,
        )
        render_text = str(panel.renderable)
        assert "12,4 Mio" in render_text
        assert "Taille totale\u00a0:" in render_text
    # In German
    with override_locale("de"):
        panel_de = format_summary_panel(
            15,
            Counter({"python": 10}),
            total_bytes=bytes_12_4_mb,
        )
        render_text_de = str(panel_de.renderable)
        assert "12,4 MiB" in render_text_de
        assert "Gesamtgröße:" in render_text_de
    # In Spanish
    with override_locale("es"):
        panel_es = format_summary_panel(
            1000,
            Counter({"python": 1000}),
            total_bytes=1048576,
        )
        render_text_es = str(panel_es.renderable)
        assert "Tamaño total:" in render_text_es
        assert "1.000" in render_text_es


def test_get_numeric_conventions_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify numeric convention fallbacks for languages without host system locales."""
    monkeypatch.setattr(locale, "localeconv", dict)
    with override_locale("it"):
        assert get_numeric_conventions("it") == (",", ".", [3, 3, 0])

    with override_locale("fr"):
        assert get_numeric_conventions("fr") == (",", "\u202f", [3, 3, 0])

    with override_locale("zh"):
        assert get_numeric_conventions("zh") == (".", ",", [3, 3, 0])

    with override_locale("unknown"):
        assert get_numeric_conventions("unknown") == (".", "", [])
    # Tail remaining in _format_grouped_digits via CHAR_MAX
    char_max = getattr(locale, "CHAR_MAX", 127)
    assert _format_grouped_digits("1234567", ",", [3, char_max]) == "1234,567"
    # Negative integer fallback without system locale
    monkeypatch.setattr(locale, "format_string", MagicMock(return_value="-1234567"))
    with override_locale("es"):
        assert format_integer(-1234567, grouping=True) == "-1.234.567"
