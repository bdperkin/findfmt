"""Environment-variable configuration layer (FINDFMT_*) for findfmt (#456)."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from findfmt.cli._config_converters import _emit_invalid_value
from findfmt.cli._format_provenance import (
    NON_CONFIG_CLI_PARAMS as _NON_CONFIG_CLI_PARAMS,
)
from findfmt.cli._format_provenance import (
    cli_param_to_config_item as _cli_param_to_config_item,
)
from findfmt.cli._format_provenance import (
    strip_overridden_format_keys as _strip_overridden_format_keys,
)
from findfmt.cli.config_schema import (
    _BOOL_KEYS,
    _INT_KEYS,
    _PATH_LIST_KEYS,
    _STR_LIST_KEYS,
    ACCEPTED_CONFIG_KEYS,
    _validate_and_convert_mapping,
)
from findfmt.i18n import _, ngettext

if TYPE_CHECKING:
    from collections.abc import Mapping

    from typer.core import _click

__all__ = [
    "ENV_CONFIG_PREFIX",
    "RESERVED_ENV_VARS",
    "collect_context_config_overrides",
    "load_env_config",
    "merge_raw_config",
    "merge_raw_config_with_sources",
]
ENV_CONFIG_PREFIX = "FINDFMT_"
RESERVED_ENV_VARS: frozenset[str] = frozenset(
    {
        "FINDFMT_CONFIG",
        "FINDFMT_CONTAINER_TESTS",
        "FINDFMT_NO_EXTENSIONS",
    },
)
_MAX_ENV_LIST_BYTES = 1_048_576
_TRUE_STRINGS: frozenset[str] = frozenset({"1", "true", "yes", "on"})
_FALSE_STRINGS: frozenset[str] = frozenset({"0", "false", "no", "off"})
_GLOB_PATTERN_LIST_KEYS: frozenset[str] = frozenset(
    {"pattern", "patterns", "include_pattern", "exclude_pattern", "exclude_patterns"},
)


class _EnvListParseError(ValueError):
    """Raised when a FINDFMT_* list environment value has invalid syntax or exceeds size bounds."""


def _parse_env_bool(raw_val: str) -> object:
    """Parse a boolean environment variable string or return raw string on mismatch."""
    lowered = raw_val.strip().lower()
    if lowered in _TRUE_STRINGS:
        return True

    if lowered in _FALSE_STRINGS:
        return False

    return raw_val


def _parse_env_int(raw_val: str) -> object:
    """Parse an integer environment variable string or return raw string on mismatch."""
    try:
        return int(raw_val.strip(), 10)
    except ValueError:
        return raw_val


def _env_source_path() -> Path:
    """Return a localized pseudo-path identifying the environment configuration layer."""
    return Path(_("environment"))


def _parse_env_list(stripped: str, *, allow_glob_brackets: bool = False) -> object:
    """Parse a comma-separated string or TOML/JSON array literal into a list."""
    if len(stripped) > _MAX_ENV_LIST_BYTES:
        raise _EnvListParseError(
            ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                _MAX_ENV_LIST_BYTES,
            ).format(limit=_MAX_ENV_LIST_BYTES),
        )

    if stripped.startswith("["):
        if stripped.endswith("]"):
            try:
                return tomllib.loads(f"v = {stripped}")["v"]
            except RecursionError as exc:
                raise _EnvListParseError(_("invalid TOML list syntax")) from exc
            except tomllib.TOMLDecodeError as exc:
                if not allow_glob_brackets:
                    raise _EnvListParseError(str(exc)) from exc
        elif not allow_glob_brackets:
            raise _EnvListParseError(_("invalid TOML list syntax"))

    return [item.strip() for item in stripped.split(",") if item.strip()]


def _coerce_env_value(key: str, raw_val: str) -> object:
    """Coerce a raw environment variable string into a schema-typed Python value."""
    if key in _BOOL_KEYS:
        return _parse_env_bool(raw_val)

    if key in _INT_KEYS:
        return _parse_env_int(raw_val)

    if key in _STR_LIST_KEYS or key in _PATH_LIST_KEYS:
        return _parse_env_list(
            raw_val.strip(),
            allow_glob_brackets=key in _GLOB_PATTERN_LIST_KEYS,
        )

    if key in ("format", "output_format", "color", "pager"):
        return raw_val.strip()

    return raw_val


def _canonical_target_key(raw_key: str) -> str:
    """Return the canonical target parameter name for a configuration key."""
    key = raw_key.removeprefix(ENV_CONFIG_PREFIX).lower().replace("-", "_")
    if key in ("format", "output_format"):
        return "output_format"

    if key in _BOOL_KEYS:
        return _BOOL_KEYS[key][0]

    if key in _STR_LIST_KEYS:
        return _STR_LIST_KEYS[key]

    if key in _PATH_LIST_KEYS:
        return _PATH_LIST_KEYS[key]

    return key


def merge_raw_config(
    base_raw: Mapping[str, Any],
    override_raw: Mapping[str, Any],
) -> dict[str, Any]:
    """Merge raw configuration dictionaries, replacing overridden alias keys.

    Args:
        base_raw: Lower-precedence raw configuration dictionary (e.g. from file).
        override_raw: Higher-precedence raw configuration dictionary (e.g. from env).

    Returns:
        Combined raw configuration dictionary with conflicting aliases removed.
    """
    if not override_raw:
        return dict(base_raw)

    override_targets = {_canonical_target_key(k) for k in override_raw}
    merged = {k: v for k, v in base_raw.items() if _canonical_target_key(k) not in override_targets}
    merged.update(override_raw)
    return merged


def load_env_config(
    env: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Discover, coerce, and validate ``FINDFMT_*`` environment variables.

    Args:
        env: Optional environment mapping override (defaults to ``os.environ``).

    Returns:
        Tuple of ``(raw_env_data, converted_defaults)``.

    Raises:
        typer.Exit: On unrecognized ``FINDFMT_*`` keys or invalid values (exit code 2).
    """
    mapping = os.environ if env is None else env
    env_for_validation: dict[str, Any] = {}
    raw_env_data: dict[str, Any] = {}
    for env_name, raw_val in sorted(mapping.items()):
        if not env_name.startswith(ENV_CONFIG_PREFIX) or env_name in RESERVED_ENV_VARS:
            continue

        key = env_name.removeprefix(ENV_CONFIG_PREFIX).lower().replace("-", "_")
        if key in ACCEPTED_CONFIG_KEYS and not raw_val.strip():
            continue

        try:
            coerced = _coerce_env_value(key, raw_val)
        except _EnvListParseError as err:
            _emit_invalid_value(env_name, _env_source_path(), err)

        env_for_validation[env_name] = coerced
        raw_env_data[key] = coerced

    if not env_for_validation:
        return {}, {}

    converted = _validate_and_convert_mapping(
        env_for_validation,
        _env_source_path(),
        strip_env_prefix=True,
    )
    return raw_env_data, converted


def merge_raw_config_with_sources(
    base_raw: Mapping[str, Any],
    base_sources: Mapping[str, str],
    override_raw: Mapping[str, Any],
    override_source: str,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Merge raw config dictionaries and record the provenance label for each key.

    Args:
        base_raw: Lower-precedence raw configuration dictionary.
        base_sources: Provenance labels corresponding to ``base_raw`` keys.
        override_raw: Higher-precedence raw configuration dictionary.
        override_source: Provenance label to assign to keys from ``override_raw``.

    Returns:
        Tuple of ``(merged_raw, merged_sources)``.
    """
    merged_raw = merge_raw_config(base_raw, override_raw)
    merged_sources = {k: base_sources[k] for k in merged_raw if k in base_sources}
    for k in override_raw:
        merged_sources[k] = override_source

    return merged_raw, merged_sources


def collect_context_config_overrides(
    ctx: _click.Context,
    base_raw: Mapping[str, Any],
    base_sources: Mapping[str, str],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Layer wrapper defaults and CLI overrides from a Click Context onto raw config data.

    Args:
        ctx: Active Click/Typer Context instance.
        base_raw: Raw configuration dictionary from config files and environment variables.
        base_sources: Provenance labels for ``base_raw`` keys.

    Returns:
        Tuple of ``(data_with_overrides, sources_with_overrides)``.
    """
    data = dict(base_raw)
    sources = dict(base_sources)
    wrapper_defaults: Mapping[str, Any] = ctx.meta.get("findfmt_wrapper_defaults", {})
    for key, val in wrapper_defaults.items():
        src = ctx.get_parameter_source(key)
        if src is not None and src.name == "DEFAULT":
            raw_k, raw_v = _cli_param_to_config_item(key, val)
            data, sources = merge_raw_config_with_sources(
                data,
                sources,
                {raw_k: raw_v},
                "default",
            )

    for param_name, param_val in ctx.params.items():
        if param_name in _NON_CONFIG_CLI_PARAMS:
            continue

        param_source = ctx.get_parameter_source(param_name)
        if param_source is not None and param_source.name == "COMMANDLINE":
            data, sources = _strip_overridden_format_keys(data, sources, param_name, param_val)
            raw_k, raw_v = _cli_param_to_config_item(param_name, param_val)
            data, sources = merge_raw_config_with_sources(
                data,
                sources,
                {raw_k: raw_v},
                "cli",
            )

    return data, sources


def resolve_env_target_keys(active_sources: Mapping[str, str]) -> set[str]:
    """Return canonical CLI parameter keys sourced from environment variables."""
    return {
        _canonical_target_key(raw_key)
        for raw_key, source_label in active_sources.items()
        if source_label == "env"
    }
