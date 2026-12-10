"""Pluggable ignore specifications and ancestor repository discovery engine (#444)."""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from findfmt.ignore_registry import resolve_configured_ignore_sources
from findfmt.ignore_sources import (
    EXPLICIT_IGNORE_FILE_SOURCE_NAME,
    GITIGNORE_SOURCE,
    NPMIGNORE_SOURCE,
    IgnoreSource,
    IgnoreSpecType,
    PathSpecMatcher,
    PathSpecType,
    is_path_ignored,
)
from findfmt.traversal._git_dir import (
    collect_ancestor_dirs,
    find_git_repo_root,
    resolve_git_exclude_path,
)
from findfmt.traversal._ignore_loader import (
    load_ignore_file_spec,
    load_source_spec,
    load_spec_file,
)
from findfmt.traversal._npm_files import load_package_json_files_spec

if TYPE_CHECKING:
    from collections.abc import Sequence

    from findfmt.models import TraversalConfig

__all__ = [
    "IgnoreSpecType",
    "PathSpecType",
    "find_git_repo_root",
    "find_global_gitignore_path",
    "is_path_ignored",
    "load_ancestor_specs",
    "load_child_specs",
    "load_custom_gitignore_spec",
    "load_git_exclude_spec",
    "load_gitignore_spec",
    "load_global_gitignore_spec",
    "load_ignore_file_spec",
    "load_source_spec",
    "load_spec_file",
    "resolve_active_specs",
    "resolve_specs_for_config",
]


def _find_git_config_excludes_file(root: Path | None = None) -> Path | None:
    """Find core.excludesFile from git config if available and existing."""
    git_path = shutil.which("git")
    if git_path is None:
        return None

    cmd = [git_path]
    if root is not None:
        cmd.extend(["-C", str(root)])

    cmd.extend(["config", "--get", "core.excludesFile"])

    try:
        proc = subprocess.run(  # noqa: S603 - vetted executable args list
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=2.0,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            configured = Path(proc.stdout.strip()).expanduser()
            if not configured.is_absolute() and root is not None:
                configured = root / configured

            return configured if configured.is_file() else None
    except (OSError, subprocess.SubprocessError):
        pass

    return None


def _find_standard_global_gitignore() -> Path | None:
    """Find global gitignore from standard XDG or home directory paths."""
    xdg_env = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg_env:
        xdg_path = Path(xdg_env) / "git" / "ignore"
        return xdg_path if xdg_path.is_file() else None

    with contextlib.suppress(OSError, RuntimeError):
        xdg_path = Path.home() / ".config" / "git" / "ignore"
        if xdg_path.is_file():
            return xdg_path

    return None


def find_global_gitignore_path(root: Path | None = None) -> Path | None:
    """Find path to user's global gitignore file from git config or standard paths."""
    return _find_git_config_excludes_file(root) or _find_standard_global_gitignore()


def load_global_gitignore_spec(
    spec_file: Path | None = None,
    *,
    root: Path | None = None,
) -> PathSpecType | None:
    """Load global gitignore patterns from git config or standard user paths."""
    path = spec_file if spec_file is not None else find_global_gitignore_path(root)
    return load_spec_file(path) if path is not None else None


def load_custom_gitignore_spec(path: Path | str | None) -> PathSpecType | None:
    """Load custom gitignore patterns from an external specification file."""
    if path is None:
        return None

    return load_spec_file(Path(path).expanduser())


def load_gitignore_spec(directory: Path) -> PathSpecType | None:
    """Load gitignore patterns from a directory if a .gitignore file exists."""
    return load_spec_file(directory / GITIGNORE_SOURCE.filename)


def load_git_exclude_spec(root: Path) -> PathSpecType | None:
    """Load exclude patterns from .git/info/exclude if present (supports worktrees/submodules)."""
    exclude_path = resolve_git_exclude_path(root)
    return load_spec_file(exclude_path) if exclude_path is not None else None


def _load_gitignore_ancestor_specs(
    source: IgnoreSource,
    ancestors: list[Path],
    git_root: Path | None,
    base_dir: Path,
) -> list[tuple[Path, IgnoreSpecType]]:
    """Collect global gitignore, .git/info/exclude, and ancestor .gitignore matchers."""
    specs: list[tuple[Path, IgnoreSpecType]] = []
    global_spec = load_global_gitignore_spec(root=base_dir)
    if global_spec is not None:
        specs.append((base_dir, PathSpecMatcher(spec=global_spec, source_name=source.name)))

    if git_root is not None:
        git_exclude = load_git_exclude_spec(git_root)
        if git_exclude is not None:
            specs.append((git_root, PathSpecMatcher(spec=git_exclude, source_name=source.name)))

    for directory in ancestors:
        spec = load_source_spec(source, directory)
        if spec is not None:
            specs.append((directory, spec))

    return specs


def _collect_source_ancestor_specs(
    source: IgnoreSource,
    resolved: Path,
    ancestors: list[Path],
    git_root: Path | None,
    base_dir: Path,
) -> list[tuple[Path, IgnoreSpecType]]:
    """Collect initial ancestor or root-only specs for a single ``IgnoreSource``."""
    if source.name == GITIGNORE_SOURCE.name:
        return _load_gitignore_ancestor_specs(source, ancestors, git_root, base_dir)

    if source.name == NPMIGNORE_SOURCE.name:
        root_pkg_spec = load_package_json_files_spec(resolved, source_name=source.name)
        if root_pkg_spec is not None:
            # Root package.json "files" takes precedence over root/ancestor .npmignore per npm-packlist
            return [(resolved, root_pkg_spec)]

    if source.nested:
        return [
            (directory, spec)
            for directory in ancestors
            if (spec := load_source_spec(source, directory)) is not None
        ]

    root_spec = load_source_spec(source, resolved)
    return [(resolved, root_spec)] if root_spec is not None else []


def load_ancestor_specs(
    root: Path,
    *,
    sources: Sequence[IgnoreSource] | None = None,
) -> tuple[tuple[Path, IgnoreSpecType], ...]:
    """Discover and compile initial ignore specifications for all active ``sources``.

    Nested sources collect ancestor files up to the enclosing Git root (plus global
    excludes and ``.git/info/exclude`` for ``gitignore``); root-only sources load
    only from ``root``.
    """
    active_sources = (GITIGNORE_SOURCE,) if sources is None else tuple(sources)
    if not active_sources:
        return ()

    try:
        resolved = root.resolve()
    except (OSError, RuntimeError):
        resolved = root

    needs_ancestors = any(source.nested for source in active_sources)
    git_root = find_git_repo_root(resolved) if needs_ancestors else None
    ancestors = collect_ancestor_dirs(resolved, git_root) if needs_ancestors else [resolved]
    base_dir = git_root if git_root is not None else resolved

    specs: list[tuple[Path, IgnoreSpecType]] = []
    for source in active_sources:
        specs.extend(_collect_source_ancestor_specs(source, resolved, ancestors, git_root, base_dir))

    return tuple(specs)


def load_child_specs(
    child_dir: Path,
    active_specs: tuple[tuple[Path, IgnoreSpecType], ...],
    *,
    sources: Sequence[IgnoreSource] | None = None,
) -> tuple[tuple[Path, IgnoreSpecType], ...]:
    """Load additional specs for a child directory during downward descent.

    Only nested sources are inspected in child directories; root-only sources are skipped.
    """
    active_sources = (GITIGNORE_SOURCE,) if sources is None else tuple(sources)
    new_specs: list[tuple[Path, IgnoreSpecType]] = []

    for source in active_sources:
        if not source.nested:
            continue

        if source.name == GITIGNORE_SOURCE.name:
            git_marker = child_dir / ".git"
            try:
                is_nested_repo = git_marker.exists()
            except (OSError, RuntimeError):
                is_nested_repo = False

            if is_nested_repo:
                git_exclude = load_git_exclude_spec(child_dir)
                if git_exclude is not None:
                    new_specs.append((child_dir, PathSpecMatcher(spec=git_exclude, source_name=source.name)))

        local_spec = load_source_spec(source, child_dir)
        if local_spec is not None:
            new_specs.append((child_dir, local_spec))

    if new_specs:
        return (*active_specs, *new_specs)

    return active_specs


def resolve_active_specs(
    root: Path,
    active_specs: tuple[tuple[Path, IgnoreSpecType], ...] | None,
    *,
    respect_gitignore: bool,
    gitignore_file: Path | None = None,
) -> tuple[tuple[Path, IgnoreSpecType], ...]:
    """Resolve active gitignore specifications for the current traversal frame."""
    if active_specs is not None:
        return active_specs

    specs: list[tuple[Path, IgnoreSpecType]] = []
    if respect_gitignore:
        specs.extend(load_ancestor_specs(root))

    if gitignore_file is not None and (custom_spec := load_custom_gitignore_spec(gitignore_file)) is not None:
        specs.append((root, PathSpecMatcher(spec=custom_spec, source_name=GITIGNORE_SOURCE.name)))

    return tuple(specs)


def resolve_specs_for_config(
    root: Path,
    config: TraversalConfig,
    active_specs: tuple[tuple[Path, IgnoreSpecType], ...] | None = None,
) -> tuple[tuple[Path, IgnoreSpecType], ...]:
    """Resolve active ignore specifications across all sources and files in ``config``."""
    if active_specs is not None:
        return active_specs

    sources = resolve_configured_ignore_sources(
        respect_gitignore=config.respect_gitignore,
        ignore_types=config.ignore_types,
    )
    specs: list[tuple[Path, IgnoreSpecType]] = []
    if sources:
        specs.extend(load_ancestor_specs(root, sources=sources))

    if (
        config.gitignore_file is not None
        and (custom_spec := load_custom_gitignore_spec(config.gitignore_file)) is not None
    ):
        specs.append((root, PathSpecMatcher(spec=custom_spec, source_name=GITIGNORE_SOURCE.name)))

    specs.extend(
        (root, PathSpecMatcher(spec=ext_spec, source_name=EXPLICIT_IGNORE_FILE_SOURCE_NAME))
        for ext_file in config.ignore_files
        if (ext_spec := load_custom_gitignore_spec(ext_file)) is not None
    )
    return tuple(specs)
