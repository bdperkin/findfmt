"""Bidirectional (BiDi) script detection and UAX #9 terminal isolation helpers (#449)."""

from __future__ import annotations

import unicodedata

__all__ = [
    "FSI",
    "PDI",
    "has_rtl_chars",
    "isolate_bidi_text",
]
FSI: str = "\u2068"
PDI: str = "\u2069"
_RTL_BIDI_CLASSES: frozenset[str] = frozenset({"R", "AL"})


def has_rtl_chars(text: str) -> bool:
    """Return True if ``text`` contains any strong right-to-left (``R`` or ``AL``) character."""
    if text.isascii():
        return False

    return any(unicodedata.bidirectional(ch) in _RTL_BIDI_CLASSES for ch in text)


def isolate_bidi_text(text: str) -> str:
    """Wrap RTL-containing text in balanced Unicode ``FSI``/``PDI`` isolates.

    Leaves pure ASCII/LTR/CJK strings byte-identical while preventing strong RTL
    characters (Arabic, Urdu, Persian, Hebrew, N'Ko) from bleeding across neutral
    table borders (``│``) or tree connectors (``├──``, ``└──``) on BiDi-aware
    terminals implementing UAX #9.
    """
    if not text or not has_rtl_chars(text):
        return text

    if "\n" not in text:
        return f"{FSI}{text}{PDI}"

    return "\n".join(f"{FSI}{line}{PDI}" if has_rtl_chars(line) else line for line in text.split("\n"))
