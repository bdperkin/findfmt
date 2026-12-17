"""PO block formatting, JSON extraction, validation, and checkpoint helpers for `tools/i18n_translate.py`."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tools.i18n_validation import (
    PoCatalogEntry,
    parse_po_catalog,
    unmask_placeholders,
    validate_message_pair,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = [
    "_extract_json_array",
    "_is_candidate_active_block",
    "_validate_and_unmask",
    "_write_checkpoint",
    "apply_header_attribution",
    "build_batch_user_prompt",
    "escape_po_string",
    "format_po_msgstr",
    "is_untranslated_block",
    "update_block_msgstrs",
]
_ASCII_SPACE = 0x20
_ASCII_DEL = 0x7F
_C1_END = 0x9F


def escape_po_string(value: str) -> str:
    """Escape backslashes, double quotes, tabs, and carriage returns for a PO string literal."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\r", "\\r")


def _sanitize_header_token(value: str) -> str:
    """Strip C0/C1 control characters and PO-escape a header attribution token."""
    cleaned = "".join(
        ch for ch in value if ord(ch) >= _ASCII_SPACE and not (_ASCII_DEL <= ord(ch) <= _C1_END)
    )
    return escape_po_string(cleaned)


def format_po_msgstr(key: str, value: str) -> list[str]:
    """Format a `msgstr` or `msgstr[i]` assignment as one or more PO lines."""
    if "\n" not in value:
        return [f'{key} "{escape_po_string(value)}"']

    parts = value.split("\n")
    lines = [f'{key} ""']
    for idx, part in enumerate(parts):
        if idx < len(parts) - 1:
            lines.append(f'"{escape_po_string(part)}\\n"')
        elif part:
            lines.append(f'"{escape_po_string(part)}"')

    return lines


def apply_header_attribution(block: str, backend: str, model: str) -> str:
    """Record `X-Generator` AI model attribution in the PO header block."""
    safe_backend = _sanitize_header_token(backend)
    safe_model = _sanitize_header_token(model)
    attr_line = f'"X-Generator: findfmt-i18n ({safe_backend}/{safe_model})\\n"'
    lines = block.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith('"X-Generator:'):
            lines[idx] = attr_line
            return "\n".join(lines)

    lines.append(attr_line)
    return "\n".join(lines)


def update_block_msgstrs(
    block: str,
    msgstrs: tuple[str, ...],
    *,
    is_plural: bool,
) -> str:
    """Replace the `msgstr` section of a PO entry block while preserving comments and `msgid`."""
    lines = block.splitlines()
    idx0 = next(
        (i for i, ln in enumerate(lines) if ln.startswith(("msgstr ", "msgstr["))),
        len(lines),
    )
    if not is_plural:
        tail = format_po_msgstr("msgstr", msgstrs[0] if msgstrs else "")
    else:
        tail = [ln for i, txt in enumerate(msgstrs) for ln in format_po_msgstr(f"msgstr[{i}]", txt)]

    return "\n".join([*lines[:idx0], *tail])


def _is_candidate_active_block(block: str) -> bool:
    """Return True if `block` is non-empty, non-obsolete, and not marked fuzzy."""
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines:
        return False

    return all(not (ln.startswith("#~") or (ln.startswith("#,") and "fuzzy" in ln)) for ln in lines)


def is_untranslated_block(
    block: str,
    *,
    expected_nplurals: int | None = None,
) -> PoCatalogEntry | None:
    """Return the parsed `PoCatalogEntry` if `block` is an active untranslated PO entry."""
    if not _is_candidate_active_block(block):
        return None

    entries = parse_po_catalog(block)
    if len(entries) != 1:
        return None

    entry = entries[0]
    if (
        entry.msgid_plural is not None
        and expected_nplurals is not None
        and entry.msgstr_indices != tuple(range(expected_nplurals))
    ):
        return entry

    return entry if not entry.msgstrs or any(s == "" for s in entry.msgstrs) else None


def build_batch_user_prompt(items: list[tuple[int, str]], locale: str) -> str:
    """Build a JSON batch prompt for translating masked singular `msgid` strings."""
    payload = [{"id": idx, "source": text} for idx, text in items]
    return (
        f"Translate the following {len(items)} CLI message(s) into locale '{locale}'.\n"
        "Preserve every `__PH_N__` token and CLI flag (`--option`, `-x`) verbatim.\n"
        f"Input JSON array:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
        f"Respond with a JSON array of exactly {len(items)} translated strings in the same order."
    )


def _extract_json_array(raw_text: str) -> list[str]:
    """Extract and parse a JSON array of strings from an LLM response."""
    start = raw_text.find("[")
    end = raw_text.rfind("]")
    candidate = raw_text[start : end + 1] if 0 <= start < end else raw_text.strip()
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as err:
        msg = f"Model response is not valid JSON array: {err}"
        raise ValueError(msg) from err

    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        msg = "Model response JSON must be a list of strings"
        raise ValueError(msg)

    return [str(item) for item in parsed]


def _validate_and_unmask(
    msgid: str,
    raw_tr: str,
    token_map: dict[str, str],
    *,
    msgid_plural: str | None = None,
) -> str:
    """Unmask placeholders and validate format specifiers, Rich tags, and CLI flags."""
    unmasked = unmask_placeholders(raw_tr, token_map)
    errors = validate_message_pair(msgid, unmasked, msgid_plural=msgid_plural)
    if errors:
        msg = f"Translation validation failed for {msgid!r}: {'; '.join(errors)}"
        raise ValueError(msg)

    return unmasked


def _write_checkpoint(
    po_path: Path,
    blocks: list[str],
    backend: str,
    model_name: str,
    sanitize_fn: Callable[[Path], None] | None,
) -> None:
    """Update header attribution, flush PO blocks to disk, and run location sanitization."""
    if blocks and 'msgid ""' in blocks[0]:
        blocks[0] = apply_header_attribution(blocks[0], backend, model_name)

    po_path.write_text("\n\n".join(blocks), encoding="utf-8")
    if sanitize_fn is not None:
        sanitize_fn(po_path)
