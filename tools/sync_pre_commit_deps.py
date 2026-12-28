"""Synchronize dependency versions across uv.lock, .pre-commit-config.yaml, and tools/quality_steps.py."""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path
from typing import Any

import yaml

try:
    from tools.sync_pre_commit_rewriters import (
        _apply_rev_updates,
        _expected_uvx_versions,
        _normalize_pkg_name,
        _rewrite_add_dep_line,
        _rewrite_rev_line,
        _sync_maturin_pins,
        _sync_quality_steps_uvx,
    )
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.sync_pre_commit_rewriters import (
        _apply_rev_updates,
        _expected_uvx_versions,
        _normalize_pkg_name,
        _rewrite_add_dep_line,
        _rewrite_rev_line,
        _sync_maturin_pins,
        _sync_quality_steps_uvx,
    )

__all__ = [
    "_apply_rev_updates",
    "_expected_uvx_versions",
    "_normalize_pkg_name",
    "_rewrite_add_dep_line",
    "_rewrite_rev_line",
    "_sync_maturin_pins",
    "_sync_quality_steps_uvx",
    "main",
    "sync_deps",
]


def _repo_pkg_name(repo_url: str) -> str:
    """Derive normalized PyPI package name from a pre-commit repository URL."""
    prefix, _, repo_slug = repo_url.rstrip("/").rpartition("/")
    slug = repo_slug.lower()
    if slug == "pre-commit" and prefix:
        owner_slug = prefix.rsplit("/", 1)[-1].lower()
        if owner_slug and owner_slug != "pre-commit":
            slug = owner_slug

    return _normalize_pkg_name(slug.removesuffix("-pre-commit"))


def _extract_pkg_hashes(pkg: dict[str, Any]) -> tuple[str, ...]:
    """Return sorted unique artifact hashes from a uv.lock package entry."""
    candidates: list[Any] = [pkg.get("sdist")]
    wheels = pkg.get("wheels")
    if isinstance(wheels, list):
        candidates.extend(wheels)

    return tuple(
        sorted(
            {
                h
                for item in candidates
                if isinstance(item, dict) and isinstance(h := item.get("hash"), str) and h
            },
        ),
    )


def _load_locked_packages(
    lock_file: Path,
) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """Return mappings of normalized package name to version and artifact hashes from uv.lock."""
    with lock_file.open("rb") as f:
        lock_data = tomllib.load(f)

    locked_versions: dict[str, str] = {}
    locked_hashes: dict[str, tuple[str, ...]] = {}
    for pkg in lock_data.get("package", []):
        name = pkg.get("name")
        version = pkg.get("version")
        if isinstance(name, str) and isinstance(version, str):
            norm_name = _normalize_pkg_name(name)
            locked_versions[norm_name] = version
            hashes = _extract_pkg_hashes(pkg)
            if hashes:
                locked_hashes[norm_name] = hashes
            else:
                locked_hashes.pop(norm_name, None)

    return locked_versions, locked_hashes


def _find_hook_dep_mismatches(
    repo_url: str,
    hooks: object,
    locked_versions: dict[str, str],
) -> list[tuple[str, str, str, str]]:
    """Find pinned additional_dependencies entries in hooks that diverge from uv.lock."""
    mismatches: list[tuple[str, str, str, str]] = []
    if not isinstance(hooks, list):
        return mismatches

    for hook in hooks:
        if not isinstance(hook, dict):
            continue

        hook_id = str(hook.get("id", ""))
        add_deps = hook.get("additional_dependencies", [])
        if not isinstance(add_deps, list):
            continue

        for dep in add_deps:
            if not isinstance(dep, str) or "==" not in dep:
                continue

            raw_name, current_ver = dep.split("==", 1)
            pkg_name = _normalize_pkg_name(raw_name)
            current_ver = current_ver.strip()
            locked_ver = locked_versions.get(pkg_name)
            if locked_ver is not None and current_ver != locked_ver:
                mismatches.append(
                    (pkg_name, f"{repo_url}#{hook_id}", current_ver, locked_ver),
                )

    return mismatches


def _find_mismatches(
    pre_commit_data: dict[str, Any],
    locked_versions: dict[str, str],
) -> list[tuple[str, str, str, str]]:
    """Find pre-commit hook repositories and pinned additional_dependencies diverging from uv.lock."""
    mismatches: list[tuple[str, str, str, str]] = []
    for repo_entry in pre_commit_data.get("repos", []):
        if not isinstance(repo_entry, dict):
            continue

        repo_url = str(repo_entry.get("repo", ""))
        current_rev = str(repo_entry.get("rev", ""))
        if not repo_url or not current_rev or repo_url in {"local", "meta"}:
            continue

        pkg_name = _repo_pkg_name(repo_url)
        locked_ver = locked_versions.get(pkg_name)
        if locked_ver is not None:
            expected_rev = f"v{locked_ver}" if current_rev.startswith("v") else locked_ver
            if current_rev != expected_rev:
                mismatches.append((pkg_name, repo_url, current_rev, expected_rev))

        mismatches.extend(
            _find_hook_dep_mismatches(
                repo_url,
                repo_entry.get("hooks"),
                locked_versions,
            ),
        )

    return mismatches


def _report_write_sync(
    mismatches: list[tuple[str, str, str, str]],
    uvx_mismatches: list[tuple[str, str, str]],
    maturin_mismatches: list[tuple[str, str, str]],
) -> int:
    """Emit write-mode synchronization summary lines and return 0."""
    for pkg_name, current_ver, expected_ver in uvx_mismatches:
        sys.stdout.write(
            f"Synchronized uvx {pkg_name}: {current_ver} -> {expected_ver}\n",
        )

    for rel_path, current_ver, expected_ver in maturin_mismatches:
        sys.stdout.write(
            f"Synchronized maturin ({rel_path}): {current_ver} -> {expected_ver}\n",
        )

    if not mismatches and not uvx_mismatches and not maturin_mismatches:
        sys.stdout.write(
            "All pre-commit hook versions match uv.lock and quality_steps.py.\n",
        )

    return 0


def _report_check_sync(
    mismatches: list[tuple[str, str, str, str]],
    uvx_mismatches: list[tuple[str, str, str]],
    maturin_mismatches: list[tuple[str, str, str]],
) -> int:
    """Emit check-mode mismatch diagnostics and return exit status."""
    if not mismatches and not uvx_mismatches and not maturin_mismatches:
        sys.stdout.write(
            "All pre-commit hook versions match uv.lock and quality_steps.py.\n",
        )
        return 0

    for pkg_name, repo_url, current_rev, expected_rev in mismatches:
        sys.stderr.write(
            f"Version mismatch for {pkg_name} ({repo_url}): "
            f"pre-commit has {current_rev}, uv.lock expects {expected_rev}\n",
        )

    for pkg_name, current_ver, expected_ver in uvx_mismatches:
        sys.stderr.write(
            f"Version mismatch for uvx {pkg_name} (tools/quality_steps.py): "
            f"quality_steps.py has {current_ver}, .pre-commit-config.yaml expects {expected_ver}\n",
        )

    for rel_path, current_ver, expected_ver in maturin_mismatches:
        sys.stderr.write(
            f"Version mismatch for maturin ({rel_path}): "
            f"file has {current_ver}, uv.lock expects {expected_ver}\n",
        )

    sys.stderr.write(
        "Run 'uv run python tools/sync_pre_commit_deps.py --write' to fix.\n",
    )
    return 1


def _report_sync_result(
    mismatches: list[tuple[str, str, str, str]],
    uvx_mismatches: list[tuple[str, str, str]],
    maturin_mismatches: list[tuple[str, str, str]],
    *,
    write: bool,
) -> int:
    """Emit sync summary or mismatch diagnostics and return exit status."""
    if write:
        return _report_write_sync(mismatches, uvx_mismatches, maturin_mismatches)

    return _report_check_sync(mismatches, uvx_mismatches, maturin_mismatches)


def _load_pre_commit_mapping(path: Path) -> dict[str, Any] | None:
    """Load .pre-commit-config.yaml as a string-keyed mapping, or return None on invalid root."""
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if raw is None:
        return {}

    if not isinstance(raw, dict):
        sys.stderr.write("Invalid .pre-commit-config.yaml root (expected mapping)\n")
        return None

    return {str(k): v for k, v in raw.items()}


def sync_deps(project_root: Path, *, write: bool = False) -> int:
    """Verify and optionally synchronize versions across uv.lock, pre-commit, and quality_steps.py."""
    lock_file = project_root / "uv.lock"
    pre_commit_file = project_root / ".pre-commit-config.yaml"
    quality_steps_file = project_root / "tools" / "quality_steps.py"
    if not lock_file.is_file() or not pre_commit_file.is_file():
        sys.stderr.write("Missing uv.lock or .pre-commit-config.yaml\n")
        return 1

    locked_versions, locked_hashes = _load_locked_packages(lock_file)
    pre_commit_data = _load_pre_commit_mapping(pre_commit_file)
    if pre_commit_data is None:
        return 1

    mismatches = _find_mismatches(pre_commit_data, locked_versions)
    if write and mismatches:
        _apply_rev_updates(pre_commit_file, mismatches)
        for pkg_name, _, current_rev, expected_rev in mismatches:
            sys.stdout.write(
                f"Synchronized {pkg_name}: {current_rev} -> {expected_rev}\n",
            )

        pre_commit_data = _load_pre_commit_mapping(pre_commit_file)
        if pre_commit_data is None:
            return 1

    expected_uvx, invalid_uvx_revs = _expected_uvx_versions(pre_commit_data)
    uvx_mismatches = _sync_quality_steps_uvx(
        quality_steps_file,
        expected_uvx,
        write=write,
    )
    maturin_mismatches = _sync_maturin_pins(
        project_root,
        locked_versions,
        locked_hashes=locked_hashes,
        write=write,
    )
    for pkg_name, repo_url, raw_rev in invalid_uvx_revs:
        sys.stderr.write(
            f"Invalid PEP 440 version for uvx {pkg_name} ({repo_url}): {raw_rev!r}\n",
        )

    rc = _report_sync_result(
        mismatches,
        uvx_mismatches,
        maturin_mismatches,
        write=write,
    )
    return 1 if invalid_uvx_revs else rc


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for synchronizing pre-commit and uvx hook versions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        "--sync",
        action="store_true",
        dest="write",
        help="Update .pre-commit-config.yaml and tools/quality_steps.py in place.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory.",
    )
    args = parser.parse_args(argv)
    return sync_deps(args.root, write=args.write)


if __name__ == "__main__":
    sys.exit(main())
