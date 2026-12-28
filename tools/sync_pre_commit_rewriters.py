"""YAML/Python version pin rewriters and uvx version resolvers for `tools/sync_pre_commit_deps.py`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from tools.quality_parity import UVX_PACKAGE_TO_PRE_COMMIT_REPO

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "_apply_rev_updates",
    "_expected_uvx_versions",
    "_normalize_pkg_name",
    "_rewrite_add_dep_line",
    "_rewrite_rev_line",
    "_sync_maturin_pins",
    "_sync_quality_steps_uvx",
]
_REPO_LINE_RE = re.compile(r"^\s*-\s*repo:\s*(\S+)")
_REV_LINE_RE = re.compile(r"^(\s*rev:\s*)(\S+)(.*)$")
_ADD_DEP_LINE_RE = re.compile(r"^(\s*-\s*)([A-Za-z0-9_.-]+)==(\S+)(.*)$")
_UVX_SPEC_RE = re.compile(r'"([A-Za-z0-9_.-]+)==([^"]+)"')
_CFL_MATURIN_REL_PATH = ".clusterfuzzlite/build-requirements.txt"
_CFL_MATURIN_BLOCK_RE = re.compile(
    r"(?m)^maturin==(?P<ver>[^\s\\]+)(?:[ \t]*\\\n[ \t]+--hash=[^\s\\]+)*",
)
_RELEASE_MATURIN_REL_PATH = ".github/workflows/_release-wheels.yml"
_RELEASE_MATURIN_RE = re.compile(r"(?m)^(\s*maturin-version:\s*)(v?)(\S+)(.*)$")
_HOOK_RETAG_SUFFIX_RE = re.compile(r"-\d+$")
_HOOK_RETAG_PACKAGES: frozenset[str] = frozenset({"shellcheck-py"})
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


def _rewrite_rev_line(
    line: str,
    active_repo: str,
    updates_by_repo: dict[str, str],
) -> str | None:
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
        if norm_pkg in _HOOK_RETAG_PACKAGES:
            candidate = _HOOK_RETAG_SUFFIX_RE.sub("", candidate)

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


def _format_cfl_maturin_block(version: str, hashes: tuple[str, ...]) -> str:
    """Format a hash-pinned `maturin==<ver>` requirements block for ClusterFuzzLite."""
    lines = [f"maturin=={version} \\"]
    for idx, digest in enumerate(hashes):
        continuation = " \\" if idx + 1 < len(hashes) else ""
        lines.append(f"    --hash={digest}{continuation}")

    return "\n".join(lines)


def _sync_cfl_maturin_file(
    project_root: Path,
    expected_version: str,
    expected_hashes: tuple[str, ...],
    *,
    write: bool,
) -> list[tuple[str, str, str]]:
    """Verify and optionally rewrite the hash-pinned `maturin` block for ClusterFuzzLite."""
    target_file = project_root / _CFL_MATURIN_REL_PATH
    if not target_file.is_file():
        return []

    raw_text = target_file.read_text(encoding="utf-8")
    mismatches: list[tuple[str, str, str]] = []

    def _replace(match: re.Match[str]) -> str:
        """Record drifted maturin version or hashes and rewrite when `write` is True."""
        current_ver = match.group("ver")
        current_block = match.group(0)
        if expected_hashes:
            expected_block = _format_cfl_maturin_block(expected_version, expected_hashes)
        else:
            suffix = current_block.removeprefix(f"maturin=={current_ver}")
            expected_block = f"maturin=={expected_version}{suffix}"

        if current_block != expected_block:
            if current_ver != expected_version:
                mismatches.append((_CFL_MATURIN_REL_PATH, current_ver, expected_version))
            else:
                mismatches.append(
                    (
                        _CFL_MATURIN_REL_PATH,
                        f"{current_ver} (hashes)",
                        f"{expected_version} ({len(expected_hashes)} hashes)",
                    ),
                )

            if write:
                return expected_block

        return current_block

    updated_text = _CFL_MATURIN_BLOCK_RE.sub(_replace, raw_text)
    if write and mismatches:
        target_file.write_text(updated_text, encoding="utf-8")

    return mismatches


def _sync_release_maturin_file(
    project_root: Path,
    expected_version: str,
    *,
    write: bool,
) -> list[tuple[str, str, str]]:
    """Find and optionally update drifted `maturin-version` pins in the release workflow."""
    target_file = project_root / _RELEASE_MATURIN_REL_PATH
    if not target_file.is_file():
        return []

    raw_text = target_file.read_text(encoding="utf-8")
    mismatches: list[tuple[str, str, str]] = []
    expected_token = f"v{expected_version}"

    def _replace(match: re.Match[str]) -> str:
        """Record drifted release-workflow maturin pins and rewrite when `write` is True."""
        lead, current_v, current_ver, suffix = match.groups()
        current_token = f"{current_v}{current_ver}"
        if current_token != expected_token:
            mismatches.append((_RELEASE_MATURIN_REL_PATH, current_token, expected_token))
            if write:
                return f"{lead}{expected_token}{suffix}"

        return match.group(0)

    updated_text = _RELEASE_MATURIN_RE.sub(_replace, raw_text)
    if write and mismatches:
        target_file.write_text(updated_text, encoding="utf-8")

    return mismatches


def _sync_maturin_pins(
    project_root: Path,
    locked_versions: dict[str, str],
    *,
    locked_hashes: dict[str, tuple[str, ...]] | None = None,
    write: bool,
) -> list[tuple[str, str, str]]:
    """Verify and optionally synchronize `maturin` pins and hashes across CFL and release workflows."""
    locked_maturin = locked_versions.get("maturin")
    if locked_maturin is None:
        return []

    expected_hashes = locked_hashes.get("maturin", ()) if locked_hashes is not None else ()
    mismatches = _sync_cfl_maturin_file(
        project_root,
        locked_maturin,
        expected_hashes,
        write=write,
    )
    mismatches.extend(
        _sync_release_maturin_file(project_root, locked_maturin, write=write),
    )
    return mismatches
