"""Scanner for Rust `#[allow]`, `#[expect]`, `cfg_attr`, and `unsafe` constructs (#594)."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass

from tools.rust_lexer import (
    consume_block_comment,
    consume_line_comment,
    decode_rust_string_literal,
    mask_rust_source,
    try_consume_char_or_string,
)

MIN_JUSTIFICATION_WORDS = 2
_ATTR_OPEN_RE = re.compile(r"#\s*!?\s*\[")
_DIRECTIVE_HEAD_RE = re.compile(r"\s*(allow|expect)\s*\(", re.DOTALL)
_CFG_ATTR_HEAD_RE = re.compile(r"\s*cfg_attr\s*\(", re.DOTALL)
_MASKED_REASON_ARG_RE = re.compile(r"^\s*reason\s*=\s*$", re.DOTALL)
_UNSAFE_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_#])unsafe\b")
_SAFETY_PREFIX_RE = re.compile(r"^\s*safety\s*[:\-—;]*\s*", re.IGNORECASE)
_WHITESPACE_RUN_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class RustSuppressionCandidate:
    """Detected Rust `allow`/`expect` attribute or `unsafe` usage in a `.rs` file."""

    line: int
    directive: str
    justified: bool
    lints: tuple[str, ...] = ()


def word_count_justification(text: str) -> int:
    """Count meaningful justification words after stripping comment punctuation and `SAFETY:`."""
    cleaned = _SAFETY_PREFIX_RE.sub("", text.lstrip(" \t/-—:;*"))
    return len(cleaned.strip().split())


def _has_comment_justification(
    start_line: int,
    end_line: int,
    masked_lines: list[str],
    comments_by_line: dict[int, list[str]],
) -> bool:
    """Check inline comments on `start_line..end_line` or contiguous comment lines right above."""
    for ln in range(start_line, end_line + 1):
        joined = " ".join(comments_by_line.get(ln, ()))
        if word_count_justification(joined) >= MIN_JUSTIFICATION_WORDS:
            return True

    above_lines: list[str] = []
    prev = start_line - 1
    while prev >= 1 and masked_lines[prev - 1].strip() == "" and prev in comments_by_line:
        above_lines.append(" ".join(comments_by_line[prev]))
        prev -= 1

    above_lines.reverse()
    return word_count_justification(" ".join(above_lines)) >= MIN_JUSTIFICATION_WORDS


def _find_matching_bracket(masked: str, open_bracket_idx: int) -> int | None:
    """Locate the matching `]` for `[` at `open_bracket_idx` in masked Rust source."""
    depth = 1
    for idx in range(open_bracket_idx + 1, len(masked)):
        ch = masked[idx]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return idx

    return None


def _split_top_level_commas(
    masked_slice: str,
    base_offset: int,
) -> list[tuple[int, int]]:
    """Split `masked_slice` on top-level commas outside `()`, `[]`, and `{}`."""
    spans: list[tuple[int, int]] = []
    depth = 0
    seg_start = 0
    for idx, ch in enumerate(masked_slice):
        if ch in "([{":
            depth += 1
        elif ch in ")]}" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            if masked_slice[seg_start:idx].strip():
                spans.append((base_offset + seg_start, base_offset + idx))

            seg_start = idx + 1

    if masked_slice[seg_start:].strip():
        spans.append((base_offset + seg_start, base_offset + len(masked_slice)))

    return spans


def _inner_paren_bounds(
    masked: str,
    head_end: int,
    span_end: int,
) -> tuple[int, int] | None:
    """Return `(inner_start, close_paren)` when `masked[:span_end]` ends with `)`."""
    close_paren = masked.rfind(")", head_end, span_end)
    if close_paren == -1 or masked[close_paren + 1 : span_end].strip():
        return None

    return head_end, close_paren


def _extract_reason_literal(content: str, start: int, end: int) -> str:
    """Locate and return the first Rust string literal inside `content[start:end]`."""
    idx = start
    while idx < end:
        two = content[idx : idx + 2]
        if content[idx].isspace():
            idx += 1
        elif two == "//":
            idx, _ = consume_line_comment(content, idx)
        elif two == "/*":
            idx, _ = consume_block_comment(content, idx)
        else:
            lit_end = try_consume_char_or_string(content, idx)
            return content[idx : min(lit_end, end)] if lit_end is not None else ""

    return ""


def _parse_lint_item(
    content: str,
    masked: str,
    span: tuple[int, int],
) -> tuple[int, int, str, tuple[str, ...], int] | None:
    """Parse a single `allow(...)` or `expect(...)` meta-item span."""
    head = _DIRECTIVE_HEAD_RE.match(masked, span[0], span[1])
    if head is None:
        return None

    bounds = _inner_paren_bounds(masked, head.end(), span[1])
    if bounds is None:
        return None

    lints: list[str] = []
    reason_words = 0
    for arg_s, arg_e in _split_top_level_commas(
        masked[bounds[0] : bounds[1]],
        bounds[0],
    ):
        if _MASKED_REASON_ARG_RE.match(masked[arg_s:arg_e]) is not None:
            eq_pos = masked.find("=", arg_s, arg_e)
            raw_val = _extract_reason_literal(content, eq_pos + 1, arg_e)
            reason_words = max(
                reason_words,
                word_count_justification(decode_rust_string_literal(raw_val)),
            )
        else:
            lint_ident = "".join(masked[arg_s:arg_e].split())
            lints.append(lint_ident)

    compact = _WHITESPACE_RUN_RE.sub(" ", content[span[0] : span[1]]).strip()
    return span[0], span[1], compact, tuple(lints), reason_words


def _collect_meta_directives(
    content: str,
    masked: str,
    span: tuple[int, int],
) -> list[tuple[int, int, str, tuple[str, ...], int]]:
    """Collect `allow`/`expect` items directly or inside `cfg_attr(pred, ...)` meta lists."""
    direct = _parse_lint_item(content, masked, span)
    if direct is not None:
        return [direct]

    cfg_head = _CFG_ATTR_HEAD_RE.match(masked, span[0], span[1])
    if cfg_head is None:
        return []

    bounds = _inner_paren_bounds(masked, cfg_head.end(), span[1])
    if bounds is None:
        return []

    nested_args = _split_top_level_commas(masked[bounds[0] : bounds[1]], bounds[0])
    collected: list[tuple[int, int, str, tuple[str, ...], int]] = []
    for sub_span in nested_args[1:]:
        collected.extend(_collect_meta_directives(content, masked, sub_span))

    return collected


@dataclass(frozen=True)
class _RustScanContext:
    """Shared lexical buffers and line-offset metadata for scanning one Rust source file."""

    content: str
    masked: str
    masked_lines: list[str]
    comments_by_line: dict[int, list[str]]
    line_starts: list[int]


def _candidates_from_attr_block(
    ctx: _RustScanContext,
    bounds: tuple[int, int, int],
) -> list[RustSuppressionCandidate]:
    """Extract `RustSuppressionCandidate` entries from one `#[...]` or `#![...]` block."""
    attr_start, open_bracket, close_bracket = bounds
    attr_start_line = bisect_right(ctx.line_starts, attr_start)
    attr_end_line = bisect_right(ctx.line_starts, close_bracket)
    attr_comment_ok = _has_comment_justification(
        attr_start_line,
        attr_end_line,
        ctx.masked_lines,
        ctx.comments_by_line,
    )
    top_items = _split_top_level_commas(
        ctx.masked[open_bracket + 1 : close_bracket],
        open_bracket + 1,
    )
    is_direct = (
        len(top_items) == 1
        and _DIRECTIVE_HEAD_RE.match(ctx.masked, top_items[0][0], top_items[0][1]) is not None
    )
    full_attr_text = _WHITESPACE_RUN_RE.sub(
        " ",
        ctx.content[attr_start : close_bracket + 1],
    ).strip()
    found: list[RustSuppressionCandidate] = []
    for item_span in top_items:
        meta_items = _collect_meta_directives(ctx.content, ctx.masked, item_span)
        for s_pos, e_pos, item_text, lints, reason_words in meta_items:
            line_no = attr_start_line if is_direct else bisect_right(ctx.line_starts, s_pos)
            end_ln = attr_end_line if is_direct else bisect_right(ctx.line_starts, e_pos)
            directive = full_attr_text if is_direct else item_text
            comment_ok = attr_comment_ok or _has_comment_justification(
                line_no,
                end_ln,
                ctx.masked_lines,
                ctx.comments_by_line,
            )
            justified = reason_words >= MIN_JUSTIFICATION_WORDS or comment_ok
            found.append(RustSuppressionCandidate(line_no, directive, justified, lints))

    return found


def _find_attribute_candidates(ctx: _RustScanContext) -> list[RustSuppressionCandidate]:
    """Find `#[allow(...)]`, `#![allow(...)]`, `#[expect(...)]`, and `cfg_attr` lint attributes."""
    results: list[RustSuppressionCandidate] = []
    search_pos = 0
    while (attr_match := _ATTR_OPEN_RE.search(ctx.masked, search_pos)) is not None:
        open_bracket = attr_match.end() - 1
        close_bracket = _find_matching_bracket(ctx.masked, open_bracket)
        if close_bracket is None:
            break

        bounds = (attr_match.start(), open_bracket, close_bracket)
        results.extend(_candidates_from_attr_block(ctx, bounds))
        search_pos = close_bracket + 1

    return results


def _find_unsafe_candidates(ctx: _RustScanContext) -> list[RustSuppressionCandidate]:
    """Find `unsafe` blocks, functions, traits, impls, and attributes in masked Rust source."""
    results: list[RustSuppressionCandidate] = []
    for match in _UNSAFE_TOKEN_RE.finditer(ctx.masked):
        line_no = bisect_right(ctx.line_starts, match.start())
        justified = _has_comment_justification(
            line_no,
            line_no,
            ctx.masked_lines,
            ctx.comments_by_line,
        )
        results.append(RustSuppressionCandidate(line_no, "unsafe", justified))

    return results


def scan_rust_suppressions(content: str) -> list[RustSuppressionCandidate]:
    """Scan Rust source text for lint-suppression attributes and `unsafe` usages."""
    masked, comments_by_line = mask_rust_source(content)
    ctx = _RustScanContext(
        content=content,
        masked=masked,
        masked_lines=masked.split("\n"),
        comments_by_line=comments_by_line,
        line_starts=[0, *(idx + 1 for idx, ch in enumerate(content) if ch == "\n")],
    )
    candidates = [*_find_attribute_candidates(ctx), *_find_unsafe_candidates(ctx)]
    return sorted(candidates, key=lambda item: (item.line, item.directive))
