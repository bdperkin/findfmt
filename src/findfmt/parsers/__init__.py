"""External listing parsers and stream ingestion package."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from findfmt.exceptions import ParserError
    from findfmt.parsers.engine import (
        classify_file_offline,
        detect_input_format,
        ingest_from_file,
    )
    from findfmt.parsers.flat_parser import ParsedEntry, parse_flat_listing
    from findfmt.parsers.symlink_parser import parse_symlink_target
    from findfmt.parsers.tab_parser import parse_tab_outline

_LAZY_ATTRS: dict[str, str] = {
    "ParsedEntry": "findfmt.parsers.flat_parser",
    "ParserError": "findfmt.exceptions",
    "classify_file_offline": "findfmt.parsers.engine",
    "detect_input_format": "findfmt.parsers.engine",
    "ingest_from_file": "findfmt.parsers.engine",
    "parse_flat_listing": "findfmt.parsers.flat_parser",
    "parse_symlink_target": "findfmt.parsers.symlink_parser",
    "parse_tab_outline": "findfmt.parsers.tab_parser",
}

__all__ = [
    "ParsedEntry",
    "ParserError",
    "classify_file_offline",
    "detect_input_format",
    "ingest_from_file",
    "parse_flat_listing",
    "parse_symlink_target",
    "parse_tab_outline",
]


def __getattr__(name: str) -> object:
    """Lazily resolve external listing parser symbols on demand."""
    mod_name = _LAZY_ATTRS.get(name)
    if mod_name is not None:
        value = getattr(importlib.import_module(mod_name), name)
        globals()[name] = value
        return value

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    """Return module attributes including lazily exported parser symbols."""
    return sorted({*globals(), *__all__})
