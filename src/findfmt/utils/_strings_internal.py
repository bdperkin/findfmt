"""Internal ANSI, C0/C1 control-character, and URI-sanitization constants and helpers."""

from __future__ import annotations

import re
import unicodedata

__all__: list[str] = []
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
_ANSI_INTRODUCERS: tuple[str, ...] = (
    "\x1b",
    "\x90",
    "\x98",
    "\x9b",
    "\x9d",
    "\x9e",
    "\x9f",
)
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
_ASCII_CTRL_TABLE = str.maketrans(
    {**dict.fromkeys(range(_MIN_PRINTABLE_ASCII), "?"), _DEL_ASCII: "?"},
)


def strip_uri_forbidden(uri: str) -> str:
    """Strip ASCII/C1 control characters and Unicode format (Cf/BiDi) controls from a URI."""
    return "".join(
        c
        for c in uri
        if c not in _URI_FORBIDDEN_CHARS and not (ord(c) > _DEL_ASCII and unicodedata.category(c) == "Cf")
    )
