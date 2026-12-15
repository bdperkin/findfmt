"""Platform user-config path and VCS-bounded project config discovery helpers."""

from __future__ import annotations

import os
import platform
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from findfmt.cli._config_trust import (
    ConfigSizeLimitError,
    is_trusted_project_config_file,
    read_bounded_toml_bytes,
    safe_project_search_dirs,
)
from findfmt.cli.config_schema import _extract_tool_section

if TYPE_CHECKING:
    from collections.abc import Callable

__all__: list[str] = []
_VCS_MARKERS: tuple[str, ...] = (".git", ".hg", ".svn")


def get_standard_user_config_path() -> Path:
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


def is_vcs_root(directory: Path) -> bool:
    """Return True if directory contains a VCS root marker (.git, .hg, or .svn)."""
    return any((directory / marker).exists() for marker in _VCS_MARKERS)


def project_search_dirs(start_dir: Path) -> list[Path]:
    """Return trusted directories from start_dir upward to the nearest VCS root."""
    return safe_project_search_dirs(start_dir, is_vcs_root=is_vcs_root)


def resolve_path_safe(path: Path) -> Path:
    """Expand '~' and resolve symlinks for stable path comparison, falling back on OSError."""
    expanded = path.expanduser()
    try:
        return expanded.resolve()
    except OSError:
        return expanded


def read_pyproject_section(
    path: Path,
    *,
    read_bytes: Callable[[Path], bytes] = read_bounded_toml_bytes,
) -> tuple[bool, dict[str, Any] | None]:
    """Read pyproject.toml once with size/depth guards, returning ``(has_section_or_error, section)``."""
    try:
        raw_bytes = read_bytes(path)
        data = tomllib.loads(raw_bytes.decode("utf-8"))
    except (
        OSError,
        ConfigSizeLimitError,
        UnicodeDecodeError,
        tomllib.TOMLDecodeError,
        RecursionError,
    ):
        return True, None

    section = _extract_tool_section(data, path)
    return bool(section), section or None


def find_project_config_with_data(
    cwd: Path | None,
    *,
    read_pyproject_section: Callable[[Path], tuple[bool, dict[str, Any] | None]] = read_pyproject_section,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Discover a trusted project .findfmt.toml or pyproject.toml up to the VCS root."""
    start_dir = (cwd if cwd is not None else Path.cwd()).resolve()
    for directory in project_search_dirs(start_dir):
        dot_findfmt = directory / ".findfmt.toml"
        if dot_findfmt.is_file() and is_trusted_project_config_file(dot_findfmt):
            return dot_findfmt, None

        pyproject = directory / "pyproject.toml"
        if pyproject.is_file() and is_trusted_project_config_file(pyproject):
            has_section, section = read_pyproject_section(pyproject)
            if has_section:
                return pyproject, section

    return None, None
