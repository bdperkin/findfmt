"""String manipulation, sanitization, quoting, and metadata formatting utilities."""

from __future__ import annotations

import datetime as dt
import re
import stat
import unicodedata
from typing import TYPE_CHECKING

from findfmt.utils._time_format import DEFAULT_TIME_FORMAT, resolve_time_format

if TYPE_CHECKING:
    import os
    from collections.abc import Callable

_MIN_PRINTABLE_ASCII = 32
_DEL_ASCII = 127
_C1_CONTROL_MIN = 128
_C1_CONTROL_MAX = 159

_ANSI_ESCAPE_RE = re.compile(
    r"""
    \x1b\[[0-?]*[ -/]*[@-~]                                          # 7-bit CSI sequence
    | \x1b\][^\x07\x1b]*(?:\x07|\x1b\\)                              # 7-bit OSC sequence
    | \x1b[PX^_][^\x07\x1b\x90\x98\x9c\x9d\x9e\x9f]*(?:\x07|\x1b\\|\x9c)  # 7-bit DCS/SOS/PM/APC
    | \x1b[ -/]*[0-~]                                                # 7-bit Fe/Fs/Fp sequence
    | \x9b[0-?]*[ -/]*[@-~]                                          # 8-bit C1 CSI sequence
    | \x9d[^\x07\x1b\x90\x98\x9c\x9d\x9e\x9f]*(?:\x07|\x1b\\|\x9c)   # 8-bit C1 OSC sequence
    | [\x90\x98\x9e\x9f][^\x07\x1b\x90\x98\x9c\x9d\x9e\x9f]*(?:\x07|\x1b\\|\x9c)  # 8-bit DCS/SOS/PM/APC
    """,
    re.VERBOSE,
)
_ANSI_INTRODUCERS: tuple[str, ...] = ("\x1b", "\x90", "\x98", "\x9b", "\x9d", "\x9e", "\x9f")
_STRAY_ANSI_TABLE = str.maketrans(dict.fromkeys(_ANSI_INTRODUCERS, ""))

_URI_FORBIDDEN_CHARS = {
    c
    for c in (chr(i) for i in range(256))
    if ord(c) < _MIN_PRINTABLE_ASCII
    or ord(c) == _DEL_ASCII
    or (_C1_CONTROL_MIN <= ord(c) <= _C1_CONTROL_MAX)
    or c == "\x1b"
}

_ASCII_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_ASCII_CTRL_TABLE = str.maketrans({**dict.fromkeys(range(_MIN_PRINTABLE_ASCII), "?"), _DEL_ASCII: "?"})
_CELL_LEN_CACHE: list[Callable[[str], int]] = []

__all__ = [
    "DEFAULT_TIME_FORMAT",
    "cell_width",
    "format_display_path",
    "format_osc8_link",
    "format_timestamp",
    "get_classification_indicator",
    "mask_control_characters",
    "pad_to_cell_width",
    "quote_filename",
    "resolve_time_format",
    "strip_ansi_escapes",
]


def strip_ansi_escapes(text: str) -> str:
    """Strip ANSI escape sequences (CSI, OSC, DCS/SOS/PM/APC, and 8-bit C1) from text.

    Iterates until fixed point so nested sequences cannot reassemble a live escape,
    then removes any stray 7-bit or 8-bit escape introducers.

    Args:
        text: Input string potentially containing ANSI escape sequences.

    Returns:
        String with all recognized ANSI escape sequences and introducers removed.
    """
    if not any(ch in text for ch in _ANSI_INTRODUCERS):
        return text

    current = text
    while True:
        cleaned = _ANSI_ESCAPE_RE.sub("", current)
        if cleaned == current:
            break

        current = cleaned

    return current.translate(_STRAY_ANSI_TABLE)


def _strip_uri_forbidden(uri: str) -> str:
    """Strip ASCII/C1 control characters and Unicode format (Cf/BiDi) controls from a URI."""
    return "".join(
        c
        for c in uri
        if c not in _URI_FORBIDDEN_CHARS and not (ord(c) > _DEL_ASCII and unicodedata.category(c) == "Cf")
    )


def mask_control_characters(text: str) -> str:
    """Replace non-printable and bidirectional control characters with question marks.

    Args:
        text: Input string potentially containing control characters.

    Returns:
        String with C0 (ord < 32), DEL (ord == 127), C1 (128 <= ord <= 159),
        and Unicode format (Cf) control characters replaced by '?'.
    """
    if text.isascii():
        if not _ASCII_CTRL_RE.search(text):
            return text

        return text.translate(_ASCII_CTRL_TABLE)

    return "".join(
        "?"
        if ord(c) < _MIN_PRINTABLE_ASCII
        or ord(c) == _DEL_ASCII
        or (_C1_CONTROL_MIN <= ord(c) <= _C1_CONTROL_MAX)
        or (ord(c) > _DEL_ASCII and unicodedata.category(c) == "Cf")
        else c
        for c in text
    )


def _sanitize_terminal_text(text: str) -> str:
    """Strip ANSI escape sequences and mask C0/C1/BiDi control characters for terminal display."""
    return mask_control_characters(strip_ansi_escapes(text))


def _sanitize_rich_text(text: str) -> str:
    """Sanitize terminal escapes and control characters, then escape Rich markup brackets."""
    import rich.markup

    return rich.markup.escape(_sanitize_terminal_text(text))


def _get_cell_len() -> Callable[[str], int]:
    """Return lazily imported and cached ``rich.cells.cell_len`` callable."""
    if not _CELL_LEN_CACHE:
        from rich.cells import cell_len

        _CELL_LEN_CACHE.append(cell_len)

    return _CELL_LEN_CACHE[0]


def cell_width(text: str) -> int:
    """Calculate the terminal monospace cell display width of a string.

    Accounts for ANSI escape sequences (which occupy 0 display cells) and
    East Asian full-width/double-width characters (which occupy 2 display cells).

    Args:
        text: String whose display width is to be measured.

    Returns:
        Total number of terminal display cells occupied by the string.
    """
    clean_text = strip_ansi_escapes(text)
    if clean_text.isascii() and clean_text.isprintable():
        return len(clean_text)

    return _get_cell_len()(clean_text)


def pad_to_cell_width(
    text: str,
    width: int,
    align: str = "left",
    fillchar: str = " ",
) -> str:
    """Pad a string to target cell width respecting double-width CJK characters.

    Args:
        text: Input string to pad.
        width: Desired display width in terminal cells.
        align: Alignment direction ('left', 'right', or 'center').
        fillchar: Single-width character used for padding (defaults to ' ').

    Returns:
        Padded string with target cell width.
    """
    current_width = cell_width(text)
    padding = max(0, width - current_width)
    if padding == 0:
        return text

    if align == "center":
        left_pad = padding // 2
        right_pad = padding - left_pad
        return f"{fillchar * left_pad}{text}{fillchar * right_pad}"

    if align == "right":
        return f"{fillchar * padding}{text}"

    return f"{text}{fillchar * padding}"


def format_osc8_link(text: str, uri: str) -> str:
    """Wrap text in an OSC 8 terminal hyperlink escape sequence.

    Args:
        text: Display text visible in terminal.
        uri: Destination hyperlink target URI.

    Returns:
        ANSI string containing OSC 8 escape sequences wrapping the text.
    """
    clean_uri = _strip_uri_forbidden(uri)
    return f"\033]8;;{clean_uri}\033\\{text}\033]8;;\033\\"


def quote_filename(text: str) -> str:
    """Enclose filename in double quotes, escaping embedded quotes and backslashes.

    Args:
        text: Input filename or path string.

    Returns:
        Double-quoted string with interior backslashes and double quotes escaped.
    """
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _wrap_osc8_link(text: str, uri: str, *, escape_markup: bool) -> str:
    """Wrap text in an OSC 8 hyperlink, keeping Rich markup safe when enabled."""
    if escape_markup:
        safe_uri = uri.replace("[", "%5B").replace("]", "%5D")
        wrapped_text = f"\\{text}" if text.startswith("\\") else text
        return format_osc8_link(wrapped_text, safe_uri)

    return format_osc8_link(text, uri)


def format_display_path(  # noqa: PLR0913 - wide CLI/config signature
    path_str: str,
    *,
    quote_name: bool = False,
    hide_control_chars: bool = False,
    literal: bool = False,
    indicator: str | None = None,
    hyperlink: bool = False,
    uri: str | None = None,
    escape_markup: bool = False,
) -> str:
    """Format path string applying control character masking, quoting, indicators, and links.

    Args:
        path_str: Raw path or filename string.
        quote_name: Whether to enclose in double quotes with backslash escaping.
        hide_control_chars: Whether to mask non-printable and bidirectional control
            characters as '?'.
        literal: Whether to output characters verbatim without masking.
        indicator: Optional classification indicator character to append.
        hyperlink: Whether to wrap formatted path in an OSC 8 terminal hyperlink.
        uri: Target destination URI for terminal hyperlink.
        escape_markup: Whether to escape Rich console markup characters ([ and ]).

    Returns:
        Formatted path or filename string.
    """
    result = path_str
    if not literal:
        result = strip_ansi_escapes(result)
        result = mask_control_characters(result)
    elif hide_control_chars:
        result = mask_control_characters(result)

    if quote_name:
        result = quote_filename(result)

    if indicator is not None:
        result = f"{result}{indicator}"

    if escape_markup:
        import rich.markup

        result = rich.markup.escape(result)

    if hyperlink and uri is not None and uri:
        result = _wrap_osc8_link(result, uri, escape_markup=escape_markup)

    return result


def format_timestamp(ts: float | None, fmt: str | None = None) -> str:
    """Format POSIX timestamp into a human-readable date/time string.

    Args:
        ts: Epoch timestamp in seconds, or None if unavailable.
        fmt: Optional strftime format string (defaults to localized format or '%b %d %H:%M').

    Returns:
        Formatted date/time string, or '-' if timestamp is None or cannot be formatted.
    """
    if ts is None:
        return "-"

    time_fmt = resolve_time_format(fmt)
    try:
        date_obj = dt.datetime.fromtimestamp(ts, tz=dt.UTC).astimezone()
        try:
            return date_obj.strftime(time_fmt)
        except ValueError:
            return date_obj.strftime(DEFAULT_TIME_FORMAT)
    except (OSError, OverflowError, ValueError):
        return "-"


def get_classification_indicator(
    *,
    is_dir: bool = False,
    is_symlink: bool = False,
    is_executable: bool = False,
    stat_result: os.stat_result | None = None,
) -> str | None:
    """Return the POSIX classification indicator character for a file.

    Args:
        is_dir: Whether the path represents a directory.
        is_symlink: Whether the path represents a symbolic link.
        is_executable: Whether the path is executable.
        stat_result: Optional stat_result for inspecting mode bits.

    Returns:
        Indicator character ('/', '*', '@', '=', '|', '>') or None.
    """
    if is_dir:
        return "/"

    if is_symlink:
        return "@"

    if stat_result is not None:
        mode = stat_result.st_mode
        if stat.S_ISSOCK(mode):
            return "="

        if stat.S_ISFIFO(mode):
            return "|"

        if hasattr(stat, "S_ISDOOR") and stat.S_ISDOOR(mode):
            return ">"

    return "*" if is_executable else None
