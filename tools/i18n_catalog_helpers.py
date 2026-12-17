"""Pure-Python catalog initialization, location sanitization, version, and pruning helpers."""

from __future__ import annotations

import importlib.metadata
import re
import tomllib
from pathlib import Path

from tools.i18n_prompts import get_plural_rule_spec

__all__ = [
    "PROJECT_ROOT",
    "init_po_pure_python",
    "prune_untranslated_obsolete",
    "resolve_package_version",
    "sanitize_po_locations",
]
PROJECT_ROOT = Path(__file__).resolve().parent.parent
_EMPTY_MSGSTR = re.compile(r'#~ msgstr(?:\[\d+\])? ""')
_ABS_SRC_RE = re.compile(
    r"(^#: |\s|\u2068)(?:[A-Za-z]:[\\/]|\\\\[^\\/\s]+[\\/][^\\/\s]+[\\/]|/)"
    r"[^\s:\u2069]*?[\\/](src[\\/][^\s:\u2069]+(?::\d+)?)",
)
_ISOLATED_ABS_SRC_RE = re.compile(
    r"\u2068(?:[A-Za-z]:[\\/]|\\\\[^\\/\u2069]+[\\/][^\\/\u2069]+[\\/]|/)"
    r"[^\u2069]*?[\\/](src[\\/][^\u2069]+)\u2069(:\d+)?",
)
_MSGSTR_INDEX_LINE_RE = re.compile(r"^msgstr\[\d+\]\s+")


def resolve_package_version(project_root: Path = PROJECT_ROOT) -> str:
    """Resolve current `findfmt` package version dynamically from metadata or `pyproject.toml`."""
    try:
        return importlib.metadata.version("findfmt")
    except importlib.metadata.PackageNotFoundError:
        pass

    pyproject = project_root / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        fallback: object = data.get("tool", {}).get("hatch", {}).get("version", {}).get("fallback-version")
        if isinstance(fallback, str) and fallback.strip():
            return str(fallback.strip())

    return "0.0.0"


def _normalize_isolated_match(match: re.Match[str]) -> str:
    r"""Normalize a Unicode-isolated `\u2068...\u2069` absolute location reference."""
    rel = match.group(1).replace("\\", "/")
    line_suffix = match.group(2) or ""
    if " " in rel:
        return f"\u2068{rel}\u2069{line_suffix}"

    return f"{rel}{line_suffix}"


def _normalize_plain_match(match: re.Match[str]) -> str:
    """Normalize a standard or UNC absolute source path reference to POSIX relative form."""
    prefix = str(match.group(1))
    rel = str(match.group(2)).replace("\\", "/")
    return f"{prefix}{rel}"


def sanitize_po_locations(file_path: Path, root: Path = PROJECT_ROOT) -> None:
    """Ensure `#:` file location comments in a PO/POT file use POSIX relative paths."""
    if not file_path.is_file():
        return

    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)
    modified = False
    new_lines: list[str] = []
    res_root = str(root.resolve()).rstrip("/")
    plain_root = str(root).rstrip("/")
    prefixes = list(
        dict.fromkeys(
            [
                f"{res_root}/",
                f"{plain_root}/",
                f"{res_root.replace('/', chr(92))}\\",
                f"{plain_root.replace('/', chr(92))}\\",
            ],
        ),
    )
    for line in lines:
        if line.startswith("#:"):
            new_line = line
            for prefix in prefixes:
                if prefix in new_line:
                    new_line = new_line.replace(prefix, "")

            new_line = _ISOLATED_ABS_SRC_RE.sub(_normalize_isolated_match, new_line)
            new_line = _ABS_SRC_RE.sub(_normalize_plain_match, new_line)
            if new_line != line:
                modified = True

            new_lines.append(new_line)
        else:
            new_lines.append(line)

    if modified:
        file_path.write_text("".join(new_lines), encoding="utf-8")


def _strip_fuzzy_flag_line(line: str) -> str | None:
    """Remove `fuzzy` from a `#,` flag line, returning None when no flags remain."""
    flags = [tok.strip() for tok in line[2:].split(",") if tok.strip() != "fuzzy"]
    return f"#, {', '.join(flags)}" if flags else None


def _update_header_block(header_block: str, locale: str, nplurals: int, plural_expr: str) -> str:
    """Strip fuzzy header flag and populate UTF-8 `Content-Type`, `Language`, and `Plural-Forms`."""
    lines: list[str] = []
    has_language = False
    has_plural_forms = False
    for line in header_block.splitlines():
        stripped = line.strip()
        if stripped.startswith("#,"):
            cleaned = _strip_fuzzy_flag_line(stripped)
            if cleaned is not None:
                lines.append(cleaned)

            continue

        if stripped.startswith('"Content-Type:'):
            lines.append('"Content-Type: text/plain; charset=UTF-8\\n"')
        elif stripped.startswith('"Language:'):
            lines.append(f'"Language: {locale}\\n"')
            has_language = True
        elif stripped.startswith('"Plural-Forms:'):
            lines.append(f'"Plural-Forms: nplurals={nplurals}; plural={plural_expr};\\n"')
            has_plural_forms = True
        else:
            lines.append(line)

    if not has_language:
        lines.append(f'"Language: {locale}\\n"')

    if not has_plural_forms:
        lines.append(f'"Plural-Forms: nplurals={nplurals}; plural={plural_expr};\\n"')

    return "\n".join(lines)


def _rewrite_plural_slots(block: str, nplurals: int) -> str:
    """Rewrite a plural POT/PO entry block to have exact `msgstr[0..nplurals-1]` slots."""
    lines = block.splitlines()
    if not any(ln.strip().startswith("msgid_plural ") for ln in lines):
        return block

    kept = [
        ln
        for ln in lines
        if not ln.strip().startswith("msgstr ") and _MSGSTR_INDEX_LINE_RE.match(ln.strip()) is None
    ]
    kept.extend(f'msgstr[{idx}] ""' for idx in range(nplurals))
    return "\n".join(kept)


def init_po_pure_python(locale: str, pot_file: Path, target_po: Path) -> None:
    """Initialize a valid target locale PO catalog from a POT template in pure Python."""
    spec = get_plural_rule_spec(locale)
    raw = pot_file.read_text(encoding="utf-8")
    trailing_nl = "\n" if raw.endswith("\n") else ""
    blocks = raw.rstrip("\n").split("\n\n")
    updated_blocks: list[str] = []
    for idx, block in enumerate(blocks):
        if idx == 0 and 'msgid ""' in block:
            updated_blocks.append(
                _update_header_block(block, locale, spec.nplurals, spec.plural_expr),
            )
        else:
            updated_blocks.append(_rewrite_plural_slots(block, spec.nplurals))

    target_po.parent.mkdir(parents=True, exist_ok=True)
    target_po.write_text("\n\n".join(updated_blocks) + trailing_nl, encoding="utf-8")
    sanitize_po_locations(target_po, root=PROJECT_ROOT)


def _is_empty_obsolete_block(block: str) -> bool:
    """Return True if a PO block consists solely of obsolete comments with empty `msgstr`."""
    lines = block.strip("\n").splitlines()
    first = next((i for i, line in enumerate(lines) if line.startswith("#~ msgstr")), None)
    empty = first is not None and all(_EMPTY_MSGSTR.fullmatch(ln) for ln in lines[first:])
    return empty and all(line.startswith("#") for line in lines)


def prune_untranslated_obsolete(po_path: Path) -> int:
    """Drop obsolete ``#~`` entries without a translation; translated ones are kept."""
    raw = po_path.read_text(encoding="utf-8")
    trailing_nl = "\n" if raw.endswith("\n") else ""
    blocks = raw.rstrip("\n").split("\n\n") if raw.strip() else []
    kept = [block for block in blocks if not _is_empty_obsolete_block(block)]
    output = ("\n\n".join(kept) + trailing_nl) if kept else ""
    po_path.write_text(output, encoding="utf-8")
    return len(blocks) - len(kept)
