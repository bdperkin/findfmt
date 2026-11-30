"""Synchronize dependency versions across uv.lock, .pre-commit-config.yaml, and tools/quality_steps.py."""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import yaml

try:
    from tools.quality_parity import UVX_PACKAGE_TO_PRE_COMMIT_REPO
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.quality_parity import UVX_PACKAGE_TO_PRE_COMMIT_REPO

_REPO_LINE_RE = re.compile(r"^\s*-\s*repo:\s*(\S+)")
_REV_LINE_RE = re.compile(r"^(\s*rev:\s*)(\S+)(.*)$")
_ADD_DEP_LINE_RE = re.compile(r"^(\s*-\s*)([A-Za-z0-9_.-]+)==(\S+)(.*)$")
_UVX_SPEC_RE = re.compile(r'"([A-Za-z0-9_.-]+)==([^"]+)"')
_PEP440_VER_RE = re.compile(
    r"^(?:[0-9]+!)?"
    r"[0-9]+(?:\.[0-9]+)+"
    r"(?:[-_.]?(?:a|b|c|rc|alpha|beta|pre|preview)[-_.]?[0-9]*)?"
    r"(?:-[0-9]+|[-_.]?(?:post|rev|r)[-_.]?[0-9]*)?"
    r"(?:[-_.]?dev[-_.]?[0-9]*)?"
    r"(?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?$",
    re.IGNORECASE,
)


def _normalize_pkg_name(name: str) -> str:
    """Normalize a Python package name per PEP 503."""
    return name.strip().lower().replace("_", "-")


def _repo_pkg_name(repo_url: str) -> str:
    """Derive normalized PyPI package name from a pre-commit repository URL."""
    prefix, _, repo_slug = repo_url.rstrip("/").rpartition("/")
    slug = repo_slug.lower()
    if slug == "pre-commit" and prefix:
        owner_slug = prefix.rsplit("/", 1)[-1].lower()
        if owner_slug and owner_slug != "pre-commit":
            slug = owner_slug

    return _normalize_pkg_name(slug.removesuffix("-pre-commit"))


def _load_locked_versions(lock_file: Path) -> dict[str, str]:
    """Return mapping of normalized package name to version from uv.lock."""
    with lock_file.open("rb") as f:
        lock_data = tomllib.load(f)

    locked: dict[str, str] = {}
    for pkg in lock_data.get("package", []):
        name = pkg.get("name")
        version = pkg.get("version")
        if isinstance(name, str) and isinstance(version, str):
            locked[_normalize_pkg_name(name)] = version

    return locked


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
                mismatches.append((pkg_name, f"{repo_url}#{hook_id}", current_ver, locked_ver))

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

        mismatches.extend(_find_hook_dep_mismatches(repo_url, repo_entry.get("hooks"), locked_versions))

    return mismatches


def _rewrite_add_dep_line(line: str, dep_updates: dict[str, str]) -> str | None:
    """Rewrite an `additional_dependencies` pin line when its package version drifted."""
    add_dep_match = _ADD_DEP_LINE_RE.match(line)
    if add_dep_match is None:
        return None

    prefix, raw_name, _, suffix = add_dep_match.groups()
    norm_name = _normalize_pkg_name(raw_name)
    if norm_name not in dep_updates:
        return None

    newline = "\n" if line.endswith("\n") else ""
    return f"{prefix}{raw_name}=={dep_updates[norm_name]}{suffix}{newline}"


def _rewrite_rev_line(line: str, active_repo: str, updates_by_repo: dict[str, str]) -> str | None:
    """Rewrite a repository `rev:` line when `active_repo` has a pending version update."""
    if active_repo not in updates_by_repo:
        return None

    rev_match = _REV_LINE_RE.match(line)
    if rev_match is None:
        return None

    prefix, _, suffix = rev_match.groups()
    newline = "\n" if line.endswith("\n") else ""
    return f"{prefix}{updates_by_repo[active_repo]}{suffix}{newline}"


def _apply_rev_updates(
    pre_commit_file: Path,
    mismatches: list[tuple[str, str, str, str]],
) -> None:
    """Update mismatched rev and additional_dependencies lines in .pre-commit-config.yaml in place."""
    updates_by_repo = {target: expected_rev for _, target, _, expected_rev in mismatches if "#" not in target}
    dep_updates = {
        pkg_name: expected_ver for pkg_name, target, _, expected_ver in mismatches if "#" in target
    }
    active_repo = ""
    updated_lines: list[str] = []

    for line in pre_commit_file.read_text(encoding="utf-8").splitlines(keepends=True):
        repo_match = _REPO_LINE_RE.match(line)
        if repo_match is not None:
            active_repo = str(repo_match.group(1))
            updated_lines.append(line)
            continue

        rewritten_rev = _rewrite_rev_line(line, active_repo, updates_by_repo)
        if rewritten_rev is not None:
            updated_lines.append(rewritten_rev)
            active_repo = ""
            continue

        rewritten_dep = _rewrite_add_dep_line(line, dep_updates)
        updated_lines.append(rewritten_dep if rewritten_dep is not None else line)

    pre_commit_file.write_text("".join(updated_lines), encoding="utf-8")


def _expected_uvx_versions(
    pre_commit_data: dict[str, Any],
) -> tuple[dict[str, str], list[tuple[str, str, str]]]:
    """Return valid PEP 440 uvx package versions and any invalid `(pkg, repo_url, raw_rev)` entries."""
    raw_revs = {
        str(entry["repo"]): str(entry["rev"])
        for entry in pre_commit_data.get("repos", [])
        if isinstance(entry, dict) and "repo" in entry and "rev" in entry
    }
    valid: dict[str, str] = {}
    invalid: list[tuple[str, str, str]] = []
    for pkg, repo_url in UVX_PACKAGE_TO_PRE_COMMIT_REPO.items():
        raw_rev = raw_revs.get(repo_url)
        if raw_rev is None:
            continue

        candidate = raw_rev[1:] if raw_rev[:1] in {"v", "V"} else raw_rev
        norm_pkg = _normalize_pkg_name(pkg)
        if _PEP440_VER_RE.match(candidate) is not None:
            valid[norm_pkg] = candidate
        else:
            invalid.append((norm_pkg, repo_url, raw_rev))

    return valid, invalid


def _sync_quality_steps_uvx(
    quality_steps_file: Path,
    expected_uvx: dict[str, str],
    *,
    write: bool,
) -> list[tuple[str, str, str]]:
    """Find and optionally update drifted uvx `<pkg>==<ver>` specs in tools/quality_steps.py."""
    if not quality_steps_file.is_file():
        return []

    raw_text = quality_steps_file.read_text(encoding="utf-8")
    mismatches: list[tuple[str, str, str]] = []
    seen_specs: set[tuple[str, str, str]] = set()

    def _replace_spec(match: re.Match[str]) -> str:
        """Record any drifted uvx version specifier and rewrite when `write` is True."""
        raw_name, current_ver = match.groups()
        norm_name = _normalize_pkg_name(raw_name)
        expected_ver = expected_uvx.get(norm_name)
        if expected_ver is not None and current_ver != expected_ver:
            record = (norm_name, current_ver, expected_ver)
            if record not in seen_specs:
                seen_specs.add(record)
                mismatches.append(record)

            if write:
                return f'"{raw_name}=={expected_ver}"'

        return match.group(0)

    updated_text = _UVX_SPEC_RE.sub(_replace_spec, raw_text)
    if write and mismatches:
        quality_steps_file.write_text(updated_text, encoding="utf-8")

    return mismatches


def _report_sync_result(
    mismatches: list[tuple[str, str, str, str]],
    uvx_mismatches: list[tuple[str, str, str]],
    *,
    write: bool,
) -> int:
    """Emit sync summary or mismatch diagnostics and return exit status."""
    if write:
        for pkg_name, current_ver, expected_ver in uvx_mismatches:
            sys.stdout.write(f"Synchronized uvx {pkg_name}: {current_ver} -> {expected_ver}\n")

        if not mismatches and not uvx_mismatches:
            sys.stdout.write("All pre-commit hook versions match uv.lock and quality_steps.py.\n")

        return 0

    if not mismatches and not uvx_mismatches:
        sys.stdout.write("All pre-commit hook versions match uv.lock and quality_steps.py.\n")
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

    sys.stderr.write("Run 'uv run python tools/sync_pre_commit_deps.py --write' to fix.\n")
    return 1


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

    locked_versions = _load_locked_versions(lock_file)
    pre_commit_data = _load_pre_commit_mapping(pre_commit_file)
    if pre_commit_data is None:
        return 1

    mismatches = _find_mismatches(pre_commit_data, locked_versions)
    if write and mismatches:
        _apply_rev_updates(pre_commit_file, mismatches)
        for pkg_name, _, current_rev, expected_rev in mismatches:
            sys.stdout.write(f"Synchronized {pkg_name}: {current_rev} -> {expected_rev}\n")

        pre_commit_data = _load_pre_commit_mapping(pre_commit_file)
        if pre_commit_data is None:
            return 1

    expected_uvx, invalid_uvx_revs = _expected_uvx_versions(pre_commit_data)
    uvx_mismatches = _sync_quality_steps_uvx(quality_steps_file, expected_uvx, write=write)
    for pkg_name, repo_url, raw_rev in invalid_uvx_revs:
        sys.stderr.write(
            f"Invalid PEP 440 version for uvx {pkg_name} ({repo_url}): {raw_rev!r}\n",
        )

    rc = _report_sync_result(mismatches, uvx_mismatches, write=write)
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
