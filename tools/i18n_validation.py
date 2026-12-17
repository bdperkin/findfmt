"""Placeholder and markup validation and masking utilities for gettext PO catalogs."""

from __future__ import annotations

import re
import string
import sys
from collections import Counter
from typing import TYPE_CHECKING

from rich.errors import StyleSyntaxError
from rich.style import Style
from tools.i18n_po_checks import (
    TrialFormatArg,
    are_rich_tags_balanced,
    validate_bidi_controls,
    validate_cli_flags_preserved,
    validate_plural_arity,
    validate_po_headers,
)
from tools.i18n_po_parser import (
    PoCatalogEntry,
    _unescape_po_str,
    parse_po_catalog,
    parse_po_header,
)

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "PoCatalogEntry",
    "_unescape_po_str",
    "extract_brace_placeholders",
    "extract_printf_placeholders",
    "extract_rich_tags",
    "mask_placeholders",
    "mask_plural_placeholders",
    "parse_po_catalog",
    "parse_po_header",
    "unmask_placeholders",
    "validate_catalogs",
    "validate_message_pair",
    "validate_po_file",
]
_FORMATTER = string.Formatter()
_PRINTF_SPEC_PATTERN = (
    r"%%|%(?:\([a-zA-Z_]\w*\))?[#0 +\-]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diouxXeEfFgGcrsab]"
)
_RICH_STYLE_WORDS = r"bold|dim|italic|underline|blink|reverse|strike|red|green|yellow|blue|magenta|cyan|white"
_RICH_TAG_PATTERN = rf"\[(?:/[a-z_ ]*|(?=(?:{_RICH_STYLE_WORDS})\b)[a-z_ ]+)\]"
_ASCII_SPACE = 0x20
_ASCII_DEL = 0x7F
_C1_END = 0x9F
_BRACKET_CANDIDATE_RE = re.compile(r"\[([^\[\]]+)\]")
_RICH_LINK_RE = re.compile(r"(?i)(?:^|\s)link(?:=|\s)")
_PRINTF_RE = re.compile(_PRINTF_SPEC_PATTERN)
_MASK_TARGET_RE = re.compile(
    rf"(?P<esc>\{{\{{|\}}\}}|%%)|(?P<token>\{{[^{{}}]+\}}|{_PRINTF_SPEC_PATTERN}|{_RICH_TAG_PATTERN})",
)
_MASK_TOKEN_RE = re.compile(r"__PH_\d+__")


def extract_brace_placeholders(text: str) -> set[str]:
    """Extract Python brace format field names from text."""
    placeholders: set[str] = set()
    for _literal, field_name, format_spec, _conversion in _FORMATTER.parse(text):
        if field_name is None:
            continue

        stripped_name = field_name.strip()
        if not stripped_name:
            msg = "Anonymous empty placeholder '{}' is not permitted in translatable strings"
            raise ValueError(msg)

        if format_spec is not None and format_spec != "":
            for _lit, sub_field, _spec, _conv in _FORMATTER.parse(format_spec):
                if sub_field is not None and sub_field.strip():
                    placeholders.add(sub_field.strip())

        placeholders.add(stripped_name)

    return placeholders


def extract_printf_placeholders(text: str) -> list[str]:
    """Extract printf-style format specifiers (excluding escaped `%%`) in order."""
    return [m.group(0) for m in _PRINTF_RE.finditer(text) if m.group(0) != "%%"]


def _has_odd_preceding_backslashes(text: str, index: int) -> bool:
    """Return True if `index` is preceded by an odd number of backslashes."""
    count = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        count += 1
        pos -= 1

    return count % 2 == 1


def _is_rich_tag_body(inner: str) -> bool:
    """Return True if bracket contents match Rich markup syntax and parse as a tag."""
    if not inner or not (inner[0].isascii() and (inner[0].islower() or inner[0] in "#/@")):
        return False

    stripped = inner.strip()
    if stripped.startswith(("/", "@")) or _RICH_LINK_RE.search(stripped) is not None:
        return True

    try:
        Style.parse(stripped)
    except StyleSyntaxError:
        return False

    return True


def extract_rich_tags(text: str) -> list[str]:
    """Extract Rich console style, color, link, and handler markup tags from text."""
    return [
        m.group(0)
        for m in _BRACKET_CANDIDATE_RE.finditer(text)
        if not _has_odd_preceding_backslashes(text, m.start()) and _is_rich_tag_body(m.group(1))
    ]


def _find_disallowed_control_chars(text: str) -> set[str]:
    """Return C0/C1 control characters other than LF and TAB present in `text`."""
    return {
        ch
        for ch in text
        if (ord(ch) < _ASCII_SPACE and ch not in {"\n", "\t"}) or (_ASCII_DEL <= ord(ch) <= _C1_END)
    }


def _validate_control_chars(
    msgid: str,
    msgstr: str,
    msgid_plural: str | None,
) -> list[str]:
    """Reject unexpected C0/C1 control characters (such as ESC, CR, or NUL) in `msgstr`."""
    allowed = _find_disallowed_control_chars(msgid)
    if msgid_plural is not None:
        allowed |= _find_disallowed_control_chars(msgid_plural)

    unexpected = sorted(_find_disallowed_control_chars(msgstr) - allowed)
    if not unexpected:
        return []

    rendered = ", ".join(f"U+{ord(ch):04X}" for ch in unexpected)
    return [f"Unexpected control character(s) in msgstr: {rendered}"]


def mask_placeholders(
    text: str,
    *,
    start_index: int = 0,
) -> tuple[str, dict[str, str]]:
    """Replace format placeholders and Rich markup tags with invariant `__PH_N__` tokens."""
    extract_brace_placeholders(text)
    mapping: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        """Substitute a single placeholder or Rich tag match with a sequential token."""
        esc = match.group("esc")
        if esc is not None:
            return str(esc)

        token = f"__PH_{start_index + len(mapping)}__"
        mapping[token] = str(match.group("token"))
        return token

    return _MASK_TARGET_RE.sub(_replace, text), mapping


def mask_plural_placeholders(
    msgid: str,
    msgid_plural: str,
) -> tuple[str, str, dict[str, str]]:
    """Mask placeholders across `(msgid, msgid_plural)` with disjoint `__PH_N__` tokens."""
    masked_singular, map_s = mask_placeholders(msgid, start_index=0)
    masked_plural, map_p = mask_placeholders(msgid_plural, start_index=len(map_s))
    return masked_singular, masked_plural, {**map_s, **map_p}


def unmask_placeholders(translated_text: str, token_map: dict[str, str]) -> str:
    """Restore original placeholders and Rich tags from invariant `__PH_N__` tokens."""
    missing = [token for token in token_map if token not in translated_text]
    if missing:
        msg = f"Missing placeholder token(s) in translated text: {missing}"
        raise ValueError(msg)

    found_tokens = [m.group(0) for m in _MASK_TOKEN_RE.finditer(translated_text)]
    unknown = [token for token in found_tokens if token not in token_map]
    if unknown:
        msg = f"Unknown placeholder token(s) in translated text: {unknown}"
        raise ValueError(msg)

    if Counter(found_tokens) != Counter(token_map.keys()):
        msg = f"Duplicate placeholder token(s) in translated text: {found_tokens}"
        raise ValueError(msg)

    for token, original in token_map.items():
        translated_text = translated_text.replace(token, original)

    return translated_text


def _brace_set_errors(
    exp_singular: set[str],
    exp_plural: set[str],
    actual: set[str],
) -> list[str]:
    """Return missing, unexpected, or union-mismatch placeholder diagnostics for `actual`."""
    if actual in (exp_singular, exp_plural):
        return []

    expected_union = exp_singular | exp_plural
    errors: list[str] = []
    missing = sorted(expected_union - actual)
    if missing:
        errors.append(f"Missing brace placeholder(s) {missing} in msgstr")

    extra = sorted(actual - expected_union)
    if extra:
        errors.append(f"Unexpected brace placeholder(s) {extra} in msgstr")

    if not errors:
        errors.append(
            f"Brace placeholder set {sorted(actual)} does not match singular "
            f"{sorted(exp_singular)} or plural {sorted(exp_plural)} in msgstr",
        )

    return errors


def _validate_brace_parity(
    exp_singular: set[str],
    exp_plural: set[str],
    msgstr: str,
) -> list[str]:
    """Validate brace syntax, placeholder set parity, and numeric-safe trial formatting."""
    try:
        actual = extract_brace_placeholders(msgstr)
    except ValueError as err:
        return [f"Malformed brace syntax in msgstr: {err}"]

    errors = _brace_set_errors(exp_singular, exp_plural, actual)
    if not errors and actual:
        dummy_kwargs = {name.split(".")[0].split("[")[0]: TrialFormatArg() for name in actual}
        try:
            msgstr.format(**dummy_kwargs)
        except (KeyError, ValueError, IndexError, TypeError) as err:
            errors.append(f"Runtime string formatting failed on msgstr: {err}")

    return errors


def _validate_printf_and_rich(
    msgid: str,
    msgstr: str,
    msgid_plural: str | None,
) -> list[str]:
    """Validate printf specifiers and Rich console markup tags on msgstr."""
    errors: list[str] = []
    exp_pf = extract_printf_placeholders(msgid)
    pl_pf = extract_printf_placeholders(msgid_plural) if msgid_plural is not None else exp_pf
    act_pf = extract_printf_placeholders(msgstr)
    if act_pf not in (exp_pf, pl_pf):
        errors.append(f"Printf placeholder mismatch: expected {exp_pf}, got {act_pf}")

    exp_rich = extract_rich_tags(msgid)
    pl_rich = extract_rich_tags(msgid_plural) if msgid_plural is not None else exp_rich
    act_rich = extract_rich_tags(msgstr)
    if Counter(act_rich) not in (Counter(exp_rich), Counter(pl_rich)):
        errors.append(f"Rich markup tag mismatch: expected {exp_rich}, got {act_rich}")
    elif act_rich and not are_rich_tags_balanced(act_rich):
        errors.append(f"Unbalanced Rich markup tags in msgstr: {act_rich}")

    return errors


def validate_message_pair(
    msgid: str,
    msgstr: str,
    *,
    msgid_plural: str | None = None,
) -> list[str]:
    """Validate placeholders, Rich markup, control/BiDi chars, and CLI flags on `(msgid, msgstr)`."""
    if not msgid or not msgstr:
        return []

    exp_singular = extract_brace_placeholders(msgid)
    exp_plural = extract_brace_placeholders(msgid_plural) if msgid_plural is not None else exp_singular
    return [
        *_validate_control_chars(msgid, msgstr, msgid_plural),
        *validate_bidi_controls(msgid, msgstr, msgid_plural),
        *_validate_brace_parity(exp_singular, exp_plural, msgstr),
        *_validate_printf_and_rich(msgid, msgstr, msgid_plural),
        *validate_cli_flags_preserved(msgid, msgstr, msgid_plural=msgid_plural),
    ]


def validate_po_file(po_path: Path) -> list[str]:
    """Validate headers, plural arity, and all translated entries in a gettext .po file."""
    if not po_path.is_file():
        return [f"{po_path}: PO file does not exist"]

    po_text = po_path.read_text(encoding="utf-8")
    errors, expected_nplurals = validate_po_headers(po_path, po_text)
    entries = parse_po_catalog(po_text)
    for entry in entries:
        errors.extend(validate_plural_arity(po_path, entry, expected_nplurals))
        for pos, msgstr in enumerate(entry.msgstrs):
            idx = entry.msgstr_indices[pos] if pos < len(entry.msgstr_indices) else pos
            pair_errs = validate_message_pair(
                entry.msgid,
                msgstr,
                msgid_plural=entry.msgid_plural,
            )
            suffix = f"[{idx}]" if entry.msgid_plural is not None else ""
            errors.extend(
                f"{po_path}:{entry.line_number}: msgstr{suffix} ({entry.msgid!r}): {err}" for err in pair_errs
            )

    return errors


def validate_catalogs(locale_dir: Path, domain: str = "findfmt") -> int:
    """Validate all locale PO catalogs under `locale_dir` and report errors to stderr."""
    all_errors = [
        err
        for po_path in sorted(locale_dir.glob(f"*/LC_MESSAGES/{domain}.po"))
        for err in validate_po_file(po_path)
    ]
    if all_errors:
        for err in all_errors:
            sys.stderr.write(f"Validation error: {err}\n")

        return 1

    return 0
