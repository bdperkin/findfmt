"""Git directory pointer, repository root, and linked-worktree commondir resolution helpers."""

from __future__ import annotations

import contextlib
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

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
        if not commondir_file.is_file():
            return None

        raw = commondir_file.read_bytes().rstrip(b"\r\n")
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

        if git_path.is_file():
            content = git_path.read_text(encoding="utf-8", errors="replace").strip()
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
