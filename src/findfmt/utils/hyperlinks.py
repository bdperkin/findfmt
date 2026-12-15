"""Terminal OSC 8 hyperlink generation and URI construction utilities."""

from __future__ import annotations

import functools
import re
import urllib.parse
from typing import TYPE_CHECKING

from findfmt.utils.strings import (
    _ANSI_ESCAPE_RE,
    _strip_uri_forbidden,
    format_osc8_link,
    strip_ansi_escapes,
)

if TYPE_CHECKING:
    from pathlib import PurePath

__all__ = [
    "build_file_uri",
    "format_hyperlink",
    "format_osc8_link",
    "format_rich_link",
]
_ESCAPE_SEQ_RE = _ANSI_ESCAPE_RE
_VALID_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*$")
_RICH_URI_ENCODE_TABLE = str.maketrans(
    {
        "[": "%5B",
        "]": "%5D",
        '"': "%22",
        "'": "%27",
        " ": "%20",
    },
)


def _sanitize_uri_component(comp: str) -> str:
    """Sanitize authority or scheme against ANSI escapes, controls, BiDi, and markup chars."""
    return _strip_uri_forbidden(strip_ansi_escapes(comp)).translate(
        _RICH_URI_ENCODE_TABLE,
    )


def _normalize_schema(schema: str) -> tuple[str, str]:
    """Parse scheme and rest components from a URI schema specification."""
    schema_str = schema if "://" in schema else f"{schema}://"
    scheme, rest = schema_str.split("://", 1)
    if not _VALID_SCHEME_RE.fullmatch(scheme):
        scheme = "file"

    return scheme, rest.strip("/")


@functools.lru_cache(maxsize=128)
def _prepare_uri_prefix(schema: str, authority: str | None) -> str:
    """Return sanitized and normalized URI prefix for a `(schema, authority)` pair."""
    sanitized_schema = _sanitize_uri_component(schema)
    scheme, rest_clean = _normalize_schema(sanitized_schema)
    if authority is not None and authority:
        sanitized_auth = _sanitize_uri_component(authority)
        if rest_clean:
            return f"{scheme}://{sanitized_auth}/{rest_clean}"

        return f"{scheme}://{sanitized_auth}"

    if rest_clean:
        return f"{scheme}://{rest_clean}"

    return f"{scheme}://"


def build_file_uri(
    path: PurePath | str,
    *,
    schema: str = "file://",
    authority: str | None = None,
) -> str:
    """Construct a well-formed URI for a filesystem path.

    Args:
        path: Filesystem path object or string.
        schema: URI schema prefix (e.g. 'file://', 'vscode://file/', 'subl://').
        authority: Optional URI authority component (e.g. 'localhost', hostname).

    Returns:
        Fully qualified, URL-encoded URI string.
    """
    posix_path = path.replace("\\", "/") if isinstance(path, str) else path.as_posix()
    if not posix_path.startswith("/"):
        posix_path = f"/{posix_path}"

    raw_bytes = posix_path.encode("utf-8", errors="surrogateescape")
    quoted_path = urllib.parse.quote_from_bytes(raw_bytes, safe=b"/:")
    prefix = _prepare_uri_prefix(schema, authority)
    return f"{prefix}{quoted_path}"


def format_rich_link(text: str, uri: str) -> str:
    """Format text as Rich console hyperlink markup.

    Args:
        text: Display text visible in terminal.
        uri: Destination hyperlink target URI.

    Returns:
        Rich markup string in [link=uri]text[/link] format.
    """
    clean_uri = _strip_uri_forbidden(strip_ansi_escapes(uri)).translate(
        _RICH_URI_ENCODE_TABLE,
    )
    return f"[link={clean_uri}]{text}[/link]"


def format_hyperlink(text: str, uri: str, *, rich_markup: bool = False) -> str:
    """Format a clickable hyperlink using either raw OSC 8 escapes or Rich markup.

    Args:
        text: Display text visible in terminal.
        uri: Destination hyperlink target URI.
        rich_markup: If True, returns Rich markup; otherwise raw OSC 8 sequence.

    Returns:
        Formatted hyperlink string.
    """
    if rich_markup:
        return format_rich_link(text, uri)

    return format_osc8_link(text, uri)
