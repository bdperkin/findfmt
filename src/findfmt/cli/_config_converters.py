"""Primitive value converters and validators for findfmt configuration schemas."""

from __future__ import annotations

import difflib
import warnings
from pathlib import Path
from typing import NoReturn

import typer

from findfmt.classifiers.registry import normalize_classifier_chain
from findfmt.exceptions import (
    UnsupportedClassifierError,
    UnsupportedIgnoreSourceError,
    _sanitize_diagnostic_text,
)
from findfmt.formatters.base import OutputFormat
from findfmt.i18n import _
from findfmt.ignore_registry import normalize_ignore_types
from findfmt.traversal.sorting import resolve_sort_key

__all__: list[str] = []


def _describe_val(val: object) -> str:
    """Return a diagnostic representation of a value and its Python type name."""
    return f"{val!r} ({type(val).__name__})"


def _emit_invalid_value(key: str, path: Path, error: object) -> NoReturn:
    """Emit a localized configuration value error to stderr and exit with code 2."""
    typer.echo(
        _("Error: Invalid value for '{key}' in '{path}': {error}").format(
            key=_sanitize_diagnostic_text(key),
            path=_sanitize_diagnostic_text(str(path)),
            error=_sanitize_diagnostic_text(str(error)),
        ),
        err=True,
    )
    raise typer.Exit(code=2)


def _warn_deprecated_format_bool(raw_key: str, canonical_key: str, path: Path) -> None:
    """Emit a deprecation warning for deprecated format boolean config keys (#457)."""
    msg = _(
        "Warning: Configuration key '{key}' in '{path}' is deprecated and will be removed "
        "in v2.0.0; use 'format = \"{fmt}\"' instead.",
    ).format(
        key=_sanitize_diagnostic_text(raw_key),
        path=_sanitize_diagnostic_text(str(path)),
        fmt=canonical_key,
    )
    typer.echo(msg, err=True)
    warnings.warn(msg, DeprecationWarning, stacklevel=3)


def _report_unknown_key(
    raw_key: str,
    key: str,
    path: Path,
    accepted_keys: frozenset[str],
) -> NoReturn:
    """Emit an unknown configuration key error with an optional close-match suggestion."""
    safe_key = _sanitize_diagnostic_text(raw_key)
    safe_path = _sanitize_diagnostic_text(str(path))
    matches = difflib.get_close_matches(
        key,
        sorted(accepted_keys),
        n=1,
        cutoff=0.6,
    )
    if matches:
        msg = _(
            "Error: Unknown configuration key '{key}' in '{path}'. Did you mean '{suggestion}'?",
        ).format(
            key=safe_key,
            path=safe_path,
            suggestion=matches[0],
        )
    else:
        msg = _("Error: Unknown configuration key '{key}' in '{path}'.").format(
            key=safe_key,
            path=safe_path,
        )

    typer.echo(msg, err=True)
    raise typer.Exit(code=2)


def _convert_format_val(key: str, val: object, path: Path) -> OutputFormat:
    """Validate and convert format setting string into canonical OutputFormat enum."""
    if not isinstance(val, str):
        msg = _("expected string format name, got {type_name}").format(
            type_name=_describe_val(val),
        )
        _emit_invalid_value(key, path, msg)

    cleaned = val.strip().lower()
    for member in OutputFormat:
        if member.value == cleaned or member.name.lower() == cleaned:
            return member

    valid = ", ".join(m.value for m in OutputFormat)
    msg = _("unsupported format '{val}'. Valid options: {valid}").format(
        val=val,
        valid=valid,
    )
    _emit_invalid_value(key, path, msg)


def _convert_tri_state(key: str, val: object, path: Path) -> bool | None:
    """Validate and convert tri-state flag (color/pager) to bool or None."""
    if isinstance(val, bool):
        return val

    if val is None:
        return None

    if isinstance(val, str):
        lowered = val.strip().lower()
        if lowered in ("always", "true", "yes", "on", "1"):
            return True

        if lowered in ("never", "false", "no", "off", "0"):
            return False

        if lowered == "auto":
            return None

    msg = _("expected 'auto', 'always', 'never', or boolean, got '{val}'").format(
        val=_describe_val(val),
    )
    _emit_invalid_value(key, path, msg)


def _convert_bool_val(
    key: str,
    val: object,
    path: Path,
    *,
    invert: bool = False,
) -> bool:
    """Validate boolean configuration value."""
    if not isinstance(val, bool):
        msg = _("expected boolean (true/false), got {type_name}").format(
            type_name=_describe_val(val),
        )
        _emit_invalid_value(key, path, msg)

    return not val if invert else val


def _convert_str_list(key: str, val: object, path: Path) -> list[str]:
    """Validate list of strings or single string value."""
    if isinstance(val, str):
        return [val]

    if isinstance(val, list) and all(isinstance(x, str) for x in val):
        return [str(x) for x in val]

    msg = _("expected string or list of strings, got {type_name}").format(
        type_name=_describe_val(val),
    )
    _emit_invalid_value(key, path, msg)


def _convert_int_val(key: str, val: object, path: Path) -> int:
    """Validate non-negative integer configuration value."""
    if not isinstance(val, int) or isinstance(val, bool) or val < 0:
        msg = _("expected non-negative integer, got {val}").format(
            val=_describe_val(val),
        )
        _emit_invalid_value(key, path, msg)

    return val


def _convert_str_val(key: str, val: object, path: Path) -> str:
    """Validate string configuration value."""
    if not isinstance(val, str):
        msg = _("expected string, got {type_name}").format(type_name=_describe_val(val))
        _emit_invalid_value(key, path, msg)

    return val


def _convert_sort_val(key: str, val: object, path: Path) -> str:
    """Validate and normalize a sort criterion configuration string."""
    raw_sort = _convert_str_val(key, val, path)
    try:
        return resolve_sort_key(raw_sort).value
    except ValueError as err:
        _emit_invalid_value(key, path, err)


def _convert_path_val(key: str, val: object, path: Path) -> Path:
    """Validate a non-empty path string and expand user home prefixes."""
    raw_str = _convert_str_val(key, val, path).strip()
    if not raw_str:
        _emit_invalid_value(key, path, _("expected non-empty path"))

    return Path(raw_str).expanduser()


def _convert_path_list(key: str, val: object, path: Path) -> list[Path]:
    """Validate a path list (or single path string), rejecting empty items and expanding '~'."""
    items = _convert_str_list(key, val, path)
    resolved: list[Path] = []
    for item in items:
        trimmed = item.strip()
        if not trimmed:
            _emit_invalid_value(key, path, _("expected non-empty path"))

        resolved.append(Path(trimmed).expanduser())

    return resolved


def _validate_classifier_list(key: str, val: list[str], path: Path) -> list[str]:
    """Validate classifier backend names in a configuration file or environment list."""
    try:
        return list(normalize_classifier_chain(val))
    except UnsupportedClassifierError as err:
        _emit_invalid_value(key, path, err)


def _validate_ignore_type_list(key: str, val: list[str], path: Path) -> list[str]:
    """Validate ignore source preset names in a configuration file or environment list."""
    try:
        return list(normalize_ignore_types(val))
    except UnsupportedIgnoreSourceError as err:
        _emit_invalid_value(key, path, err)
