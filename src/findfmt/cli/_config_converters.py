"""Primitive value converters and validators for findfmt configuration schemas."""

from __future__ import annotations

from typing import TYPE_CHECKING, NoReturn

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

if TYPE_CHECKING:
    from pathlib import Path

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
        val=f"{val} ({type(val).__name__})",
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
