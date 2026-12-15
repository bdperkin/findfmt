"""Locale-aware strftime format resolution with generation-keyed caching."""

from __future__ import annotations

import locale
from typing import TYPE_CHECKING, cast

from findfmt.i18n import get_current_locale, get_locale_generation

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "DEFAULT_TIME_FORMAT",
    "resolve_time_format",
]
DEFAULT_TIME_FORMAT = "%b %d %H:%M"
_FALLBACK_TIME_FORMATS: dict[str, str] = {
    "ja": "%Y年%m月%d日 %H時%M分%S秒",
    "de": "%d.%m.%Y %H:%M:%S",
    "fr": "%d/%m/%Y %H:%M:%S",
    "es": "%d/%m/%Y %H:%M:%S",
}
_TIME_FORMAT_CACHE: list[tuple[tuple[str, int, object, object], str]] = []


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
    if curr in ("C", "POSIX") and lang_fmt == "%a %b %e %H:%M:%S %Y":
        return DEFAULT_TIME_FORMAT

    return lang_fmt


def resolve_time_format(fmt: str | None = None) -> str:
    """Resolve the active strftime format string respecting active locale.

    If fmt is provided, it is returned verbatim.
    Otherwise, if standard POSIX nl_langinfo(locale.D_T_FMT) is available and
    the current locale is not C/POSIX, the localized datetime format is used.
    If nl_langinfo is unavailable or raises an exception, a regional fallback or
    DEFAULT_TIME_FORMAT is used.

    Args:
        fmt: Explicit strftime format string or None.

    Returns:
        Resolved strftime format string.
    """
    if fmt is not None:
        return fmt

    curr = get_current_locale()
    nl_langinfo = getattr(locale, "nl_langinfo", None)
    d_t_fmt = getattr(locale, "D_T_FMT", None)
    cache_key = (curr, get_locale_generation(), nl_langinfo, d_t_fmt)
    cached = _TIME_FORMAT_CACHE[0] if _TIME_FORMAT_CACHE else None
    if cached is not None and cached[0] == cache_key:
        return cached[1]

    resolved = _resolve_nl_langinfo_format(curr, nl_langinfo, d_t_fmt)
    if resolved is None:
        prefix = curr.split("_", maxsplit=1)[0].split(".", maxsplit=1)[0].lower()
        resolved = _FALLBACK_TIME_FORMATS.get(prefix, DEFAULT_TIME_FORMAT)

    _TIME_FORMAT_CACHE[:] = [(cache_key, resolved)]
    return resolved
