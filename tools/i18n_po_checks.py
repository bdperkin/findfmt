"""Header, plural arity, CLI flag, BiDi control, Rich stack, and trial format checks for PO catalogs."""

from __future__ import annotations

import re
import sys
from typing import TYPE_CHECKING

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

from tools.i18n_po_parser import PoCatalogEntry, parse_po_header

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "PLURAL_HEADER_RE",
    "TrialFormatArg",
    "are_rich_tags_balanced",
    "extract_cli_flags",
    "parse_plural_forms_header",
    "validate_bidi_controls",
    "validate_cli_flags_preserved",
    "validate_plural_arity",
    "validate_po_headers",
]
PLURAL_HEADER_RE = re.compile(
    r"Plural-Forms:\s*nplurals\s*=\s*(\d+)\s*;\s*plural\s*=\s*(.+?)(?:;|\\n|\r|\n|$)",
    re.IGNORECASE,
)
_PLURAL_VALUE_RE = re.compile(
    r"nplurals\s*=\s*(\d+)\s*;\s*plural\s*=\s*(.+?)(?:;|\\n|\r|\n|$)",
    re.IGNORECASE,
)
_CLI_FLAG_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:--[a-z0-9][a-z0-9-]*|-[a-zA-Z0])(?![A-Za-z0-9_])",
)
_BIDI_CONTROL_CODEPOINTS = frozenset(
    {
        0x061C,
        0x200E,
        0x200F,
        0x202A,
        0x202B,
        0x202C,
        0x202D,
        0x202E,
        0x2066,
        0x2067,
        0x2068,
        0x2069,
    },
)
_INT_FORMAT_TYPES = frozenset({"b", "c", "d", "n", "o", "x", "X", ",", "_"})
_FLOAT_FORMAT_TYPES = frozenset({"%", "e", "E", "f", "F", "g", "G"})


class TrialFormatArg:
    """Format-safe dummy placeholder accepting int, float, and string format specs."""

    @override
    def __format__(self, format_spec: str) -> str:
        """Format using an int, float, or str sample matching the format_spec type code."""
        if not format_spec:
            return "1"

        last = format_spec[-1]
        if last in _INT_FORMAT_TYPES:
            return format(1, format_spec)

        if last in _FLOAT_FORMAT_TYPES:
            return format(1.0, format_spec)

        return format("1", format_spec)


def parse_plural_forms_header(po_text_or_header: str) -> tuple[int, str]:
    """Parse `(nplurals, plural_expr)` from a PO catalog or `Plural-Forms:` header line."""
    match = PLURAL_HEADER_RE.search(po_text_or_header)
    if match is None:
        return 2, "(n != 1)"

    return int(match.group(1)), str(match.group(2)).strip()


def extract_cli_flags(text: str) -> set[str]:
    """Extract CLI option flags (e.g., `--format`, `--print0`, `-t`, `-L`) from `text`."""
    return {m.group(0) for m in _CLI_FLAG_RE.finditer(text)}


def validate_cli_flags_preserved(
    msgid: str,
    msgstr: str,
    *,
    msgid_plural: str | None = None,
) -> list[str]:
    """Verify that CLI flags required by `msgid` remain untranslated in `msgstr`."""
    if not msgid or not msgstr:
        return []

    expected = extract_cli_flags(msgid)
    if msgid_plural is not None:
        expected &= extract_cli_flags(msgid_plural)

    if not expected:
        return []

    missing = sorted(expected - extract_cli_flags(msgstr))
    return [f"Missing or translated CLI flag(s) {missing} in msgstr"] if missing else []


def _find_bidi_controls(text: str) -> set[str]:
    """Return Unicode BiDi override/embedding/isolate control characters in `text`."""
    return {ch for ch in text if ord(ch) in _BIDI_CONTROL_CODEPOINTS}


def validate_bidi_controls(
    msgid: str,
    msgstr: str,
    msgid_plural: str | None,
) -> list[str]:
    """Reject unexpected Unicode BiDi control characters in `msgstr`."""
    allowed = _find_bidi_controls(msgid)
    if msgid_plural is not None:
        allowed |= _find_bidi_controls(msgid_plural)

    unexpected = sorted(_find_bidi_controls(msgstr) - allowed)
    if not unexpected:
        return []

    rendered = ", ".join(f"U+{ord(ch):04X}" for ch in unexpected)
    return [f"Unexpected BiDi control character(s) in msgstr: {rendered}"]


def are_rich_tags_balanced(tags: list[str]) -> bool:
    """Return True if Rich opening and closing tags nest and close cleanly."""
    stack: list[str] = []
    for tag in tags:
        inner = tag[1:-1].strip()
        if inner.startswith("/"):
            if not stack:
                return False

            close_name = inner[1:].strip()
            top = stack.pop()
            if close_name and close_name != top and not top.startswith(f"{close_name}="):
                return False
        else:
            stack.append(inner)

    return not stack


def validate_po_headers(po_path: Path, po_text: str) -> tuple[list[str], int | None]:
    """Validate mandatory `Content-Type`, `Language`, and `Plural-Forms` PO headers."""
    headers = parse_po_header(po_text)
    if headers is None:
        return [f'{po_path}:1: missing PO header entry (msgid "")'], None

    errors: list[str] = []
    content_type = headers.get("content-type", "")
    if "charset=utf-8" not in content_type.lower():
        errors.append(
            f"{po_path}:1: missing or non-UTF-8 Content-Type header ({content_type!r})",
        )

    if not headers.get("language", "").strip():
        errors.append(f"{po_path}:1: missing or empty Language header")

    plural_forms = headers.get("plural-forms", "")
    match = _PLURAL_VALUE_RE.search(plural_forms)
    expected_nplurals: int | None = None
    if match is None or int(match.group(1)) < 1:
        errors.append(
            f"{po_path}:1: missing or invalid Plural-Forms header ({plural_forms!r})",
        )
    else:
        expected_nplurals = int(match.group(1))

    return errors, expected_nplurals


def validate_plural_arity(
    po_path: Path,
    entry: PoCatalogEntry,
    expected_nplurals: int | None,
) -> list[str]:
    """Verify plural entries provide exact contiguous `msgstr[0..nplurals-1]` slots."""
    if entry.msgid_plural is None or expected_nplurals is None:
        return []

    expected_indices = tuple(range(expected_nplurals))
    if entry.msgstr_indices != expected_indices:
        return [
            (
                f"{po_path}:{entry.line_number}: plural entry ({entry.msgid!r}) has msgstr indices "
                f"{list(entry.msgstr_indices)}, expected {list(expected_indices)} "
                f"(nplurals={expected_nplurals})"
            ),
        ]

    return []
