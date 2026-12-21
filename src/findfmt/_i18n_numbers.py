"""Locale-aware decimal and integer grouping helpers for `findfmt.i18n`."""

from __future__ import annotations

import contextlib
import locale
from typing import TYPE_CHECKING, NamedTuple

from findfmt._i18n_locale import locale_language_key

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "LocaleSyncState",
    "format_grouped_digits",
    "format_integer_for_locale",
    "format_number_for_locale",
    "get_numeric_conventions",
]


class LocaleSyncState(NamedTuple):
    """Runtime locale identifier paired with cache generation and OS sync status."""

    locale: str
    generation: int = -1
    use_system_locale: bool = True


_GROUPING_THRESHOLD: int = 1000
_REGIONAL_DEFAULTS: Mapping[str, tuple[str, str, list[int]]] = {
    "ar": (".", ",", [3, 3, 0]),
    "cs": (",", "\u00a0", [3, 3, 0]),
    "de": (",", ".", [3, 3, 0]),
    "en": (".", ",", [3, 3, 0]),
    "es": (",", ".", [3, 3, 0]),
    "fr": (",", "\u202f", [3, 3, 0]),
    "id": (",", ".", [3, 3, 0]),
    "it": (",", ".", [3, 3, 0]),
    "ja": (".", ",", [3, 3, 0]),
    "ko": (".", ",", [3, 3, 0]),
    "nl": (",", ".", [3, 3, 0]),
    "pa": (".", ",", [3, 3, 0]),
    "pl": (",", "\u00a0", [3, 3, 0]),
    "pt": (",", ".", [3, 3, 0]),
    "ru": (",", "\u00a0", [3, 3, 0]),
    "sv": (",", "\u00a0", [3, 3, 0]),
    "tr": (",", ".", [3, 3, 0]),
    "uk": (",", "\u00a0", [3, 3, 0]),
    "ur": (".", ",", [3, 3, 0]),
    "vi": (",", ".", [3, 3, 0]),
    "zh": (".", ",", [3, 3, 0]),
}


def format_grouped_digits(digits: str, sep: str, grouping: list[int]) -> str:
    """Group digit string according to locale grouping rules."""
    if not grouping or not sep:
        return digits

    groups: list[str] = []
    tail = digits
    rule_idx = 0
    rule = grouping[0]
    char_max = getattr(locale, "CHAR_MAX", 127)
    while tail and rule > 0:
        if rule >= char_max:
            break

        groups.append(tail[-rule:])
        tail = tail[:-rule]
        if rule_idx + 1 < len(grouping):
            rule_idx += 1
            rule = grouping[rule_idx]
            if rule == 0:
                rule = grouping[rule_idx - 1]

    if tail:
        groups.append(tail)

    return sep.join(reversed(groups))


def _resolve_localeconv() -> tuple[str, str, list[int]]:
    """Query localeconv safely and return decimal point, separator, and grouping."""
    conv: Mapping[str, object] = {}
    with contextlib.suppress(locale.Error, ValueError, OSError):
        conv = locale.localeconv()

    dec_pt = str(conv.get("decimal_point") or ".")
    th_sep = str(conv.get("thousands_sep") or "")
    raw_grp = conv.get("grouping")
    grp: list[int] = list(raw_grp) if isinstance(raw_grp, (list, tuple)) else []
    return dec_pt, th_sep, grp


_CONVENTIONS_CACHE: list[tuple[tuple[str, int, bool, object], tuple[str, str, tuple[int, ...]]]] = []


def _compute_numeric_conventions(
    current_locale: str,
    *,
    use_system_locale: bool = True,
) -> tuple[str, str, list[int]]:
    """Compute `(decimal_point, thousands_sep, grouping)` from localeconv and regional fallbacks."""
    curr, prefix = locale_language_key(current_locale)
    if use_system_locale:
        dec_pt, th_sep, grp = _resolve_localeconv()
    else:
        dec_pt = "."
        th_sep = ""
        grp = list[int]()

    # South Asian numbering system (India, Bangladesh, Nepal) uses lakh/crore [3, 2, 0]
    if prefix in ("hi", "bn") or curr == "pa" or curr.endswith(("_in", "_bd")):
        return dec_pt, th_sep or ",", [3, 2, 0]

    if grp and th_sep:
        return dec_pt, th_sep, grp

    default_dec, default_sep, default_grp = _REGIONAL_DEFAULTS.get(
        prefix,
        (dec_pt, th_sep, grp),
    )
    return default_dec, default_sep, list(default_grp)


def get_numeric_conventions(
    current_locale: str,
    *,
    generation: int = -1,
    use_system_locale: bool = True,
) -> tuple[str, str, list[int]]:
    """Resolve `(decimal_point, thousands_sep, grouping)` for the given locale."""
    cache_key = (current_locale, generation, use_system_locale, locale.localeconv)
    cached = _CONVENTIONS_CACHE[0] if generation >= 0 and _CONVENTIONS_CACHE else None
    if cached is not None and cached[0] == cache_key:
        dec_pt, th_sep, cached_grp = cached[1]
        return dec_pt, th_sep, list(cached_grp)

    result = _compute_numeric_conventions(current_locale, use_system_locale=use_system_locale)
    if generation >= 0:
        _CONVENTIONS_CACHE[:] = [(cache_key, (result[0], result[1], tuple(result[2])))]

    return result


def _format_grouped_number(
    value: float,
    decimals: int,
    conventions: tuple[str, str, list[int]],
    *,
    use_system_locale: bool = True,
) -> str:
    """Format a floating point number with locale thousands grouping."""
    dec_pt, th_sep, grp = conventions
    if use_system_locale and grp != [3, 2, 0]:
        try:
            res = locale.format_string(f"%.{decimals}f", value, grouping=True)
            has_sep = th_sep in res or abs(value) < _GROUPING_THRESHOLD
            if dec_pt in res and has_sep:
                return res
        except (locale.Error, ValueError, TypeError):
            pass

    raw = f"{abs(value):.{decimals}f}"
    parts = raw.split(".")
    int_part = format_grouped_digits(parts[0], th_sep, grp)
    sign = "-" if value < 0 else ""
    if decimals > 0:
        return f"{sign}{int_part}{dec_pt}{parts[1]}"

    return f"{sign}{int_part}"


def format_number_for_locale(
    value: float,
    state: LocaleSyncState,
    decimals: int = 1,
    *,
    grouping: bool = False,
) -> str:
    """Format a floating point number respecting LC_NUMERIC decimal separator."""
    conventions = get_numeric_conventions(
        state.locale,
        generation=state.generation,
        use_system_locale=state.use_system_locale,
    )
    dec_pt = conventions[0]
    if not grouping:
        raw = f"{value:.{decimals}f}"
        if decimals > 0 and dec_pt != ".":
            raw = raw.replace(".", dec_pt, 1)

        return raw

    return _format_grouped_number(
        value,
        decimals,
        conventions,
        use_system_locale=state.use_system_locale,
    )


def format_integer_for_locale(
    value: int,
    state: LocaleSyncState,
    *,
    grouping: bool = False,
) -> str:
    """Format an integer respecting LC_NUMERIC thousands separator if requested."""
    if not grouping:
        return str(value)

    _dec_pt, th_sep, grp = get_numeric_conventions(
        state.locale,
        generation=state.generation,
        use_system_locale=state.use_system_locale,
    )
    if not th_sep or not grp:
        return str(value)

    if state.use_system_locale and grp != [3, 2, 0]:
        try:
            res = locale.format_string("%d", value, grouping=True)
            if th_sep in res or abs(value) < _GROUPING_THRESHOLD:
                return res
        except (locale.Error, ValueError, TypeError):
            pass

    sign = "-" if value < 0 else ""
    return sign + format_grouped_digits(str(abs(value)), th_sep, grp)
