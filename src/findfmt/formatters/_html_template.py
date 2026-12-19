"""HTML5 document template, URL encoding, and fragment-loading helpers for HtmlFormatter."""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING, Literal

from findfmt._i18n_locale import is_posix_c_locale
from findfmt.exceptions import FindFmtError
from findfmt.i18n import N_, _, get_current_locale

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "DEFAULT_CSP_META",
    "DEFAULT_TITLE",
    "HTML_TEMPLATE",
    "build_href",
    "get_html_dir",
    "get_html_lang",
    "read_utf8_fragment",
    "validate_base_href",
]
DEFAULT_TITLE = N_("Directory Tree")
DEFAULT_CSP_META = (
    '  <meta http-equiv="Content-Security-Policy" '
    "content=\"default-src 'none'; style-src 'unsafe-inline'\">\n"
)
_ALLOWED_BASE_HREF_SCHEMES: frozenset[str] = frozenset({"", "http", "https", "file"})
_MIN_PRINTABLE_ASCII = 32
_DEL_ASCII = 127
_BCP47_REGION_LEN = 2
_BCP47_EXTLANG_LEN = 3
_BCP47_SCRIPT_LEN = 4
_RTL_LANGS: frozenset[str] = frozenset(
    {"ar", "ckb", "dv", "fa", "he", "iw", "nqo", "ps", "sd", "ug", "ur", "yi"},
)
_RTL_SCRIPTS: frozenset[str] = frozenset(
    {"adlm", "arab", "hebr", "mand", "mend", "nkoo", "rohg", "samr", "syrc", "thaa"},
)
HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="{lang}" dir="{dir}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
{csp}  <title>{title}</title>
  <style>
    body {{
      font-family:
        ui-monospace,
        SFMono-Regular,
        Menlo,
        Monaco,
        Consolas,
        "Liberation Mono",
        "Courier New",
        monospace;
      margin: 2rem;
      background: #ffffff;
      color: #24292f;
    }}
    h1 {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
      font-size: 1.5rem;
      margin-bottom: 1rem;
    }}
    .tree {{
      line-height: 1.6;
      font-size: 0.95rem;
      direction: ltr;
      unicode-bidi: isolate;
    }}
    .tree a {{
      text-decoration: none;
      color: #0969da;
    }}
    .tree a:hover {{
      text-decoration: underline;
    }}
    .tree .dir {{
      font-weight: bold;
      color: #0969da;
    }}
    .tree .file {{
      color: #24292f;
    }}
    .tree .symlink {{
      color: #8250df;
    }}
    .tree .meta {{
      color: #57606a;
      margin-inline-end: 0.5rem;
    }}
    .tree .size {{
      color: #1a7f37;
      margin-inline-start: 0.5rem;
    }}
    .tree .mime {{
      color: #6e7781;
      margin-inline-start: 0.5rem;
      font-style: italic;
    }}
    .tree .badge {{
      display: inline-block;
      padding: 0.1em 0.4em;
      font-size: 0.8em;
      font-weight: 500;
      border-radius: 4px;
      background-color: #f6f8fa;
      border: 1px solid #d0d7de;
      color: #24292f;
      margin-inline-start: 0.25rem;
    }}
  </style>
</head>
<body>
  <h1>{title}</h1>
{intro}  <pre class="tree"><code>{listing}</code></pre>
{outro}</body>
</html>
"""


def _format_bcp47_subtag(subtag: str) -> str:
    """Format a non-primary BCP-47 subtag using canonical script/region casing."""
    if len(subtag) == _BCP47_REGION_LEN and subtag.isalpha():
        return subtag.upper()

    if len(subtag) == _BCP47_SCRIPT_LEN and subtag.isalpha():
        return subtag.title()

    return subtag.lower()


def get_html_lang(locale_name: str | None = None) -> str:
    """Return a canonical BCP-47 HTML ``lang`` attribute derived from the active locale."""
    raw = get_current_locale() if locale_name is None else locale_name
    if not raw or is_posix_c_locale(raw):
        return "en"

    base = raw.strip().split("@", maxsplit=1)[0].split(".", maxsplit=1)[0]
    raw_parts = [part for part in base.replace("_", "-").split("-") if part.isalnum()]
    if not raw_parts:
        return "en"

    return "-".join([raw_parts[0].lower(), *(_format_bcp47_subtag(p) for p in raw_parts[1:])])


def _resolve_script_dir(subtags: list[str], modifier: str) -> Literal["ltr", "rtl"] | None:
    """Resolve explicit direction from a BCP-47 script subtag or ``@modifier``, if present."""
    idx = 0
    while idx < len(subtags) and len(subtags[idx]) == _BCP47_EXTLANG_LEN and subtags[idx].isalpha():
        idx += 1

    if idx < len(subtags) and len(subtags[idx]) == _BCP47_SCRIPT_LEN and subtags[idx].isalpha():
        return "rtl" if subtags[idx].lower() in _RTL_SCRIPTS else "ltr"

    mod_lower = modifier.strip().lower()
    if mod_lower in _RTL_SCRIPTS:
        return "rtl"

    return "ltr" if mod_lower in {"latin", "latn"} else None


def get_html_dir(locale_name: str | None = None) -> Literal["ltr", "rtl"]:
    """Return script-aware HTML ``dir`` attribute (``'rtl'`` or ``'ltr'``) for the active locale."""
    raw = get_current_locale() if locale_name is None else locale_name
    if not raw or is_posix_c_locale(raw):
        return "ltr"

    before_mod, _, modifier = raw.strip().partition("@")
    base = before_mod.split(".", maxsplit=1)[0]
    raw_parts = [part for part in base.replace("_", "-").split("-") if part.isalnum()]
    if not raw_parts:
        return "ltr"

    explicit = _resolve_script_dir(raw_parts[1:], modifier)
    if explicit is not None:
        return explicit

    return "rtl" if raw_parts[0].lower() in _RTL_LANGS else "ltr"


def validate_base_href(base_href: str | None) -> str | None:
    """Validate optional HTML base_href against disallowed URI schemes and control bytes."""
    if base_href is None or not base_href:
        return base_href

    if any(ord(c) < _MIN_PRINTABLE_ASCII or ord(c) == _DEL_ASCII for c in base_href):
        msg = _("Invalid control character in base_href URI.")
        raise FindFmtError(msg)

    cleaned = base_href.strip()
    scheme = urllib.parse.urlsplit(cleaned).scheme.lower()
    if scheme not in _ALLOWED_BASE_HREF_SCHEMES:
        msg = _(
            "Unsupported base_href URI scheme: '{scheme}'. "
            "Allowed schemes: http, https, file, or relative path.",
        ).format(scheme=scheme)
        raise FindFmtError(msg)

    return cleaned


def build_href(base_href: str | None, target_path: Path) -> str:
    """Format and URL-encode path with optional base HREF prefix."""
    safe_base = validate_base_href(base_href)
    posix_path = target_path.as_posix()
    if posix_path in {".", ""}:
        return safe_base or "."

    quoted_segments = [
        urllib.parse.quote_from_bytes(
            seg.encode("utf-8", errors="surrogateescape"),
        )
        for seg in posix_path.split("/")
        if seg
    ]
    quoted_path = "/".join(quoted_segments)
    if safe_base is None or not safe_base:
        return quoted_path

    if safe_base.endswith("/"):
        return f"{safe_base}{quoted_path}"

    return f"{safe_base}/{quoted_path}"


def read_utf8_fragment(path: Path) -> str:
    """Read an HTML template fragment as UTF-8, raising FindFmtError on failure."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        msg = _("Cannot read '{path}' as UTF-8: {error}").format(path=path, error=err)
        raise FindFmtError(msg) from err
