"""Single-pass Rust comment and literal masker preserving exact line and column offsets (#594)."""

from __future__ import annotations

import re

_RAW_STRING_PREFIX_RE = re.compile(r'(?:b|c)?r(#*)"')
_RAW_STRING_LITERAL_RE = re.compile(r'^(?:b|c)?r(#*)"(.*)"\1$', re.DOTALL)
_QUOTED_STRING_LITERAL_RE = re.compile(r'^(?:b|c)?"(.*)"$', re.DOTALL)
_SIMPLE_ESCAPE_MAP: dict[str, str] = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "0": " ",
    '"': '"',
    "'": "'",
    "\\": "\\",
}


def _is_ident_char(ch: str) -> bool:
    """Return True when `ch` can be part of a Rust ASCII identifier."""
    return ch.isalnum() or ch == "_"


def _mask_slice(chars: list[str], start: int, end: int) -> None:
    """Replace non-newline characters in `chars[start:end]` with spaces in place."""
    for pos in range(start, end):
        if chars[pos] != "\n":
            chars[pos] = " "


def consume_line_comment(content: str, start: int) -> tuple[int, str | None]:
    """Consume a `//` comment starting at `start` and return `(end_index, non_doc_body)`."""
    newline_pos = content.find("\n", start + 2)
    end = len(content) if newline_pos == -1 else newline_pos
    raw_after_slashes = content[start + 2 : end]
    is_doc = raw_after_slashes.startswith("!") or (
        raw_after_slashes.startswith("/") and not raw_after_slashes.startswith("//")
    )
    return end, (None if is_doc else raw_after_slashes.strip())


def _scan_nested_block_end(content: str, start: int) -> tuple[int, int]:
    """Advance past nested `/* ... */` pairs starting at `start` and return `(end_idx, depth)`."""
    idx = start + 2
    depth = 1
    n = len(content)
    while idx < n and depth > 0:
        two = content[idx : idx + 2]
        if two == "/*":
            depth += 1
            idx += 2
        elif two == "*/":
            depth -= 1
            idx += 2
        else:
            idx += 1

    return idx, depth


def _is_doc_block_inner(inner: str) -> bool:
    """Return True when block comment body `inner` belongs to a `/**` or `/*!` doc comment."""
    return inner.startswith("!") or (inner.startswith("*") and not inner.startswith("**"))


def consume_block_comment(
    content: str,
    start: int,
) -> tuple[int, list[tuple[int, str]]]:
    """Consume a nested `/* ... */` comment and return `(end_index, [(line_offset, text)])`."""
    end_idx, depth = _scan_nested_block_end(content, start)
    inner = content[start + 2 : end_idx - 2 if depth == 0 else end_idx]
    if _is_doc_block_inner(inner):
        return end_idx, []

    chunks = [
        (offset, part.strip(" \t*")) for offset, part in enumerate(inner.split("\n")) if part.strip(" \t*")
    ]
    return end_idx, chunks


def _match_raw_string_prefix(content: str, idx: int) -> tuple[int, int] | None:
    """Match `[b|c]r#*"` at `idx` when not preceded by an identifier character."""
    if idx > 0 and _is_ident_char(content[idx - 1]):
        return None

    match = _RAW_STRING_PREFIX_RE.match(content, idx)
    if match is None:
        return None

    return match.end() - 1, len(match.group(1))


def _consume_raw_string(content: str, open_quote_idx: int, hash_count: int) -> int:
    """Return index immediately after closing `"` + `#` * `hash_count` of a raw string."""
    closing = '"' + ("#" * hash_count)
    found = content.find(closing, open_quote_idx + 1)
    return len(content) if found == -1 else found + len(closing)


def _consume_quoted_string(content: str, open_quote_idx: int) -> int:
    """Return index immediately after closing `"` of a standard escaped string literal."""
    n = len(content)
    idx = open_quote_idx + 1
    while idx < n:
        ch = content[idx]
        if ch == "\\":
            idx += 2
        elif ch == '"':
            return idx + 1
        else:
            idx += 1

    return n


def _try_consume_single_quoted_char(content: str, quote_idx: int) -> int | None:
    r"""Consume `'x'` or `'\...'` starting at `quote_idx`, leaving Rust lifetimes untouched."""
    n = len(content)
    if quote_idx + 2 >= n or content[quote_idx] != "'":
        return None

    second = content[quote_idx + 1]
    if second not in {"'", "\\", "\n"} and content[quote_idx + 2] == "'":
        return quote_idx + 3

    if second != "\\":
        return None

    idx = quote_idx + 2
    while idx < n and content[idx] != "\n":
        if content[idx] == "\\":
            idx += 2
        elif content[idx] == "'":
            return idx + 1
        else:
            idx += 1

    return None


def try_consume_char_or_string(content: str, idx: int) -> int | None:
    """Try to consume any Rust string or character literal beginning at `idx`."""
    raw_match = _match_raw_string_prefix(content, idx)
    if raw_match is not None:
        return _consume_raw_string(content, raw_match[0], raw_match[1])

    ch = content[idx]
    if ch == '"':
        return _consume_quoted_string(content, idx)

    if ch in {"b", "c"} and (idx == 0 or not _is_ident_char(content[idx - 1])):
        if idx + 1 < len(content) and content[idx + 1] == '"':
            return _consume_quoted_string(content, idx + 1)

        if ch == "b":
            return _try_consume_single_quoted_char(content, idx + 1)

    if ch == "'":
        return _try_consume_single_quoted_char(content, idx)

    return None


def mask_rust_source(content: str) -> tuple[str, dict[int, list[str]]]:
    """Blank out Rust comments and literals while collecting non-doc comments by 1-based line."""
    chars = list(content)
    comments_by_line: dict[int, list[str]] = {}
    line_no = 1
    idx = 0
    n = len(content)
    while idx < n:
        two = content[idx : idx + 2]
        if two == "//":
            end, body = consume_line_comment(content, idx)
            if body is not None and body != "":
                comments_by_line.setdefault(line_no, []).append(body)

            _mask_slice(chars, idx, end)
            idx = end
        elif two == "/*":
            end, chunks = consume_block_comment(content, idx)
            for offset, text in chunks:
                comments_by_line.setdefault(line_no + offset, []).append(text)

            line_no += content.count("\n", idx, end)
            _mask_slice(chars, idx, end)
            idx = end
        else:
            lit_end = try_consume_char_or_string(content, idx)
            if lit_end is not None:
                line_no += content.count("\n", idx, lit_end)
                _mask_slice(chars, idx, lit_end)
                idx = lit_end
            else:
                if content[idx] == "\n":
                    line_no += 1

                idx += 1

    return "".join(chars), comments_by_line


def _unescape_quoted_rust_body(body: str) -> str:
    """Decode standard Rust string escapes enough to measure non-whitespace words accurately."""
    out: list[str] = []
    idx = 0
    n = len(body)
    while idx < n:
        if body[idx] != "\\" or idx + 1 >= n:
            out.append(body[idx])
            idx += 1
            continue

        esc = body[idx + 1]
        if esc == "\n":
            idx += 2
            while idx < n and body[idx] in " \t\r\n":
                idx += 1
        else:
            out.append(_SIMPLE_ESCAPE_MAP.get(esc, esc))
            idx += 2

    return "".join(out)


def decode_rust_string_literal(raw_lit: str) -> str:
    """Extract the decoded text content of a raw or standard Rust string literal."""
    trimmed = raw_lit.strip()
    raw_match = _RAW_STRING_LITERAL_RE.match(trimmed)
    if raw_match is not None:
        return str(raw_match.group(2))

    quoted_match = _QUOTED_STRING_LITERAL_RE.match(trimmed)
    if quoted_match is not None:
        return _unescape_quoted_rust_body(str(quoted_match.group(1)))

    return ""
