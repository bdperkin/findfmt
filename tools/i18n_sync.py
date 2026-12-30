"""Catalog drift/completeness verification and automated AI translation sync pipeline."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from tools.i18n_prompts import get_plural_rule_spec
from tools.i18n_sync_checks import (
    _extract_call_entry,
    _extract_call_msgid,
    check_pot_and_po_sync,
    check_relative_po_locations,
    discover_locales,
    find_fuzzy_entries,
    find_obsolete_entries,
)
from tools.i18n_sync_checks import (
    scan_source_entries as _scan_source_entries,
)
from tools.i18n_translate import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_TEMPERATURE,
    SUPPORTED_BACKENDS,
    TranslationConfig,
    is_untranslated_block,
    translate_catalogs,
    update_block_msgstrs,
)
from tools.i18n_validation import parse_po_catalog, validate_catalogs

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Sequence

__all__ = [
    "COMPLETE_LOCALES",
    "_extract_call_entry",
    "_extract_call_msgid",
    "add_translation_cli_args",
    "check_catalog_completeness",
    "check_relative_po_locations",
    "discover_locales",
    "find_fuzzy_entries",
    "find_obsolete_entries",
    "populate_english_identity",
    "scan_source_entries",
    "scan_source_msgids",
    "sync_pending_locales",
    "validate_and_check_catalogs",
]
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOMAIN = "findfmt"
DEFAULT_SOURCE_DIR = PROJECT_ROOT / "src" / "findfmt"
DEFAULT_LOCALE_DIR = PROJECT_ROOT / "src" / "findfmt" / "locale"
COMPLETE_LOCALES: tuple[str, ...] = (
    "ar",
    "bn",
    "de",
    "en",
    "en_GB",
    "es",
    "fr",
    "hi",
    "id",
    "it",
    "ja",
    "ko",
    "nl",
    "pa",
    "pl",
    "pt",
    "pt_BR",
    "ru",
    "sv",
    "tr",
    "ur",
    "vi",
    "zh_CN",
    "zh_TW",
)


def scan_source_entries(source_dir: Path = DEFAULT_SOURCE_DIR) -> set[tuple[str, str | None]]:
    """Scan Python source files under `source_dir` for `(msgid, msgid_plural)` message entries."""
    return _scan_source_entries(source_dir)


def scan_source_msgids(source_dir: Path = DEFAULT_SOURCE_DIR) -> set[str]:
    """Scan Python source files under `source_dir` for `_()`, `N_()`, and `ngettext()` msgids."""
    return {msgid for msgid, _plural in _scan_source_entries(source_dir)}


def _check_locale_entries(po_path: Path, loc: str) -> list[str]:
    """Verify 100% non-fuzzy, non-obsolete translation completeness for one locale PO file."""
    po_text = po_path.read_text(encoding="utf-8")
    spec = get_plural_rule_spec(loc, po_text=po_text)
    errors: list[str] = []
    for entry in parse_po_catalog(po_text):
        incomplete_plural = entry.msgid_plural is not None and entry.msgstr_indices != tuple(
            range(spec.nplurals),
        )
        if not entry.msgstrs or any(s == "" for s in entry.msgstrs) or incomplete_plural:
            errors.append(
                f"{po_path}:{entry.line_number}: untranslated entry {entry.msgid!r} "
                f"in completed locale '{loc}' (run 'uv run python -m tools.i18n sync')",
            )

    for line_no, msgid in find_fuzzy_entries(po_text):
        errors.append(
            f"{po_path}:{line_no}: fuzzy entry {msgid!r} in completed locale '{loc}'",
        )

    for line_no, msgid in find_obsolete_entries(po_text):
        errors.append(
            f"{po_path}:{line_no}: obsolete entry {msgid!r} in completed locale '{loc}'",
        )

    return errors


def check_catalog_completeness(
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
    *,
    source_dir: Path | None = None,
    complete_locales: Sequence[str] | None = None,
) -> list[str]:
    """Verify POT/PO synchronization and 100% non-fuzzy, non-obsolete catalog coverage."""
    active_source = (
        source_dir
        if source_dir is not None
        else (DEFAULT_SOURCE_DIR if locale_dir.resolve() == DEFAULT_LOCALE_DIR.resolve() else None)
    )
    errors = check_pot_and_po_sync(locale_dir, domain, active_source)
    target_locales = (
        discover_locales(locale_dir, domain) if complete_locales is None else tuple(complete_locales)
    )
    for loc in target_locales:
        po_path = locale_dir / loc / "LC_MESSAGES" / f"{domain}.po"
        if po_path.is_file():
            errors.extend(_check_locale_entries(po_path, loc))

    return errors


def validate_and_check_catalogs(
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
    *,
    source_dir: Path | None = None,
    complete_locales: Sequence[str] | None = None,
) -> int:
    """Validate headers, placeholders, markup, and catalog completeness for `locale_dir`."""
    code = validate_catalogs(locale_dir, domain)
    completeness_errors = check_catalog_completeness(
        locale_dir,
        domain,
        source_dir=source_dir,
        complete_locales=complete_locales,
    )
    if completeness_errors:
        for err in completeness_errors:
            sys.stderr.write(f"Validation error: {err}\n")

        return 1

    return code


def populate_english_identity(
    po_path: Path,
    sanitize_fn: Callable[[Path], None] | None = None,
) -> int:
    """Populate untranslated entries in the canonical `en` catalog with identity `msgid` strings."""
    if not po_path.is_file():
        return 0

    raw = po_path.read_text(encoding="utf-8")
    trailing_nl = "\n" if raw.endswith("\n") else ""
    blocks = raw.rstrip("\n").split("\n\n")
    updated = 0
    for idx, blk in enumerate(blocks):
        entry = is_untranslated_block(blk, expected_nplurals=2)
        if entry is None:
            continue

        is_pl = entry.msgid_plural is not None
        msgstrs = (entry.msgid, entry.msgid_plural or entry.msgid) if is_pl else (entry.msgid,)
        blocks[idx] = update_block_msgstrs(blk, msgstrs, is_plural=is_pl)
        updated += 1

    if updated > 0:
        po_path.write_text("\n\n".join(blocks) + trailing_nl, encoding="utf-8")
        if sanitize_fn is not None:
            sanitize_fn(po_path)

    return updated


def add_translation_cli_args(parser: argparse.ArgumentParser) -> None:
    """Attach shared AI translation flags (`--all`, `--backend`, `--model`, etc.) to `parser`."""
    parser.add_argument(
        "--all",
        dest="all_locales",
        action="store_true",
        help="All locales.",
    )
    parser.add_argument(
        "--backend",
        choices=SUPPORTED_BACKENDS,
        default="openai",
        help="Backend.",
    )
    parser.add_argument("--model", default=None, help="Optional LLM model override.")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="Batch size.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=DEFAULT_TEMPERATURE,
        help="Temp.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview without modifying files.",
    )


def _resolve_sync_locales(
    locale_dir: Path,
    domain: str,
    *,
    all_locales: bool,
    complete_locales: Sequence[str] | None,
) -> list[str]:
    """Return non-English target locale codes to inspect during pending sync."""
    if all_locales or complete_locales is None:
        return [loc for loc in discover_locales(locale_dir, domain) if loc != "en"]

    return [loc for loc in complete_locales if loc != "en"]


def _catalog_has_untranslated(po_path: Path, loc: str) -> bool:
    """Return True if `po_path` contains at least one active untranslated entry."""
    po_text = po_path.read_text(encoding="utf-8")
    spec = get_plural_rule_spec(loc, po_text=po_text)
    for blk in po_text.split("\n\n"):
        if is_untranslated_block(blk, expected_nplurals=spec.nplurals) is not None:
            return True

    return False


def sync_pending_locales(
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
    *,
    all_locales: bool = False,
    complete_locales: Sequence[str] | None = None,
    config: TranslationConfig | None = None,
) -> int:
    """Fill `en` identity strings and AI-translate pending entries in target locales."""
    cfg = config or TranslationConfig()
    if not cfg.dry_run:
        en_po = locale_dir / "en" / "LC_MESSAGES" / f"{domain}.po"
        populate_english_identity(en_po, sanitize_fn=cfg.sanitize_fn)

    target_locales = _resolve_sync_locales(
        locale_dir,
        domain,
        all_locales=all_locales,
        complete_locales=complete_locales,
    )
    for loc in target_locales:
        po_path = locale_dir / loc / "LC_MESSAGES" / f"{domain}.po"
        if po_path.is_file() and _catalog_has_untranslated(po_path, loc):
            tr_code = translate_catalogs(
                loc,
                locale_dir=locale_dir,
                domain=domain,
                config=cfg,
            )
            if tr_code != 0:
                return tr_code

    return 0
