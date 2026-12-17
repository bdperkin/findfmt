"""Trust boundary enforcement, safe ancestor discovery, and bounded TOML reads (#924)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer

from findfmt.cli.env_config import _canonical_target_key
from findfmt.exceptions import _sanitize_diagnostic_text
from findfmt.i18n import _, ngettext

if TYPE_CHECKING:
    from collections.abc import Callable

__all__: list[str] = []
MAX_CONFIG_BYTES = 1_048_576
_WORLD_WRITABLE_BIT = 0o002
RESTRICTED_PROJECT_CONFIG_KEYS: frozenset[str] = frozenset(
    {
        "allow_outside_root",
        "follow_symlinks",
        "literal",
        "gitignore_file",
        "ignore_files",
        "html",
        "hyperlink_schema",
        "hyperlink_authority",
    },
)
NO_DOWNGRADE_PROJECT_CONFIG_KEYS: frozenset[str] = frozenset(
    {
        "csv_safe",
        "hide_control_chars",
        "one_file_system",
    },
)


class ConfigSizeLimitError(ValueError):
    """Raised when a TOML configuration file exceeds the bounded read limit."""

    def __init__(self, limit_bytes: int) -> None:
        self.limit_bytes = limit_bytes
        super().__init__(
            ngettext(
                "exceeds maximum size of {limit} byte",
                "exceeds maximum size of {limit} bytes",
                limit_bytes,
            ).format(limit=limit_bytes),
        )


def read_bounded_toml_bytes(path: Path, *, max_bytes: int = MAX_CONFIG_BYTES) -> bytes:
    """Read raw TOML bytes from ``path`` enforcing a strict upper size bound."""
    with path.open("rb") as f:
        raw = f.read(max_bytes + 1)

    if len(raw) > max_bytes:
        raise ConfigSizeLimitError(max_bytes)

    return raw


def _get_effective_uid() -> int | None:
    """Return effective POSIX UID when available, or None on platforms without geteuid."""
    geteuid = getattr(os, "geteuid", None)
    return int(geteuid()) if callable(geteuid) else None


def _resolve_home_dir() -> Path | None:
    """Return resolved home directory path or None if unavailable."""
    try:
        return Path.home().resolve()
    except (OSError, RuntimeError):
        return None


def _is_trusted_dir(
    directory: Path,
    *,
    expected_dev: int | None,
    euid: int | None,
    home_dir: Path | None,
) -> tuple[bool, int | None]:
    """Check whether ``directory`` satisfies $HOME, UID, world-writable, and mount checks."""
    if home_dir is not None and directory == home_dir:
        return False, expected_dev

    try:
        st = directory.stat()
    except OSError:
        return False, expected_dev

    if euid is None:
        return True, expected_dev

    if (
        st.st_uid != euid
        or (st.st_mode & _WORLD_WRITABLE_BIT) != 0
        or (expected_dev is not None and st.st_dev != expected_dev)
    ):
        return False, expected_dev

    return True, st.st_dev


def is_trusted_project_config_file(path: Path) -> bool:
    """Return True if an auto-discovered project config file is owned by the user and not world-writable."""
    euid = _get_effective_uid()
    if euid is None:
        return True

    try:
        st = path.stat()
    except OSError:
        return False

    return st.st_uid == euid and (st.st_mode & _WORLD_WRITABLE_BIT) == 0


def safe_project_search_dirs(
    start_dir: Path,
    *,
    is_vcs_root: Callable[[Path], bool],
) -> list[Path]:
    """Walk upward from ``start_dir`` to the nearest VCS root within trusted boundaries."""
    euid = _get_effective_uid()
    home_dir = _resolve_home_dir()
    expected_dev: int | None = None
    candidates: list[Path] = []
    for directory in (start_dir, *start_dir.parents):
        trusted, expected_dev = _is_trusted_dir(
            directory,
            expected_dev=expected_dev,
            euid=euid,
            home_dir=home_dir,
        )
        if not trusted:
            break

        candidates.append(directory)
        if is_vcs_root(directory):
            return candidates

    return [candidates[0]] if candidates else []


def _is_restricted_project_target(target_name: str, converted_val: object) -> bool:
    """Return True if ``target_name`` with ``converted_val`` is blocked in untrusted project configs."""
    if target_name in RESTRICTED_PROJECT_CONFIG_KEYS:
        return True

    return target_name in NO_DOWNGRADE_PROJECT_CONFIG_KEYS and converted_val is False


def filter_untrusted_project_config(
    raw_data: dict[str, Any],
    converted_data: dict[str, Any],
    path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Strip security-sensitive keys from auto-discovered repo-local configs with sanitized warnings."""
    blocked_targets = {
        target for target, val in converted_data.items() if _is_restricted_project_target(target, val)
    }
    if not blocked_targets:
        return raw_data, converted_data

    safe_path = _sanitize_diagnostic_text(str(path))
    safe_raw: dict[str, Any] = {}
    for raw_key, val in raw_data.items():
        if _canonical_target_key(raw_key) in blocked_targets:
            safe_key = _sanitize_diagnostic_text(str(raw_key))
            typer.echo(
                _(
                    "Warning: Ignoring restricted configuration key '{key}' in auto-discovered "
                    "project configuration '{path}'. Use '--config', user config, or CLI flags instead.",
                ).format(key=safe_key, path=safe_path),
                err=True,
            )
            continue

        safe_raw[raw_key] = val

    safe_converted = {key: val for key, val in converted_data.items() if key not in blocked_targets}
    return safe_raw, safe_converted
