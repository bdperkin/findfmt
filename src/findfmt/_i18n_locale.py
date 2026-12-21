"""Locale normalization, POSIX/GNU gettext detection, and territory resolution helpers."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "build_locale_candidates",
    "detect_locales_from_env",
    "is_posix_c_locale",
    "locale_language_key",
    "normalize_locale_tag",
]
_ISO_639_1_CODE_LEN: int = 2
_POSIX_ENV_VARS: tuple[str, ...] = ("LC_ALL", "LC_MESSAGES", "LANG")
_LANG_TO_TERRITORY: dict[str, str] = {
    "ar": "SA",
    "bn": "BD",
    "cs": "CZ",
    "da": "DK",
    "el": "GR",
    "en": "US",
    "fa": "IR",
    "he": "IL",
    "hi": "IN",
    "ja": "JP",
    "ko": "KR",
    "nb": "NO",
    "pa": "IN",
    "sv": "SE",
    "uk": "UA",
    "ur": "PK",
    "vi": "VN",
    "zh": "CN",
}


def is_posix_c_locale(locale_name: str) -> bool:
    """Return True when ``locale_name`` represents the POSIX ``C`` or ``POSIX`` locale."""
    base = locale_name.strip().split(".", maxsplit=1)[0].split("@", maxsplit=1)[0]
    return base in ("C", "POSIX")


def normalize_locale_tag(locale_name: str) -> str:
    """Normalize BCP-47 hyphens to POSIX underscores while preserving encoding/modifier suffixes."""
    cleaned = locale_name.strip()
    if is_posix_c_locale(cleaned):
        return cleaned

    prefix, sep_at, modifier = cleaned.partition("@")
    base, sep_dot, encoding = prefix.partition(".")
    normalized = base.replace("-", "_")
    if sep_dot:
        normalized = f"{normalized}.{encoding}"

    if sep_at:
        normalized = f"{normalized}@{modifier}"

    return normalized


def locale_language_key(locale_name: str) -> tuple[str, str]:
    """Return ``(normalized_base_lower, primary_lang_lower)`` stripped of encoding and modifier."""
    base = locale_name.strip().split("@", maxsplit=1)[0].split(".", maxsplit=1)[0]
    normalized = base.replace("-", "_").lower()
    primary = normalized.split("_", maxsplit=1)[0]
    return normalized, primary


def _append_unique_tokens(
    target: list[str],
    seen: set[str],
    values: list[str],
) -> None:
    """Append non-empty stripped locale tokens to ``target`` in order without duplicates."""
    for value in values:
        cleaned = value.strip()
        if cleaned and cleaned not in seen:
            target.append(cleaned)
            seen.add(cleaned)


def detect_locales_from_env(env: Mapping[str, str] | None = None) -> list[str]:
    """Return preferred locale identifiers following GNU gettext / POSIX precedence.

    When the effective POSIX locale (``LC_ALL`` -> ``LC_MESSAGES`` -> ``LANG``) is explicitly
    ``C`` or ``POSIX`` (including ``C.UTF-8`` / ``C.utf8``), ``LANGUAGE`` is ignored per the
    GNU gettext specification. Only ``LANGUAGE`` is split on ``':'``.
    """
    mapping = os.environ if env is None else env
    posix_values = [val for var in _POSIX_ENV_VARS if (val := mapping.get(var, "").strip())]
    if posix_values and is_posix_c_locale(posix_values[0]):
        return [posix_values[0]]

    locales: list[str] = []
    seen: set[str] = set()
    lang_list = mapping.get("LANGUAGE", "")
    if lang_list:
        _append_unique_tokens(locales, seen, lang_list.split(":"))

    _append_unique_tokens(locales, seen, posix_values)
    return locales or ["C"]


def build_locale_candidates(locale_name: str) -> list[str]:
    """Build ordered OS ``locale.setlocale`` candidate strings for ``locale_name``."""
    norm = normalize_locale_tag(locale_name)
    prefix, sep_at, modifier = norm.partition("@")
    suffix = f"@{modifier}" if sep_at else ""
    candidates = [norm]
    if "." not in prefix:
        candidates.extend([f"{prefix}.UTF-8{suffix}", f"{prefix}.utf8{suffix}"])

    if len(norm) == _ISO_639_1_CODE_LEN:
        low = norm.lower()
        territory = _LANG_TO_TERRITORY.get(low, norm.upper())
        candidates.extend(
            [
                f"{low}_{territory}.UTF-8",
                f"{low}_{territory}.utf8",
                f"{low}_{territory}",
            ],
        )

    return candidates
