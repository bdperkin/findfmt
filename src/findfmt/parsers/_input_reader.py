"""Bounded non-blocking and incremental streaming readers for --from-file / stdin (#925)."""

from __future__ import annotations

import itertools
import os
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from findfmt.exceptions import ParserError
from findfmt.i18n import _
from findfmt.parsers.flat_parser import parse_flat_listing
from findfmt.parsers.tab_parser import parse_tab_outline

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import TextIO

    from findfmt.parsers.flat_parser import ParsedEntry

__all__: list[str] = []

MAX_BUFFERED_INPUT_BYTES = 64 * 1024 * 1024
MAX_STREAM_RECORD_BYTES = 64 * 1024
_IO_CHUNK_BYTES = 65_536
_OUTLINE_PREFIXES = ("├──", "└──", "|--", "`--", "+--", "\\--")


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


def read_bounded_source_text(
    from_file: str | None,
    stream: TextIO | None = None,
    *,
    max_bytes: int = MAX_BUFFERED_INPUT_BYTES,
) -> str | None:
    """Read bounded text from stdin or a verified regular ``from_file`` path."""
    if from_file == "-":
        target_stream = stream or sys.stdin
        buffer = getattr(target_stream, "buffer", None)
        try:
            if buffer is not None:
                raw = read_bounded_bytes(buffer, max_bytes=max_bytes, source_desc="standard input")
                return decode_input_bytes(raw)

            return read_bounded_text(target_stream, max_chars=max_bytes, source_desc="standard input")
        except (OSError, UnicodeDecodeError) as err:
            msg = _("Cannot read input from standard input: {error}").format(error=err)
            raise ParserError(msg) from err

    if from_file is not None:
        with open_regular_input_file(from_file) as fh:
            try:
                raw = read_bounded_bytes(fh, max_bytes=max_bytes, source_desc=f"'{from_file}'")
            except OSError as err:
                msg = f"Cannot read input from '{from_file}': {err}"
                raise ParserError(msg) from err

            return decode_input_bytes(raw)

    return None


def _is_outline_line(line: str) -> bool:
    """Return True if a non-empty, non-comment line indicates an indented/tree outline."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return False

    return line[0] in (" ", "\t") or stripped.startswith(_OUTLINE_PREFIXES)


def _iter_delimited_records(
    first_chunk: bytes,
    binary_stream: BinaryIO,
    *,
    delim: bytes,
    max_record_bytes: int,
    source_desc: str,
) -> Iterator[str]:
    """Yield decoded records split by ``delim`` while enforcing ``max_record_bytes``."""
    buf = first_chunk
    while True:
        while delim in buf:
            rec, buf = buf.split(delim, 1)
            if delim == b"\n":
                rec = rec.rstrip(b"\r")

            if len(rec) > max_record_bytes:
                msg = f"Input record from {source_desc} exceeds maximum size of {max_record_bytes} bytes"
                raise ParserError(msg)

            if rec:
                yield decode_input_bytes(rec)

        if len(buf) > max_record_bytes:
            msg = f"Input record from {source_desc} exceeds maximum size of {max_record_bytes} bytes"
            raise ParserError(msg)

        more = binary_stream.read(_IO_CHUNK_BYTES)
        if not more:
            break

        buf += more

    if delim == b"\n":
        buf = buf.rstrip(b"\r")

    if buf:
        yield decode_input_bytes(buf)


class _NulStreamIter:
    """Iterator wrapper marking a streamed record iterable as NUL-delimited."""

    nul_delimited: bool = True

    def __init__(self, records: Iterator[str]) -> None:
        self._records = records

    def __iter__(self) -> Iterator[str]:
        return self._records


def _stream_newline_entries(records: Iterator[str]) -> Iterator[ParsedEntry]:
    """Stream flat entries in O(1) RAM, transitioning to ``parse_tab_outline`` on any outline line."""
    prev_line: str | None = None
    for line in records:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if _is_outline_line(line):
            prefix = (prev_line, line) if prev_line is not None else (line,)
            yield from parse_tab_outline(itertools.chain(prefix, records))
            return

        if prev_line is not None:
            yield from parse_flat_listing((prev_line,))

        prev_line = line

    if prev_line is not None:
        yield from parse_flat_listing((prev_line,))


def _stream_binary_entries(
    binary_stream: BinaryIO,
    *,
    source_desc: str,
    max_record_bytes: int,
) -> Iterator[ParsedEntry]:
    """Stream flat, NUL, and outline entries incrementally in O(1) memory."""
    first = binary_stream.read(_IO_CHUNK_BYTES)
    if not first:
        return

    if b"\0" in first:
        records = _iter_delimited_records(
            first,
            binary_stream,
            delim=b"\0",
            max_record_bytes=max_record_bytes,
            source_desc=source_desc,
        )
        yield from parse_flat_listing(_NulStreamIter(records))
        return

    newline_records = _iter_delimited_records(
        first,
        binary_stream,
        delim=b"\n",
        max_record_bytes=max_record_bytes,
        source_desc=source_desc,
    )
    yield from _stream_newline_entries(newline_records)


def _check_text_record_limit(
    records: list[str],
    *,
    max_record_bytes: int,
    source_desc: str,
) -> None:
    """Enforce ``max_record_bytes`` across split text-only stdin records."""
    for rec in records:
        if len(rec.encode("utf-8", errors="surrogateescape")) > max_record_bytes:
            msg = f"Input record from {source_desc} exceeds maximum size of {max_record_bytes} bytes"
            raise ParserError(msg)


def _stream_stdin_entries(
    target_stream: TextIO,
    *,
    max_record_bytes: int,
    max_buffered_bytes: int,
) -> Iterator[ParsedEntry]:
    """Stream parsed entries from standard input (binary buffer or text fallback)."""
    buffer = getattr(target_stream, "buffer", None)
    if buffer is not None:
        try:
            yield from _stream_binary_entries(
                buffer,
                source_desc="standard input",
                max_record_bytes=max_record_bytes,
            )
        except (OSError, UnicodeDecodeError) as err:
            msg = _("Cannot read input from standard input: {error}").format(error=err)
            raise ParserError(msg) from err

        return

    raw_text = read_bounded_source_text("-", stream=target_stream, max_bytes=max_buffered_bytes)
    if raw_text is None or not raw_text:
        return

    if "\0" in raw_text:
        parts = [x for x in raw_text.split("\0") if x]
        _check_text_record_limit(parts, max_record_bytes=max_record_bytes, source_desc="standard input")
        yield from parse_flat_listing(_NulStreamIter(iter(parts)))
        return

    lines = raw_text.splitlines()
    _check_text_record_limit(lines, max_record_bytes=max_record_bytes, source_desc="standard input")
    yield from _stream_newline_entries(iter(lines))


def stream_parsed_entries(
    from_file: str | None,
    stream: TextIO | None = None,
    *,
    max_record_bytes: int = MAX_STREAM_RECORD_BYTES,
    max_buffered_bytes: int = MAX_BUFFERED_INPUT_BYTES,
) -> Iterator[ParsedEntry]:
    """Stream parsed entries from ``from_file`` or ``stdin`` with bounded memory."""
    if from_file == "-":
        yield from _stream_stdin_entries(
            stream or sys.stdin,
            max_record_bytes=max_record_bytes,
            max_buffered_bytes=max_buffered_bytes,
        )
        return

    if from_file is not None:
        with open_regular_input_file(from_file) as fh:
            try:
                yield from _stream_binary_entries(
                    fh,
                    source_desc=f"'{from_file}'",
                    max_record_bytes=max_record_bytes,
                )
            except OSError as err:
                msg = f"Cannot read input from '{from_file}': {err}"
                raise ParserError(msg) from err
