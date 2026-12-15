"""Bounded non-blocking regular-file and stream byte/text readers for parsers (#925)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from findfmt.exceptions import ParserError

if TYPE_CHECKING:
    from typing import TextIO

__all__: list[str] = []
MAX_BUFFERED_INPUT_BYTES = 64 * 1024 * 1024
_IO_CHUNK_BYTES = 65_536


def decode_input_bytes(data: bytes) -> str:
    """Decode raw bytes using os.fsdecode with UTF-8 surrogateescape fallback."""
    try:
        return os.fsdecode(data)
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="surrogateescape")


def open_regular_input_file(from_file: str) -> BinaryIO:
    """Open ``from_file`` non-blocking and verify ``S_ISREG`` via ``fstat``."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(Path(from_file), flags)
    except (OSError, ValueError) as err:
        msg = f"Cannot read input from '{from_file}': {err}"
        raise ParserError(msg) from err

    try:
        st = os.fstat(fd)
    except OSError as err:
        os.close(fd)
        msg = f"Cannot read input from '{from_file}': {err}"
        raise ParserError(msg) from err

    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        msg = f"Cannot read input from '{from_file}': not a regular file"
        raise ParserError(msg)

    try:
        return os.fdopen(fd, "rb")
    except OSError as err:
        os.close(fd)
        msg = f"Cannot read input from '{from_file}': {err}"
        raise ParserError(msg) from err


def read_bounded_bytes(
    binary_stream: BinaryIO,
    *,
    max_bytes: int,
    source_desc: str,
) -> bytes:
    """Read at most ``max_bytes`` from ``binary_stream``, raising ``ParserError`` if exceeded."""
    chunks: list[bytes] = []
    remaining = max_bytes
    while True:
        chunk = binary_stream.read(min(_IO_CHUNK_BYTES, remaining + 1))
        if not chunk:
            break

        if len(chunk) > remaining:
            msg = f"Input from {source_desc} exceeds maximum size of {max_bytes} bytes"
            raise ParserError(msg)

        chunks.append(chunk)
        remaining -= len(chunk)

    return b"".join(chunks)


def read_bounded_text(
    text_stream: TextIO,
    *,
    max_chars: int,
    source_desc: str,
) -> str:
    """Read at most ``max_chars`` characters from a text-only stream."""
    chunks: list[str] = []
    remaining = max_chars
    while True:
        chunk = text_stream.read(min(_IO_CHUNK_BYTES, remaining + 1))
        if not chunk:
            break

        if len(chunk) > remaining:
            msg = f"Input from {source_desc} exceeds maximum size of {max_chars} bytes"
            raise ParserError(msg)

        chunks.append(chunk)
        remaining -= len(chunk)

    return "".join(chunks)
