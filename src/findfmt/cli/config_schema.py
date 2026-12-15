"""Schema validation and conversion rules for findfmt configuration files."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import typer

from findfmt.cli._config_converters import (
    _convert_bool_val,
    _convert_format_val,
    _convert_int_val,
    _convert_path_list,
    _convert_path_val,
    _convert_sort_val,
    _convert_str_list,
    _convert_str_val,
    _convert_tri_state,
    _report_unknown_key,
    _validate_classifier_list,
    _validate_ignore_type_list,
    _warn_deprecated_format_bool,
)
from findfmt.exceptions import _sanitize_diagnostic_text
from findfmt.i18n import _

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "ACCEPTED_CONFIG_KEYS",
    "CANONICAL_CONFIG_KEYS",
    "validate_and_convert_config",
]
_BOOL_KEYS: dict[str, tuple[str, bool]] = {
    "hidden": ("hidden", False),
    "all": ("hidden", False),
    "ignore": ("no_ignore", True),
    "no_ignore": ("no_ignore", False),
    "all_tags": ("all_tags", False),
    "reverse": ("reverse", False),
    "unsorted": ("unsorted", False),
    "dirs_first": ("dirs_first", False),
    "files_first": ("files_first", False),
    "follow_symlinks": ("follow_symlinks", False),
    "dirs_only": ("dirs_only", False),
    "one_file_system": ("one_file_system", False),
    "prune": ("prune", False),
    "ignore_case": ("ignore_case", False),
    "match_dirs": ("match_dirs", False),
    "absolute": ("absolute", False),
    "relative": ("relative", False),
    "print0": ("print0", False),
    "list_tags": ("list_tags", False),
    "summary": ("summary", False),
    "exit_status": ("exit_status", False),
    "permissions": ("permissions", False),
    "user": ("user", False),
    "group": ("group", False),
    "size": ("size", False),
    "human_readable": ("human_readable", False),
    "si": ("si", False),
    "du": ("du", False),
    "inodes": ("inodes", False),
    "device": ("device", False),
    "mtime": ("mtime", False),
    "ctime": ("ctime", False),
    "classify": ("classify", False),
    "hide_control_chars": ("hide_control_chars", False),
    "literal": ("literal", False),
    "quote_name": ("quote_name", False),
    "no_indent": ("no_indent", False),
    "ansi_lines": ("ansi_lines", False),
    "cp437": ("cp437", False),
    "hyperlink": ("hyperlink", False),
    "tree": ("tree", False),
    "json": ("json", False),
    "xml": ("xml", False),
    "no_links": ("no_links", False),
    "csv_safe": ("csv_safe", False),
    "allow_outside_root": ("allow_outside_root", False),
}
_DEPRECATED_FORMAT_BOOL_KEYS: frozenset[str] = frozenset({"tree", "json", "xml"})
_STR_LIST_KEYS: dict[str, str] = {
    "classifier": "classifier",
    "classifiers": "classifier",
    "tags": "tags",
    "tag": "tags",
    "type": "tags",
    "exclude_tags": "exclude_tags",
    "exclude_tag": "exclude_tags",
    "exclude": "exclude_tags",
    "pattern": "pattern",
    "patterns": "pattern",
    "include_pattern": "pattern",
    "exclude_pattern": "exclude_pattern",
    "exclude_patterns": "exclude_pattern",
    "ignore_types": "ignore_types",
    "ignore_type": "ignore_types",
}
_PATH_LIST_KEYS: dict[str, str] = {
    "ignore_files": "ignore_files",
    "ignore_file": "ignore_files",
}
_STR_KEYS: dict[str, str] = {
    "table_style": "table_style",
    "sort": "sort",
    "shebang": "shebang",
    "time_format": "time_format",
    "title": "title",
    "hyperlink_schema": "hyperlink_schema",
    "hyperlink_authority": "hyperlink_authority",
    "locale": "locale",
    "html": "html",
}
_INT_KEYS: dict[str, str] = {
    "max_depth": "max_depth",
    "file_limit": "file_limit",
}
CANONICAL_CONFIG_KEYS: frozenset[str] = frozenset(
    (
        {"format", "color", "pager", "gitignore_file"}
        | {"ignore" if target == "no_ignore" else target for target, _ in _BOOL_KEYS.values()}
        | set(_STR_LIST_KEYS.values())
        | set(_PATH_LIST_KEYS.values())
        | set(_STR_KEYS.values())
        | set(_INT_KEYS.values())
    )
    - _DEPRECATED_FORMAT_BOOL_KEYS,
)
ACCEPTED_CONFIG_KEYS: frozenset[str] = frozenset(
    {"format", "output_format", "color", "pager", "gitignore_file"}
    | set(_BOOL_KEYS)
    | set(_STR_LIST_KEYS)
    | set(_PATH_LIST_KEYS)
    | set(_STR_KEYS)
    | set(_INT_KEYS),
)


def _check_extra_section_keys(
    mapping: dict[str, Any],
    allowed: str,
    path: Path,
    *,
    prefix: str = "",
) -> None:
    """Reject unexpected sibling keys alongside a scoped TOML config table."""
    for extra_key in mapping:
        if extra_key != allowed:
            raw_key = f"{prefix}{extra_key}"
            _report_unknown_key(
                raw_key,
                raw_key.lower().replace("-", "_"),
                path,
                ACCEPTED_CONFIG_KEYS,
            )


def _extract_tool_section(data: dict[str, Any], path: Path) -> dict[str, Any]:
    """Extract settings from [tool.findfmt] in pyproject.toml or root of config.toml."""
    tool_section = data.get("tool")
    if path.name == "pyproject.toml":
        if isinstance(tool_section, dict) and isinstance(tool_section.get("findfmt"), dict):
            return tool_section["findfmt"]

        return {}

    if isinstance(tool_section, dict) and isinstance(tool_section.get("findfmt"), dict):
        _check_extra_section_keys(data, "tool", path)
        _check_extra_section_keys(tool_section, "findfmt", path, prefix="tool.")
        return tool_section["findfmt"]

    findfmt_section = data.get("findfmt")
    if isinstance(findfmt_section, dict):
        _check_extra_section_keys(data, "findfmt", path)
        return findfmt_section

    return data


def _convert_str_list_key(
    raw_key: str,
    target_name: str,
    val: object,
    path: Path,
) -> list[str]:
    """Validate and convert a string-list configuration key."""
    str_list = _convert_str_list(raw_key, val, path)
    if target_name == "classifier":
        return _validate_classifier_list(raw_key, str_list, path)

    if target_name == "ignore_types":
        return _validate_ignore_type_list(raw_key, str_list, path)

    return str_list


def _convert_bool_key(
    raw_key: str,
    key: str,
    val: object,
    path: Path,
) -> tuple[str, bool]:
    """Validate and convert a boolean configuration key, warning on deprecated aliases."""
    target_name, invert = _BOOL_KEYS[key]
    converted_val = _convert_bool_val(raw_key, val, path, invert=invert)
    if key in _DEPRECATED_FORMAT_BOOL_KEYS:
        _warn_deprecated_format_bool(raw_key, target_name, path)

    return target_name, converted_val


def _convert_scalar_key(
    raw_key: str,
    key: str,
    val: object,
    path: Path,
) -> tuple[str, Any]:
    """Validate and convert a scalar string, integer, or single-path configuration key."""
    if key == "sort":
        return "sort", _convert_sort_val(raw_key, val, path)

    if key in _STR_KEYS:
        return _STR_KEYS[key], _convert_str_val(raw_key, val, path)

    if key in _INT_KEYS:
        return _INT_KEYS[key], _convert_int_val(raw_key, val, path)

    if key == "gitignore_file":
        return "gitignore_file", _convert_path_val(raw_key, val, path)

    return _report_unknown_key(raw_key, key, path, ACCEPTED_CONFIG_KEYS)


def _convert_single_key(
    raw_key: str,
    key: str,
    val: object,
    path: Path,
) -> tuple[str, Any]:
    """Validate and convert a single configuration entry to (target_name, converted_val)."""
    if key in ("format", "output_format"):
        return "output_format", _convert_format_val(raw_key, val, path)

    if key in ("color", "pager"):
        return key, _convert_tri_state(raw_key, val, path)

    if key in _BOOL_KEYS:
        return _convert_bool_key(raw_key, key, val, path)

    if key in _STR_LIST_KEYS:
        target_name = _STR_LIST_KEYS[key]
        return target_name, _convert_str_list_key(raw_key, target_name, val, path)

    if key in _PATH_LIST_KEYS:
        target_name = _PATH_LIST_KEYS[key]
        return target_name, _convert_path_list(raw_key, val, path)

    return _convert_scalar_key(raw_key, key, val, path)


def _validate_and_convert_mapping(
    raw_data: dict[str, Any],
    path: Path,
    *,
    strip_env_prefix: bool,
) -> dict[str, Any]:
    """Validate raw configuration mapping, stripping ``FINDFMT_`` only for env layers."""
    converted: dict[str, Any] = {}
    seen_targets: dict[str, str] = {}
    had_error = False
    for raw_key, val in raw_data.items():
        base_key = raw_key.removeprefix("FINDFMT_") if strip_env_prefix else raw_key
        key = base_key.lower().replace("-", "_")
        try:
            target_name, converted_val = _convert_single_key(raw_key, key, val, path)
        except typer.Exit:
            had_error = True
            continue

        if target_name in seen_targets:
            typer.echo(
                _(
                    "Error: Conflicting configuration keys '{first}' and '{second}' in '{path}'.",
                ).format(
                    first=_sanitize_diagnostic_text(seen_targets[target_name]),
                    second=_sanitize_diagnostic_text(raw_key),
                    path=_sanitize_diagnostic_text(str(path)),
                ),
                err=True,
            )
            had_error = True
            continue

        seen_targets[target_name] = raw_key
        converted[target_name] = converted_val

    if had_error:
        raise typer.Exit(code=2)

    return converted


def validate_and_convert_config(raw_data: dict[str, Any], path: Path) -> dict[str, Any]:
    """Validate configuration dictionary schema and map to CLI parameter defaults.

    Args:
        raw_data: Unvalidated settings dictionary from TOML file.
        path: Path to configuration file for diagnostic error reporting.

    Returns:
        Dictionary of validated option defaults ready for Click default_map.

    Raises:
        typer.Exit: On encountering unrecognized keys, alias collisions, or type mismatches.
    """
    return _validate_and_convert_mapping(raw_data, path, strip_env_prefix=False)
