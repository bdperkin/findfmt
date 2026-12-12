"""Internationalization (i18n) and localization (l10n) runtime engine for findfmt."""

from __future__ import annotations

import contextlib
import gettext
import locale
import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from findfmt._i18n_numbers import (
    format_grouped_digits as _format_grouped_digits,
)
from findfmt._i18n_numbers import (
    format_integer_for_locale,
    format_number_for_locale,
    get_numeric_conventions,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

DEFAULT_DOMAIN: str = "findfmt"
DEFAULT_LOCALE_DIR: Path = Path(__file__).resolve().parent / "locale"

__all__ = [
    "DEFAULT_DOMAIN",
    "DEFAULT_LOCALE_DIR",
    "_",
    "detect_locale",
    "detect_locales",
    "format_integer",
    "format_number",
    "get_current_locale",
    "get_current_translation",
    "locale_callback",
    "ngettext",
    "override_locale",
    "reset_locale",
    "set_locale",
]


@dataclass
class _LocaleState:
    """Mutable runtime locale and active gettext catalog state."""

    locale: str = "C"
    translation: gettext.NullTranslations = field(default_factory=gettext.NullTranslations)
    generation: int = 0


_STATE = _LocaleState()
_ISO_639_1_CODE_LEN: int = 2
_LANG_TO_TERRITORY: dict[str, str] = {
    "bn": "BD",
    "cs": "CZ",
    "da": "DK",
    "el": "GR",
    "en": "US",
    "hi": "IN",
    "ja": "JP",
    "ko": "KR",
    "sv": "SE",
    "zh": "CN",
}
_INTERNAL_REEXPORTS = (_format_grouped_digits,)


def detect_locale(env: Mapping[str, str] | None = None) -> str:
    """Detect the active locale following POSIX precedence order.

    Order: LANGUAGE -> LC_ALL -> LC_MESSAGES -> LANG -> fallback 'C'.

    Args:
        env: Optional mapping of environment variables (defaults to os.environ).

    Returns:
        The highest-precedence detected locale code string, or 'C'.
    """
    mapping = os.environ if env is None else env
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = mapping.get(var, "")
        if val:
            for part in val.split(":"):
                cleaned = part.strip()
                if cleaned:
                    return cleaned

    return "C"


def detect_locales(env: Mapping[str, str] | None = None) -> list[str]:
    """Return a deduplicated list of preferred locale codes in order of precedence.

    Order: LANGUAGE (split by ':') -> LC_ALL -> LC_MESSAGES -> LANG -> fallback ['C'].

    Args:
        env: Optional mapping of environment variables (defaults to os.environ).

    Returns:
        List of preferred locale code strings.
    """
    mapping = os.environ if env is None else env
    locales: list[str] = []
    seen: set[str] = set()

    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = mapping.get(var, "")
        if val:
            for part in val.split(":"):
                cleaned = part.strip()
                if cleaned and cleaned not in seen:
                    locales.append(cleaned)
                    seen.add(cleaned)

    if not locales:
        locales.append("C")

    return locales


def get_current_locale() -> str:
    """Return the currently active locale identifier.

    Returns:
        Active locale string (e.g. 'en_US', 'es', 'C').
    """
    return _STATE.locale


def get_locale_generation() -> int:
    """Return monotonic counter incremented whenever active locale state changes."""
    return _STATE.generation


def get_current_translation() -> gettext.NullTranslations:
    """Return the active gettext translation catalog object.

    Returns:
        Active gettext.NullTranslations or GNUTranslations instance.
    """
    return _STATE.translation


def _try_apply_locale_candidate(cand: str) -> bool:
    """Attempt to apply a locale candidate string to the system locale."""
    try:
        locale.setlocale(locale.LC_ALL, cand)
    except (locale.Error, ValueError, OSError):
        return False
    else:
        return True


def _sync_system_locale(locale_name: str | None) -> None:
    """Synchronize Python's standard locale with the target or environment settings."""
    if locale_name is None:
        with contextlib.suppress(locale.Error, ValueError, OSError):
            locale.setlocale(locale.LC_ALL, "")

        return

    if locale_name in ("C", "POSIX"):
        with contextlib.suppress(locale.Error, ValueError, OSError):
            locale.setlocale(locale.LC_ALL, "C")

        return

    candidates = [locale_name, f"{locale_name}.UTF-8", f"{locale_name}.utf8"]
    if len(locale_name) == _ISO_639_1_CODE_LEN:
        low = locale_name.lower()
        territory = _LANG_TO_TERRITORY.get(low, locale_name.upper())
        candidates.extend(
            [
                f"{locale_name}_{territory}.UTF-8",
                f"{locale_name}_{territory}.utf8",
                f"{locale_name}_{territory}",
            ],
        )

    for cand in candidates:
        if _try_apply_locale_candidate(cand):
            return


def set_locale(
    locale_name: str | None = None,
    localedir: Path | str | None = None,
    domain: str = DEFAULT_DOMAIN,
) -> str:
    """Set the active translation locale and initialize the gettext catalog.

    If locale_name is None, detect_locales() will be called to resolve candidate
    languages from environment variables. If locale_name is 'C' or 'POSIX',
    NullTranslations is used. Otherwise, gettext.translation() attempts to load
    a catalog from localedir, falling back to NullTranslations if not found.

    Args:
        locale_name: Explicit locale identifier (e.g. 'es_ES', 'fr'), or None.
        localedir: Directory containing locale message catalogs.
        domain: Translation domain name (default: 'findfmt').

    Returns:
        The resolved active locale code.
    """
    _sync_system_locale(locale_name)

    if locale_name is None:
        locales = detect_locales()
        locale_name = locales[0]
    else:
        locales = [locale_name]

    _STATE.locale = locale_name
    _STATE.generation += 1

    if locale_name in ("C", "POSIX"):
        _STATE.translation = gettext.NullTranslations()
        return _STATE.locale

    target_dir = Path(localedir) if localedir is not None else DEFAULT_LOCALE_DIR
    try:
        _STATE.translation = gettext.translation(
            domain=domain,
            localedir=str(target_dir),
            languages=locales,
            fallback=True,
        )
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        warnings.warn(
            f"Failed to load translation catalog for locale '{locale_name}': {exc}",
            UserWarning,
            stacklevel=2,
        )
        _STATE.translation = gettext.NullTranslations()

    return _STATE.locale


def reset_locale() -> str:
    """Reset locale and translation catalog based on current environment variables."""
    return set_locale(None)


@contextlib.contextmanager
def override_locale(
    locale_name: str | None,
    localedir: Path | str | None = None,
    domain: str = DEFAULT_DOMAIN,
) -> Generator[str, None, None]:
    """Context manager to temporarily override active locale and restore on exit."""
    saved_locale = _STATE.locale
    saved_translation = _STATE.translation
    saved_system_locale: str | None = None
    with contextlib.suppress(locale.Error, ValueError, OSError):
        saved_system_locale = locale.setlocale(locale.LC_ALL)

    try:
        active = set_locale(locale_name=locale_name, localedir=localedir, domain=domain)
        yield active
    finally:
        _STATE.locale = saved_locale
        _STATE.translation = saved_translation
        if saved_system_locale is not None:
            with contextlib.suppress(locale.Error, ValueError, OSError):
                locale.setlocale(locale.LC_ALL, saved_system_locale)

        _STATE.generation += 1


def locale_callback(value: str | None) -> str | None:
    """Typer/Click callback for --locale / --lang option."""
    if value is not None:
        set_locale(value)

    return value


def _(message: str) -> str:
    """Translate message string using the active gettext translation catalog."""
    return _STATE.translation.gettext(message)


def ngettext(singular: str, plural: str, n: int) -> str:
    """Translate singular or plural message string according to count n."""
    return _STATE.translation.ngettext(singular, plural, n)


def _get_numeric_conventions() -> tuple[str, str, list[int]]:
    """Resolve (decimal_point, thousands_sep, grouping) for current locale."""
    return get_numeric_conventions(_STATE.locale, generation=_STATE.generation)


def format_number(value: float, decimals: int = 1, *, grouping: bool = False) -> str:
    """Format a floating point number respecting LC_NUMERIC decimal separator."""
    return format_number_for_locale(
        value,
        _STATE.locale,
        decimals,
        grouping=grouping,
        generation=_STATE.generation,
    )


def format_integer(value: int, *, grouping: bool = False) -> str:
    """Format an integer respecting LC_NUMERIC thousands separator if requested."""
    return format_integer_for_locale(
        value,
        _STATE.locale,
        grouping=grouping,
        generation=_STATE.generation,
    )
