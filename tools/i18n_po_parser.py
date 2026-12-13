"""Gettext PO catalog parser used by `tools/i18n_validation.py`."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass

_MSGSTR_PLURAL_RE = re.compile(r"^msgstr\[(\d+)\]\s+(.*)$")


@dataclass(frozen=True)
class PoCatalogEntry:
    """Parsed gettext PO entry with source strings, translations, and line number."""

    msgid: str
    msgid_plural: str | None
    msgstrs: tuple[str, ...]
    line_number: int = 1


def _unescape_po_str(escaped: str) -> str:
    """Unescape a double-quoted PO string literal."""
    stripped = escaped.strip()
    if not (stripped.startswith('"') and stripped.endswith('"')):
        return stripped

    try:
        return str(ast.literal_eval(stripped))
    except (ValueError, SyntaxError):
        return stripped.strip('"')


class _CatalogParser:
    """State machine for parsing active entries from a gettext PO catalog."""

    def __init__(self) -> None:
        self.entries: list[PoCatalogEntry] = []
        self._field: str | int | None = None
        self._msgid: str = ""
        self._msgid_plural: str | None = None
        self._msgstrs: dict[int, str] = {}
        self._line: int = 1

    def flush(self) -> None:
        """Finalize and append the active PO entry if non-header."""
        if self._field is not None and self._msgid:
            ordered = tuple(self._msgstrs[k] for k in sorted(self._msgstrs))
            self.entries.append(
                PoCatalogEntry(self._msgid, self._msgid_plural, ordered, self._line),
            )

        self._field = None
        self._msgid = ""
        self._msgid_plural = None
        self._msgstrs = {}

    def _append_continuation(self, val: str) -> None:
        """Append an unescaped continuation line to the active PO field."""
        if self._field == "msgid":
            self._msgid += val
        elif self._field == "msgid_plural" and self._msgid_plural is not None:
            self._msgid_plural += val
        elif isinstance(self._field, int):
            self._msgstrs[self._field] = self._msgstrs.get(self._field, "") + val

    def feed(self, line_no: int, line: str) -> None:
        """Process one stripped, non-comment line from a PO file."""
        if line.startswith("msgid "):
            self.flush()
            self._line = line_no
            self._field = "msgid"
            self._msgid = _unescape_po_str(line[6:])
        elif line.startswith("msgid_plural "):
            self._field = "msgid_plural"
            self._msgid_plural = _unescape_po_str(line[13:])
        elif line.startswith("msgstr "):
            self._field = 0
            self._msgstrs[0] = _unescape_po_str(line[7:])
        elif (match := _MSGSTR_PLURAL_RE.match(line)) is not None:
            idx = int(match.group(1))
            self._field = idx
            self._msgstrs[idx] = _unescape_po_str(match.group(2))
        elif line.startswith('"') and line.endswith('"'):
            self._append_continuation(_unescape_po_str(line))


def parse_po_catalog(po_text: str) -> list[PoCatalogEntry]:
    """Parse all non-header, non-obsolete entries from PO file text."""
    parser = _CatalogParser()
    for line_no, raw_line in enumerate(po_text.splitlines(), start=1):
        line = raw_line.strip()
        if line and not line.startswith("#"):
            parser.feed(line_no, line)

    parser.flush()
    return parser.entries
