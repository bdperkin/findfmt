"""AI-assisted gettext PO catalog translation engine with batching, validation, and resume."""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tools.i18n_prompts import (
    build_plural_prompt,
    build_system_prompt,
    get_plural_rule_spec,
    validate_cli_flags_preserved,
)
from tools.i18n_transport import (
    DEFAULT_API_URLS,
    DEFAULT_BATCH_SIZE,
    DEFAULT_MODELS,
    DEFAULT_TEMPERATURE,
    SUPPORTED_BACKENDS,
    TranslationConfig,
    TransportFn,
    _call_with_retry,
    _default_transport,
    _mock_transport,
    _post_json,
)
from tools.i18n_validation import (
    PoCatalogEntry,
    mask_placeholders,
    parse_po_catalog,
    unmask_placeholders,
    validate_message_pair,
)

__all__ = [
    "DEFAULT_API_URLS",
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_MODELS",
    "DEFAULT_TEMPERATURE",
    "SUPPORTED_BACKENDS",
    "TranslationConfig",
    "TranslationResult",
    "TransportFn",
    "_call_with_retry",
    "_default_transport",
    "_mock_transport",
    "_post_json",
    "translate_catalogs",
    "translate_po_file",
]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOMAIN = "findfmt"
DEFAULT_LOCALE_DIR = PROJECT_ROOT / "src" / "findfmt" / "locale"


@dataclass(frozen=True)
class TranslationResult:
    """Execution summary for a single PO catalog translation run."""

    locale: str
    po_path: Path
    total_entries: int
    untranslated_entries: int
    translated_entries: int
    batches_processed: int
    dry_run: bool


_InvokeFn = Callable[[str], str]


def escape_po_string(value: str) -> str:
    """Escape backslashes, double quotes, and tabs for a PO string literal."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t")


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
    attr_line = f'"X-Generator: findfmt-i18n ({backend}/{model})\\n"'
    lines = block.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith('"X-Generator:'):
            lines[idx] = attr_line
            return "\n".join(lines)

    lines.append(attr_line)
    return "\n".join(lines)


def update_block_msgstrs(block: str, msgstrs: tuple[str, ...], *, is_plural: bool) -> str:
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


def is_untranslated_block(block: str) -> PoCatalogEntry | None:
    """Return the parsed `PoCatalogEntry` if `block` is an active untranslated PO entry."""
    if not _is_candidate_active_block(block):
        return None

    entries = parse_po_catalog(block)
    if len(entries) != 1:
        return None

    entry = entries[0]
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
    errors = [
        *validate_message_pair(msgid, unmasked, msgid_plural=msgid_plural),
        *validate_cli_flags_preserved(msgid, unmasked),
    ]
    if errors:
        msg = f"Translation validation failed for {msgid!r}: {'; '.join(errors)}"
        raise ValueError(msg)

    return unmasked


def _translate_plural_entry(
    ent: PoCatalogEntry,
    locale: str,
    po_text: str,
    invoke: _InvokeFn,
) -> tuple[str, ...]:
    """Translate and validate a single `ngettext` plural entry across all target forms."""
    plural_src = ent.msgid_plural or ent.msgid
    spec = get_plural_rule_spec(locale, po_text=po_text)
    merged_map = {**mask_placeholders(ent.msgid)[1], **mask_placeholders(plural_src)[1]}
    prompt = build_plural_prompt(ent.msgid, plural_src, locale, po_text=po_text)
    forms = _extract_json_array(invoke(prompt))
    if len(forms) != spec.nplurals:
        msg = f"Expected {spec.nplurals} plural forms for {locale}, got {len(forms)}"
        raise ValueError(msg)

    return tuple(
        _validate_and_unmask(
            ent.msgid,
            form,
            {tok: val for tok, val in merged_map.items() if tok in form},
            msgid_plural=plural_src,
        )
        for form in forms
    )


def _translate_singular_batch(
    batch: list[tuple[int, PoCatalogEntry]],
    locale: str,
    invoke: _InvokeFn,
) -> list[tuple[int, tuple[str, ...]]]:
    """Translate and validate a batch of singular PO entries."""
    masked = [mask_placeholders(entry.msgid) for _, entry in batch]
    items = [(idx, m_text) for idx, (m_text, _) in enumerate(masked)]
    translations = _extract_json_array(invoke(build_batch_user_prompt(items, locale)))
    if len(translations) != len(batch):
        msg = f"Expected {len(batch)} batch translations, got {len(translations)}"
        raise ValueError(msg)

    return [
        (b_idx, (_validate_and_unmask(entry.msgid, raw_tr, tok_map),))
        for (b_idx, entry), raw_tr, (_, tok_map) in zip(batch, translations, masked, strict=True)
    ]


def _apply_chunk_translations(
    chunk: list[tuple[int, PoCatalogEntry]],
    blocks: list[str],
    locale: str,
    po_text: str,
    invoke: _InvokeFn,
) -> int:
    """Translate one mixed singular/plural chunk and update `blocks` in place."""
    singular = [(b_idx, ent) for b_idx, ent in chunk if ent.msgid_plural is None]
    plural = [(b_idx, ent) for b_idx, ent in chunk if ent.msgid_plural is not None]
    done = 0
    if singular:
        for b_idx, msgstrs in _translate_singular_batch(singular, locale, invoke):
            blocks[b_idx] = update_block_msgstrs(blocks[b_idx], msgstrs, is_plural=False)
            done += 1

    for b_idx, ent in plural:
        msgstrs = _translate_plural_entry(ent, locale, po_text, invoke)
        blocks[b_idx] = update_block_msgstrs(blocks[b_idx], msgstrs, is_plural=True)
        done += 1

    return done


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


def _select_transport(cfg: TranslationConfig, override: TransportFn | None) -> TransportFn:
    """Return the first configured transport callback or fall back to `_default_transport`."""
    if override is not None:
        return override

    return cfg.transport if cfg.transport is not None else _default_transport


def translate_po_file(
    po_path: Path,
    locale: str,
    config: TranslationConfig | None = None,
    *,
    transport: TransportFn | None = None,
    sanitize_fn: Callable[[Path], None] | None = None,
) -> TranslationResult:
    """Translate untranslated entries in po_path with batching, checkpointing, and sanitization."""
    cfg = config or TranslationConfig()
    active_transport = _select_transport(cfg, transport)
    active_sanitize = sanitize_fn if sanitize_fn is not None else cfg.sanitize_fn
    po_text = po_path.read_text(encoding="utf-8")
    total = len(parse_po_catalog(po_text))
    blocks = po_text.split("\n\n")
    pending = [
        (idx, entry) for idx, blk in enumerate(blocks) if (entry := is_untranslated_block(blk)) is not None
    ]
    untrans = len(pending)
    batch_size = max(1, cfg.batch_size)
    if cfg.dry_run or not pending:
        planned = math.ceil(untrans / batch_size) if pending else 0
        return TranslationResult(locale, po_path, total, untrans, 0, planned, dry_run=cfg.dry_run)

    sys_prompt = build_system_prompt(locale)
    model_name = cfg.resolved_model()
    done = 0
    batches = 0

    def _invoke(user_prompt: str) -> str:
        """Send one prompt through retry-wrapped transport using locale system instructions."""
        return _call_with_retry(active_transport, sys_prompt, user_prompt, cfg)

    for start in range(0, untrans, batch_size):
        chunk = pending[start : start + batch_size]
        done += _apply_chunk_translations(chunk, blocks, locale, po_text, _invoke)
        _write_checkpoint(po_path, blocks, cfg.backend, model_name, active_sanitize)
        batches += 1

    return TranslationResult(locale, po_path, total, untrans, done, batches, dry_run=False)


def _resolve_catalog_targets(
    locale: str | None,
    *,
    all_locales: bool,
    locale_dir: Path,
    domain: str,
) -> list[tuple[str, Path]] | None:
    """Resolve `(locale, po_path)` targets or report CLI validation errors to stderr."""
    if all_locales:
        targets = [(p.parent.parent.name, p) for p in sorted(locale_dir.glob(f"*/LC_MESSAGES/{domain}.po"))]
        if not targets:
            sys.stderr.write(f"Error: No PO catalogs found under {locale_dir}.\n")
            return None

        return targets

    if locale is not None and locale.strip():
        loc = locale.strip()
        po_path = locale_dir / loc / "LC_MESSAGES" / f"{domain}.po"
        if not po_path.is_file():
            sys.stderr.write(f"Error: Catalog {po_path} not found. Run 'init {loc}' first.\n")
            return None

        return [(loc, po_path)]

    sys.stderr.write("Error: Specify a <locale> (or --locale <locale>) or --all.\n")
    return None


def translate_catalogs(
    locale: str | None = None,
    *,
    all_locales: bool = False,
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
    config: TranslationConfig | None = None,
) -> int:
    """Translate one or all locale PO catalogs under `locale_dir`."""
    targets = _resolve_catalog_targets(locale, all_locales=all_locales, locale_dir=locale_dir, domain=domain)
    if targets is None:
        return 1

    cfg = config or TranslationConfig()
    try:
        for loc, po_path in targets:
            res = translate_po_file(po_path, loc, cfg)
            mode = "Dry-run" if res.dry_run else "Translated"
            sys.stdout.write(
                f"{mode} {loc} ({po_path}): {res.translated_entries}/{res.untranslated_entries} "
                f"untranslated entries across {res.batches_processed} batch(es).\n",
            )
    except (OSError, RuntimeError, TypeError, ValueError) as err:
        sys.stderr.write(f"Error translating catalog: {err}\n")
        return 1

    return 0
