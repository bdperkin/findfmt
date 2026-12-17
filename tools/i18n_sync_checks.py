"""AST source scanning, fuzzy/obsolete detection, and bidirectional POT/PO sync checks."""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING

from tools.i18n_po_parser import _unescape_po_str, parse_po_catalog

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "_extract_call_entry",
    "_extract_call_msgid",
    "check_pot_and_po_sync",
    "check_relative_po_locations",
    "discover_locales",
    "find_fuzzy_entries",
    "find_obsolete_entries",
    "scan_source_entries",
    "scan_source_msgids",
]
_NGETTEXT_MIN_ARGS = 2
_ABS_PATH_PREFIX_RE = re.compile(r"^(/|\\\\|[A-Za-z]:[\\/])")
_GETTEXT_ISOLATED_REF_RE = re.compile(r"\u2068([^\u2069]*)\u2069(?::\d+)?")


def _extract_call_entry(node: ast.Call) -> tuple[str, str | None] | None:
    """Return `(msgid, msgid_plural)` literal tuple from `_()`, `N_()`, or `ngettext()` AST calls."""
    if not isinstance(node.func, ast.Name) or not node.args:
        return None

    first_arg = node.args[0]
    if not isinstance(first_arg, ast.Constant) or not isinstance(first_arg.value, str):
        return None

    if node.func.id in {"_", "N_"}:
        return first_arg.value, None

    if node.func.id == "ngettext" and len(node.args) >= _NGETTEXT_MIN_ARGS:
        second_arg = node.args[1]
        plural_val = (
            second_arg.value
            if isinstance(second_arg, ast.Constant) and isinstance(second_arg.value, str)
            else None
        )
        return first_arg.value, plural_val

    return None


def _extract_call_msgid(node: ast.Call) -> str | None:
    """Return the singular `msgid` string literal from `_()`, `N_()`, or `ngettext()` AST calls."""
    entry = _extract_call_entry(node)
    return entry[0] if entry is not None else None


def scan_source_entries(source_dir: Path) -> set[tuple[str, str | None]]:
    """Scan Python source files under `source_dir` for `(msgid, msgid_plural)` message entries."""
    entries: set[tuple[str, str | None]] = set()
    for py_path in sorted(source_dir.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                extracted = _extract_call_entry(node)
                if extracted is not None and extracted[0] != "":
                    entries.add(extracted)

    return entries


def scan_source_msgids(source_dir: Path) -> set[str]:
    """Scan Python source files under `source_dir` for `_()`, `N_()`, and `ngettext()` msgids."""
    return {msgid for msgid, _plural in scan_source_entries(source_dir)}


def _is_fuzzy_active_block(lines: list[str]) -> bool:
    """Return True if a PO block's stripped lines represent an active `#, fuzzy` entry."""
    stripped = [ln.strip() for ln in lines if ln.strip()]
    if not stripped or any(ln.startswith("#~") for ln in stripped):
        return False

    return any(
        ln.startswith("#,") and "fuzzy" in {tok.strip() for tok in ln[2:].split(",")} for ln in stripped
    )


def find_fuzzy_entries(po_text: str) -> list[tuple[int, str]]:
    """Return file-level `(line_number, msgid)` for active PO blocks carrying a `#, fuzzy` flag."""
    fuzzy: list[tuple[int, str]] = []
    block_start = 1
    for block in po_text.split("\n\n"):
        lines = block.splitlines()
        if _is_fuzzy_active_block(lines):
            fuzzy.extend(
                (block_start + entry.line_number - 1, entry.msgid) for entry in parse_po_catalog(block)
            )

        block_start += len(lines) + 1

    return fuzzy


def find_obsolete_entries(po_text: str) -> list[tuple[int, str]]:
    """Return file-level `(line_number, msgid)` for obsolete `#~ msgid` blocks in `po_text`."""
    obsolete: list[tuple[int, str]] = []
    active_line: int | None = None
    active_msgid: str = ""
    for line_no, raw_line in enumerate(po_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith("#~ msgid "):
            if active_line is not None:
                obsolete.append((active_line, active_msgid))

            active_line = line_no
            active_msgid = _unescape_po_str(stripped[9:])
        elif active_line is not None and stripped.startswith('#~ "'):
            active_msgid += _unescape_po_str(stripped[3:])
        elif active_line is not None:
            obsolete.append((active_line, active_msgid))
            active_line = None

    if active_line is not None:
        obsolete.append((active_line, active_msgid))

    return obsolete


def _has_absolute_po_location(raw_line: str) -> bool:
    """Return True if a `#:` PO location comment contains an absolute path reference."""
    if not raw_line.startswith("#:"):
        return False

    body = raw_line[2:].strip()
    if not body:
        return False

    isolated_paths = _GETTEXT_ISOLATED_REF_RE.findall(body)
    remaining = _GETTEXT_ISOLATED_REF_RE.sub(" ", body)
    plain_tokens = [tok.lstrip("\u2068").rstrip("\u2069") for tok in remaining.split()]
    return any(_ABS_PATH_PREFIX_RE.match(ref) is not None for ref in [*isolated_paths, *plain_tokens])


def check_relative_po_locations(catalog_path: Path) -> list[str]:
    """Check that `#:` source location comments in a `.po`/`.pot` catalog contain no absolute paths."""
    if not catalog_path.is_file():
        return []

    return [
        f"{catalog_path}:{line_no}: absolute location path in comment: {raw_line.strip()}"
        for line_no, raw_line in enumerate(
            catalog_path.read_text(encoding="utf-8").splitlines(),
            start=1,
        )
        if _has_absolute_po_location(raw_line)
    ]


def _collect_location_errors(locale_dir: Path) -> list[str]:
    """Collect absolute-path location errors across all POT and PO files under `locale_dir`."""
    errors: list[str] = []
    for cat_path in sorted(locale_dir.rglob("*.pot")) + sorted(locale_dir.rglob("*.po")):
        errors.extend(check_relative_po_locations(cat_path))

    return errors


def discover_locales(locale_dir: Path, domain: str) -> tuple[str, ...]:
    """Auto-discover sorted locale directory codes containing `LC_MESSAGES/{domain}.po`."""
    return tuple(p.parent.parent.name for p in sorted(locale_dir.glob(f"*/LC_MESSAGES/{domain}.po")))


def _format_entry_label(entry: tuple[str, str | None]) -> str:
    """Render a `(msgid, msgid_plural)` pair concisely for drift diagnostics."""
    msgid, plural = entry
    return f"{msgid!r} (plural={plural!r})" if plural is not None else repr(msgid)


def _sorted_entry_diff(
    left: set[tuple[str, str | None]],
    right: set[tuple[str, str | None]],
) -> list[tuple[str, str | None]]:
    """Return entries present in `left` but missing from `right` in deterministic order."""
    return sorted(left - right, key=lambda item: (item[0], item[1] or ""))


def _load_catalog_entries(path: Path) -> set[tuple[str, str | None]]:
    """Load `(msgid, msgid_plural)` pairs from a `.pot` or `.po` catalog file."""
    return {(e.msgid, e.msgid_plural) for e in parse_po_catalog(path.read_text(encoding="utf-8"))}


def check_pot_and_po_sync(
    locale_dir: Path,
    domain: str,
    source_dir: Path | None,
) -> list[str]:
    """Check bidirectional `source <-> POT <-> PO` entry/plural sync and relative locations."""
    errors = _collect_location_errors(locale_dir)
    pot_path = locale_dir / f"{domain}.pot"
    if not pot_path.is_file():
        return errors

    pot_entries = _load_catalog_entries(pot_path)
    if source_dir is not None and source_dir.is_dir():
        src_entries = scan_source_entries(source_dir)
        errors.extend(
            f"{pot_path}: missing source string {_format_entry_label(entry)} "
            "(run 'uv run python -m tools.i18n extract')"
            for entry in _sorted_entry_diff(src_entries, pot_entries)
        )
        errors.extend(
            f"{pot_path}: stale POT entry {_format_entry_label(entry)} not found in source "
            "(run 'uv run python -m tools.i18n extract')"
            for entry in _sorted_entry_diff(pot_entries, src_entries)
        )

    for po_path in sorted(locale_dir.glob(f"*/LC_MESSAGES/{domain}.po")):
        po_entries = _load_catalog_entries(po_path)
        errors.extend(
            f"{po_path}: missing POT entry {_format_entry_label(entry)} "
            "(run 'uv run python -m tools.i18n update')"
            for entry in _sorted_entry_diff(pot_entries, po_entries)
        )
        errors.extend(
            f"{po_path}: stale PO entry {_format_entry_label(entry)} not in POT "
            "(run 'uv run python -m tools.i18n update')"
            for entry in _sorted_entry_diff(po_entries, pot_entries)
        )

    return errors
