"""Configuration file discovery, loading, and resolution engine for findfmt."""

from __future__ import annotations

import os
import platform
import tomllib
from pathlib import Path
from typing import Any

import typer

from findfmt.cli._config_trust import (
    ConfigSizeLimitError,
    filter_untrusted_project_config,
    is_trusted_project_config_file,
    read_bounded_toml_bytes,
    safe_project_search_dirs,
)
from findfmt.cli._entrypoints_argv import extract_config_args
from findfmt.cli.config_schema import (
    _extract_tool_section,
    validate_and_convert_config,
)
from findfmt.cli.config_template import (
    format_config_dump,
    generate_reference_config,
    generate_sample_config,
)
from findfmt.cli.env_config import load_env_config, merge_raw_config_with_sources
from findfmt.exceptions import _sanitize_diagnostic_text
from findfmt.i18n import _

__all__ = [
    "extract_config_args",
    "find_config_file",
    "format_config_dump",
    "generate_reference_config",
    "generate_sample_config",
    "get_active_config_data",
    "get_active_config_path",
    "get_active_config_sources",
    "load_env_config",
    "load_toml_config",
    "reset_active_config",
    "resolve_and_load_config",
    "validate_and_convert_config",
]


class _ActiveConfigState:
    """Internal container for the active configuration file path, settings, and sources."""

    def __init__(self) -> None:
        self.path: Path | None = None
        self.data: dict[str, object] = {}
        self.sources: dict[str, str] = {}


_state = _ActiveConfigState()


def get_active_config_path() -> Path | None:
    """Retrieve the filesystem path of the currently active configuration file.

    Returns:
        Resolved Path instance or None if defaults are active.
    """
    return _state.path


def get_active_config_data() -> dict[str, object]:
    """Retrieve the parsed raw dictionary of the currently active configuration.

    Returns:
        Dictionary of active configuration settings.
    """
    return dict(_state.data)


def get_active_config_sources() -> dict[str, str]:
    """Retrieve the provenance source labels for the currently active configuration keys.

    Returns:
        Dictionary mapping active configuration keys to their layer source label.
    """
    return dict(_state.sources)


def reset_active_config() -> None:
    """Reset active configuration state back to uninitialized defaults."""
    _state.path = None
    _state.data = {}
    _state.sources = {}


_VCS_MARKERS: tuple[str, ...] = (".git", ".hg", ".svn")


def _get_standard_user_config_path() -> Path:
    """Determine the platform-standard path for the user configuration file."""
    if platform.system() == "Windows":
        app_data = os.environ.get("APPDATA", "")
        if app_data:
            return Path(app_data) / "findfmt" / "config.toml"

        return Path.home() / "AppData" / "Roaming" / "findfmt" / "config.toml"

    xdg_config_home = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg_config_home:
        return Path(xdg_config_home) / "findfmt" / "config.toml"

    return Path.home() / ".config" / "findfmt" / "config.toml"


def _is_vcs_root(directory: Path) -> bool:
    """Return True if directory contains a VCS root marker (.git, .hg, or .svn)."""
    return any((directory / marker).exists() for marker in _VCS_MARKERS)


def _project_search_dirs(start_dir: Path) -> list[Path]:
    """Return trusted directories from start_dir upward to the nearest VCS root."""
    return safe_project_search_dirs(start_dir, is_vcs_root=_is_vcs_root)


def _read_pyproject_section(path: Path) -> tuple[bool, dict[str, Any] | None]:
    """Read pyproject.toml once with size/depth guards, returning ``(has_section_or_error, section)``."""
    try:
        raw_bytes = read_bounded_toml_bytes(path)
        data = tomllib.loads(raw_bytes.decode("utf-8"))
    except (OSError, ConfigSizeLimitError, UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        return True, None

    section = _extract_tool_section(data, path)
    return bool(section), section or None


def _find_project_config_with_data(cwd: Path | None = None) -> tuple[Path | None, dict[str, Any] | None]:
    """Discover a trusted project .findfmt.toml or pyproject.toml up to the VCS root."""
    start_dir = (cwd if cwd is not None else Path.cwd()).resolve()
    for directory in _project_search_dirs(start_dir):
        dot_findfmt = directory / ".findfmt.toml"
        if dot_findfmt.is_file() and is_trusted_project_config_file(dot_findfmt):
            return dot_findfmt, None

        pyproject = directory / "pyproject.toml"
        if pyproject.is_file() and is_trusted_project_config_file(pyproject):
            has_section, section = _read_pyproject_section(pyproject)
            if has_section:
                return pyproject, section

    return None, None


def _find_config_file_with_data(
    explicit_path: Path | str | None = None,
    *,
    no_config: bool = False,
    cwd: Path | None = None,
) -> tuple[Path | None, bool, dict[str, Any] | None, bool]:
    """Resolve config path, explicit flag, pre-parsed section, and project-config flag."""
    if no_config:
        return None, False, None, False

    if explicit_path is not None:
        path_str = str(explicit_path).strip()
        return (Path(path_str), True, None, False) if path_str else (None, False, None, False)

    env_config = os.environ.get("FINDFMT_CONFIG")
    if env_config is not None:
        trimmed = env_config.strip()
        return (Path(trimmed), True, None, False) if trimmed else (None, False, None, False)

    project_config, preloaded = _find_project_config_with_data(cwd)
    if project_config is not None:
        return project_config, False, preloaded, True

    user_config = _get_standard_user_config_path()
    return (user_config, False, None, False) if user_config.is_file() else (None, False, None, False)


def find_config_file(
    explicit_path: Path | str | None = None,
    *,
    no_config: bool = False,
    cwd: Path | None = None,
) -> tuple[Path | None, bool]:
    """Resolve the highest-precedence configuration file path.

    Precedence order:

    1. ``--no-config`` suppresses all configuration files.
    2. Explicit path passed via ``--config``.
    3. ``FINDFMT_CONFIG`` environment variable (empty string suppresses loading).
    4. Project ``.findfmt.toml`` or ``pyproject.toml`` (with ``[tool.findfmt]``) up to VCS root.
    5. User config file (``$XDG_CONFIG_HOME`` or ``%APPDATA%``).
    6. Built-in defaults.

    Args:
        explicit_path: Explicit config path supplied via CLI argument.
        no_config: Flag suppressing all configuration file loading.
        cwd: Optional current working directory override for project discovery.

    Returns:
        Tuple of (resolved_file_path, is_explicit).
        is_explicit is True when path originates from --config or FINDFMT_CONFIG.
    """
    path, is_explicit, _, _ = _find_config_file_with_data(
        explicit_path=explicit_path,
        no_config=no_config,
        cwd=cwd,
    )
    return path, is_explicit


def load_toml_config(path: Path, *, is_explicit: bool) -> dict[str, Any]:
    """Parse a TOML configuration file into a raw settings dictionary.

    Args:
        path: Path to target TOML configuration file.
        is_explicit: Whether this path was explicitly specified by the user.

    Returns:
        Dictionary of extracted configuration settings.

    Raises:
        typer.Exit: If an explicit file is missing or any file contains invalid syntax.
    """
    safe_path = _sanitize_diagnostic_text(str(path))
    if not path.is_file():
        if is_explicit:
            typer.echo(_("Error: Configuration file '{path}' not found.").format(path=safe_path), err=True)
            raise typer.Exit(code=2)

        return {}

    try:
        raw_bytes = read_bounded_toml_bytes(path)
        data = tomllib.loads(raw_bytes.decode("utf-8"))
    except (ConfigSizeLimitError, tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as exc:
        typer.echo(
            _("Error: Invalid TOML in configuration file '{path}': {error}").format(
                path=safe_path,
                error=_sanitize_diagnostic_text(str(exc)),
            ),
            err=True,
        )
        raise typer.Exit(code=2) from exc
    except OSError as exc:
        typer.echo(
            _("Error reading configuration file '{path}': {error}").format(
                path=safe_path,
                error=_sanitize_diagnostic_text(str(exc)),
            ),
            err=True,
        )
        raise typer.Exit(code=2) from exc

    return _extract_tool_section(data, path)


def _load_validated_layer(
    layer_path: Path,
    *,
    is_explicit: bool,
    preloaded_raw: dict[str, Any] | None = None,
    is_untrusted_project: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load and validate a single TOML configuration file layer."""
    raw = (
        preloaded_raw if preloaded_raw is not None else load_toml_config(layer_path, is_explicit=is_explicit)
    )
    converted = validate_and_convert_config(raw, layer_path) if raw else {}
    if is_untrusted_project and converted:
        return filter_untrusted_project_config(raw, converted, layer_path)

    return raw, converted


def resolve_and_load_config(
    explicit_path: Path | str | None = None,
    *,
    no_config: bool = False,
    cwd: Path | None = None,
) -> tuple[Path | None, dict[str, Any]]:
    """Discover, load, validate, and activate configuration settings.

    Args:
        explicit_path: Explicit config path supplied via CLI argument.
        no_config: Flag suppressing all configuration file loading.
        cwd: Optional current working directory override.

    Returns:
        Tuple of (active_config_path, defaults_dict).
    """
    path, is_explicit, preloaded_raw, is_project_config = _find_config_file_with_data(
        explicit_path=explicit_path,
        no_config=no_config,
        cwd=cwd,
    )

    file_raw: dict[str, Any] = {}
    file_converted: dict[str, Any] = {}
    sources: dict[str, str] = {}
    if path is not None:
        user_config = _get_standard_user_config_path()
        if not is_explicit and user_config != path and user_config.is_file():
            file_raw, file_converted = _load_validated_layer(user_config, is_explicit=False)
            sources = dict.fromkeys(file_raw, "user config")

        layer_raw, layer_converted = _load_validated_layer(
            path,
            is_explicit=is_explicit,
            preloaded_raw=preloaded_raw,
            is_untrusted_project=is_project_config and path != user_config,
        )
        layer_source = "project config" if sources else "config"
        file_raw, sources = merge_raw_config_with_sources(
            file_raw,
            sources,
            layer_raw,
            layer_source,
        )
        file_converted = {**file_converted, **layer_converted}

    env_raw, env_converted = load_env_config()
    merged_raw, sources = merge_raw_config_with_sources(
        file_raw,
        sources,
        env_raw,
        "env",
    )
    merged_converted = {**file_converted, **env_converted}

    _state.path = path
    _state.data = merged_raw
    _state.sources = sources
    return path, merged_converted
