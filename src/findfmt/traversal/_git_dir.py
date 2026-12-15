"""Git directory pointer, repository root, and linked-worktree commondir resolution helpers."""

from __future__ import annotations

import contextlib
import os
import subprocess
from pathlib import Path

from findfmt.traversal._bounded_read import (
    MAX_GIT_POINTER_BYTES,
    read_regular_file_bounded,
)

__all__ = [
    "collect_ancestor_dirs",
    "find_git_repo_root",
    "resolve_effective_git_dir",
    "resolve_git_exclude_path",
]


def _resolve_commondir(resolved_gitdir: Path) -> Path | None:
    """Resolve linked-worktree commondir preserving spaces and raw POSIX pathname bytes."""
    commondir_file = resolved_gitdir / "commondir"
    with contextlib.suppress(OSError, RuntimeError):
        raw_bytes = read_regular_file_bounded(
            commondir_file,
            max_bytes=MAX_GIT_POINTER_BYTES,
        )
        if raw_bytes is None:
            return None

        raw = raw_bytes.rstrip(b"\r\n")
        if not raw:
            return None

        decoded = os.fsdecode(raw)
        candidate = (resolved_gitdir / decoded).resolve()
        if candidate.is_dir():
            return candidate

    return None


def resolve_effective_git_dir(root: Path) -> Path | None:
    """Resolve the effective Git directory (or common directory for linked worktrees) for root."""
    git_path = root / ".git"
    with contextlib.suppress(OSError, RuntimeError):
        if git_path.is_dir():
            return git_path

        raw_bytes = read_regular_file_bounded(git_path, max_bytes=MAX_GIT_POINTER_BYTES)
        if raw_bytes is not None:
            content = raw_bytes.decode("utf-8", errors="replace").strip()
            if content.startswith("gitdir:"):
                gitdir_str = content.split(":", 1)[1].strip()
                resolved_gitdir = (root / gitdir_str).resolve()
                common_dir = _resolve_commondir(resolved_gitdir)
                return common_dir if common_dir is not None else resolved_gitdir

    return None


def resolve_git_exclude_path(root: Path) -> Path | None:
    """Locate the active info/exclude path for a repository, submodule, or linked worktree."""
    effective_dir = resolve_effective_git_dir(root)
    return (effective_dir / "info" / "exclude") if effective_dir is not None else None


def find_git_repo_root(start_dir: Path) -> Path | None:
    """Find the enclosing Git repository root containing a .git directory or file."""
    try:
        resolved = start_dir.resolve()
    except (OSError, RuntimeError):
        resolved = start_dir

    for directory in (resolved, *resolved.parents):
        with contextlib.suppress(OSError, RuntimeError):
            if (directory / ".git").exists():
                return directory

    return None


def collect_ancestor_dirs(resolved: Path, git_root: Path | None) -> list[Path]:
    """Collect ancestor directories from resolved path up to git root."""
    if git_root is None or resolved == git_root:
        return [resolved]

    ancestors = [resolved]
    for parent in resolved.parents:
        ancestors.append(parent)
        if parent == git_root:
            break

    ancestors.reverse()
    return ancestors


_GIT_NOSYSTEM_TRUTHY: frozenset[str] = frozenset({"1", "true", "yes", "on"})


def _is_git_nosystem_env() -> bool:
    """Return True when GIT_CONFIG_NOSYSTEM disables reading system git config."""
    raw = os.environ.get("GIT_CONFIG_NOSYSTEM", "").strip().lower()
    if raw in _GIT_NOSYSTEM_TRUTHY:
        return True

    try:
        return int(raw, 10) != 0
    except ValueError:
        return False


def _find_xdg_git_file(filename: str) -> Path | None:
    """Find ``git/<filename>`` under XDG_CONFIG_HOME or ``~/.config`` if it exists."""
    xdg_env = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg_env:
        candidate = Path(xdg_env) / "git" / filename
        return candidate if candidate.is_file() else None

    with contextlib.suppress(OSError, RuntimeError):
        candidate = Path.home() / ".config" / "git" / filename
        if candidate.is_file():
            return candidate

    return None


def _query_git_config_excludes(
    git_path: str,
    scope_args: tuple[str, ...],
    env: dict[str, str],
) -> str | None:
    """Query core.excludesFile for a single trusted git config scope."""
    proc = subprocess.run(  # noqa: S603 - vetted executable args list
        [git_path, "config", *scope_args, "--includes", "--get", "core.excludesFile"],
        capture_output=True,
        text=True,
        check=False,
        timeout=2.0,
        env=env,
    )
    return proc.stdout.strip() if proc.returncode == 0 else None


def _query_trusted_git_excludes(git_path: str, env: dict[str, str]) -> str | None:
    """Query trusted user/system git config scopes in Git precedence order."""
    raw = _query_git_config_excludes(git_path, ("--global",), env)
    if raw is not None:
        return raw

    if "GIT_CONFIG_GLOBAL" not in os.environ and (xdg_cfg := _find_xdg_git_file("config")) is not None:
        raw = _query_git_config_excludes(git_path, ("--file", str(xdg_cfg)), env)
        if raw is not None:
            return raw

    if not _is_git_nosystem_env():
        return _query_git_config_excludes(git_path, ("--system",), env)

    return None
