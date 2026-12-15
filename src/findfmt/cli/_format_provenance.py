"""Lightweight ContextVar storage for CLI-supplied format parameter provenance."""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any

__all__: list[str] = []
FORMAT_PARAM_NAMES: tuple[str, ...] = ("output_format", "tree", "json", "xml", "html")
NON_CONFIG_CLI_PARAMS: frozenset[str] = frozenset(
    {
        "paths",
        "from_file",
        "offline",
        "output",
        "intro",
        "outro",
        "known_tags",
        "verbose",
        "diagnostics",
        "version",
        "help_all",
        "config",
        "no_config",
        "show_config",
        "generate_config",
    },
)
FORMAT_OVERRIDE_KEYS: frozenset[str] = frozenset(
    {"format", "output_format", "tree", "json", "xml", "html"},
)
_ACTIVE_CLI_FORMAT_FLAGS: ContextVar[frozenset[str]] = ContextVar(
    "findfmt_cli_format_flags",
    default=frozenset(),
)


def get_cli_format_flags() -> frozenset[str]:
    """Return format-related parameter names supplied explicitly on the CLI."""
    return _ACTIVE_CLI_FORMAT_FLAGS.get()


def set_cli_format_flags(flags: frozenset[str]) -> Token[frozenset[str]]:
    """Bind active CLI format provenance flags for the current invocation."""
    return _ACTIVE_CLI_FORMAT_FLAGS.set(flags)


def reset_cli_format_flags(token: Token[frozenset[str]]) -> None:
    """Restore previous CLI format provenance flags using the token from ``set_cli_format_flags``."""
    _ACTIVE_CLI_FORMAT_FLAGS.reset(token)


def cli_param_to_config_item(param_name: str, param_val: object) -> tuple[str, Any]:
    """Convert a Click CLI parameter name and value into a TOML config key and value."""
    if param_name == "output_format":
        return "format", str(param_val)

    if param_name in ("tree", "json", "xml") and param_val:
        return "format", param_name

    if param_name == "no_ignore":
        return "ignore", not bool(param_val)

    if param_name in ("color", "pager") and isinstance(param_val, bool):
        return param_name, "always" if param_val else "never"

    if isinstance(param_val, (list, tuple)):
        return param_name, list(param_val)

    return param_name, param_val


def is_cli_format_override(param_name: str, param_val: object) -> bool:
    """Return True when a CLI parameter explicitly selects an output format."""
    if param_name == "output_format":
        return True

    if param_name == "html":
        return param_val is not None

    return param_name in ("tree", "json", "xml") and bool(param_val)


def strip_overridden_format_keys(
    data: dict[str, Any],
    sources: dict[str, str],
    param_name: str,
    param_val: object,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Drop stale lower-precedence format keys when a CLI flag selects an output format."""
    if not is_cli_format_override(param_name, param_val):
        return data, sources

    drop_keys = (
        FORMAT_OVERRIDE_KEYS - {"html"}
        if param_name == "output_format" and str(param_val) == "html"
        else FORMAT_OVERRIDE_KEYS
    )
    pruned_data = {k: v for k, v in data.items() if k.lower().replace("-", "_") not in drop_keys}
    return pruned_data, {k: v for k, v in sources.items() if k in pruned_data}
