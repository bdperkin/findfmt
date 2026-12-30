"""Locale-aware strftime format resolution with generation-keyed caching."""

from __future__ import annotations

import locale
import re
from typing import TYPE_CHECKING, cast

from findfmt._i18n_locale import is_posix_c_locale, locale_language_key
from findfmt.i18n import get_current_locale, get_locale_generation, is_system_locale_synced

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Callable

__all__ = [
    "DEFAULT_TIME_FORMAT",
    "resolve_time_format",
    "safe_strftime",
]
_ASCII_CHUNK_RE = re.compile(r"[\x00-\x7f]+")
DEFAULT_TIME_FORMAT = "%b %d %H:%M"
_FALLBACK_TIME_FORMATS: dict[str, str] = {
    "ar": "%d/%m/%Y %H:%M:%S",
    "bn": "%d/%m/%Y %H:%M:%S",
    "de": "%d.%m.%Y %H:%M:%S",
    "en_gb": "%d/%m/%Y %H:%M:%S",
    "es": "%d/%m/%Y %H:%M:%S",
    "fr": "%d/%m/%Y %H:%M:%S",
    "hi": "%d/%m/%Y %H:%M:%S",
    "id": "%d/%m/%Y %H:%M:%S",
    "it": "%d/%m/%Y %H:%M:%S",
    "ja": "%Y年%m月%d日 %H時%M分%S秒",
    "ko": "%Y년 %m월 %d일 %H:%M:%S",
    "nl": "%d-%m-%Y %H:%M:%S",
    "pa": "%d/%m/%Y %H:%M:%S",
    "pl": "%d.%m.%Y %H:%M:%S",
    "pt": "%d/%m/%Y %H:%M:%S",
    "ru": "%d.%m.%Y %H:%M:%S",
    "sv": "%Y-%m-%d %H:%M:%S",
    "tr": "%d.%m.%Y %H:%M:%S",
    "ur": "%d/%m/%Y %H:%M:%S",
    "vi": "%d/%m/%Y %H:%M:%S",
    "zh": "%Y年%m月%d日 %H:%M:%S",
}
_TIME_FORMAT_CACHE: list[tuple[tuple[str, int, bool, object, object], str]] = []


def _resolve_nl_langinfo_format(
    curr: str,
    nl_langinfo: object,
    d_t_fmt: object,
) -> str | None:
    """Resolve locale datetime format from POSIX ``nl_langinfo(D_T_FMT)`` when available."""
    if not callable(nl_langinfo) or d_t_fmt is None:
        return None

    langinfo_fn = cast("Callable[[int], str]", nl_langinfo)
    try:
        raw_fmt = langinfo_fn(cast("int", d_t_fmt))
    except (locale.Error, ValueError, OSError):
        return None

    if not raw_fmt:
        return None

    lang_fmt = str(raw_fmt)
    if is_posix_c_locale(curr) and lang_fmt == "%a %b %e %H:%M:%S %Y":
        return DEFAULT_TIME_FORMAT

    return lang_fmt


def resolve_time_format(fmt: str | None = None) -> str:
    """Resolve the active strftime format string respecting active locale.

    If fmt is provided, it is returned verbatim.
    Otherwise, if standard POSIX nl_langinfo(locale.D_T_FMT) is available and
    the host system locale matches the active runtime locale, the localized
    datetime format is used. If nl_langinfo is unavailable, raises an exception,
    or the requested locale is not installed on the host OS, a regional fallback
    or DEFAULT_TIME_FORMAT is used.

    Args:
        fmt: Explicit strftime format string or None.

    Returns:
        Resolved strftime format string.
    """
    if fmt is not None:
        return fmt

    curr = get_current_locale()
    synced = is_system_locale_synced()
    nl_langinfo = getattr(locale, "nl_langinfo", None)
    d_t_fmt = getattr(locale, "D_T_FMT", None)
    cache_key = (curr, get_locale_generation(), synced, nl_langinfo, d_t_fmt)
    cached = _TIME_FORMAT_CACHE[0] if _TIME_FORMAT_CACHE else None
    if cached is not None and cached[0] == cache_key:
        return cached[1]

    resolved = _resolve_nl_langinfo_format(curr, nl_langinfo, d_t_fmt) if synced else None
    if resolved is None:
        norm, prefix = locale_language_key(curr)
        resolved = _FALLBACK_TIME_FORMATS.get(
            norm,
            _FALLBACK_TIME_FORMATS.get(prefix, DEFAULT_TIME_FORMAT),
        )

    _TIME_FORMAT_CACHE[:] = [(cache_key, resolved)]
    return resolved


def safe_strftime(date_obj: dt.datetime, time_fmt: str) -> str:
    """Format ``date_obj`` with ``time_fmt`` safely across POSIX C locales and non-ASCII literals.

    On macOS under Python 3.11 with ``LC_CTYPE=C``, passing non-ASCII literal characters
    (such as CJK ``年``/``月``/``日``) directly to C ``strftime`` can return an empty string.
    Evaluating ASCII directive chunks independently preserves non-ASCII literals verbatim.
    """
    if time_fmt.isascii():
        return date_obj.strftime(time_fmt)

    return _ASCII_CHUNK_RE.sub(lambda match: date_obj.strftime(match.group(0)), time_fmt)
