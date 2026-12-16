"""Internationalization (i18n) and localization (l10n) runtime engine for findfmt."""

from __future__ import annotations

import contextlib
import gettext
import locale
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from findfmt._i18n_locale import (
    _LANG_TO_TERRITORY,
    build_locale_candidates,
    detect_locales_from_env,
    is_posix_c_locale,
    normalize_locale_tag,
)
from findfmt._i18n_numbers import (
    LocaleSyncState,
    format_integer_for_locale,
    format_number_for_locale,
)
from findfmt._i18n_numbers import format_grouped_digits as _format_grouped_digits

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

DEFAULT_DOMAIN: str = "findfmt"
DEFAULT_LOCALE_DIR: Path = Path(__file__).resolve().parent / "locale"
__all__ = [
    "DEFAULT_DOMAIN",
    "DEFAULT_LOCALE_DIR",
    "N_",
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
    translation: gettext.NullTranslations = field(
        default_factory=gettext.NullTranslations,
    )
    generation: int = 0
    os_locale_synced: bool = True


_STATE = _LocaleState()
_INTERNAL_REEXPORTS = (_format_grouped_digits, _LANG_TO_TERRITORY)


def detect_locale(env: Mapping[str, str] | None = None) -> str:
    """Detect the active locale following GNU gettext / POSIX precedence order.

    Order: effective POSIX locale (LC_ALL -> LC_MESSAGES -> LANG) overrides LANGUAGE
    when explicitly set to C/POSIX; otherwise LANGUAGE -> LC_ALL -> LC_MESSAGES -> LANG -> 'C'.

    Args:
        env: Optional mapping of environment variables (defaults to os.environ).

    Returns:
        The highest-precedence detected locale code string, or 'C'.
    """
    return detect_locales_from_env(env)[0]


def detect_locales(env: Mapping[str, str] | None = None) -> list[str]:
    """Return a deduplicated list of preferred locale codes in order of precedence.

    Order: LANGUAGE (split by ':') -> LC_ALL -> LC_MESSAGES -> LANG -> fallback ['C'],
    with explicit POSIX C/POSIX (including C.UTF-8) ignoring LANGUAGE per GNU gettext.

    Args:
        env: Optional mapping of environment variables (defaults to os.environ).

    Returns:
        List of preferred locale code strings.
    """
    return detect_locales_from_env(env)


def get_current_locale() -> str:
    """Return the currently active locale identifier.

    Returns:
        Active locale string (e.g. 'en_US', 'es', 'C').
    """
    return _STATE.locale


def get_locale_generation() -> int:
    """Return monotonic counter incremented whenever active locale state changes."""
    return _STATE.generation


def is_system_locale_synced() -> bool:
    """Return True when the host C library locale matches the active runtime locale."""
    return _STATE.os_locale_synced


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


def _sync_system_locale(locale_name: str | None) -> bool:
    """Synchronize Python's standard locale with the target or environment settings."""
    if locale_name is None:
        return _try_apply_locale_candidate("")

    if is_posix_c_locale(locale_name):
        return _try_apply_locale_candidate("C")

    return any(_try_apply_locale_candidate(cand) for cand in build_locale_candidates(locale_name))


def set_locale(
    locale_name: str | None = None,
    localedir: Path | str | None = None,
    domain: str = DEFAULT_DOMAIN,
) -> str:
    """Set the active translation locale and initialize the gettext catalog.

    If locale_name is None, detect_locales() will be called to resolve candidate
    languages from environment variables. If locale_name is C/POSIX (including C.UTF-8),
    NullTranslations is used. Otherwise, gettext.translation() attempts to load
    a catalog from localedir, falling back to NullTranslations if not found.

    Args:
        locale_name: Explicit locale identifier (e.g. 'es_ES', 'pt-BR', 'fr'), or None.
        localedir: Directory containing locale message catalogs.
        domain: Translation domain name (default: 'findfmt').

    Returns:
        The resolved active locale code.
    """
    if locale_name is None:
        locales = detect_locales()
        resolved = locales[0]
    else:
        resolved = locale_name.strip() or "C"
        locales = [resolved]

    _STATE.os_locale_synced = _sync_system_locale(None if locale_name is None else resolved)
    _STATE.locale = resolved
    _STATE.generation += 1
    if is_posix_c_locale(resolved):
        _STATE.translation = gettext.NullTranslations()
        return _STATE.locale

    normalized_locales = [normalize_locale_tag(loc) for loc in locales if not is_posix_c_locale(loc)]
    target_dir = Path(localedir) if localedir is not None else DEFAULT_LOCALE_DIR
    try:
        _STATE.translation = gettext.translation(
            domain=domain,
            localedir=str(target_dir),
            languages=normalized_locales,
            fallback=True,
        )
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        warnings.warn(
            f"Failed to load translation catalog for locale '{resolved}': {exc}",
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
    saved_os_synced = _STATE.os_locale_synced
    saved_system_locale: str | None = None
    with contextlib.suppress(locale.Error, ValueError, OSError):
        saved_system_locale = locale.setlocale(locale.LC_ALL)

    try:
        active = set_locale(locale_name=locale_name, localedir=localedir, domain=domain)
        yield active
    finally:
        _STATE.locale = saved_locale
        _STATE.translation = saved_translation
        _STATE.os_locale_synced = saved_os_synced
        if saved_system_locale is not None:
            with contextlib.suppress(locale.Error, ValueError, OSError):
                locale.setlocale(locale.LC_ALL, saved_system_locale)

        _STATE.generation += 1


def locale_callback(value: str | None) -> str | None:
    """Typer/Click callback for --locale / --lang option."""
    if value is not None:
        set_locale(value)

    return value


def _noop_gettext(message: str) -> str:
    """Mark a string literal for gettext extraction without translating it immediately."""
    return message


N_ = _noop_gettext


def _(message: str) -> str:
    """Translate message string using the active gettext translation catalog."""
    if not message:
        return ""

    return _STATE.translation.gettext(message)


def ngettext(singular: str, plural: str, n: int) -> str:
    """Translate singular or plural message string according to count n."""
    return _STATE.translation.ngettext(singular, plural, n)


def format_number(value: float, decimals: int = 1, *, grouping: bool = False) -> str:
    """Format a floating point number respecting LC_NUMERIC decimal separator."""
    state = LocaleSyncState(_STATE.locale, _STATE.generation, _STATE.os_locale_synced)
    return format_number_for_locale(value, state, decimals, grouping=grouping)


def format_integer(value: int, *, grouping: bool = False) -> str:
    """Format an integer respecting LC_NUMERIC thousands separator if requested."""
    state = LocaleSyncState(_STATE.locale, _STATE.generation, _STATE.os_locale_synced)
    return format_integer_for_locale(value, state, grouping=grouping)
