"""Repository fallback, Cargo, and SECURITY.md version checks/synchronization."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TAG_PATTERN = re.compile(r"v(\d+\.\d+\.\d+)")
PYPROJECT_FALLBACK_PATTERN = re.compile(
    r'^(version\.fallback-version\s*=\s*")([^"]+)(")',
    re.MULTILINE,
)
INIT_FALLBACK_PATTERN = re.compile(
    r'^(_FALLBACK_VERSION(?:\s*:\s*str)?\s*=\s*")([^"]+)(")',
    re.MULTILINE,
)
SECURITY_SUPPORTED_PATTERN = re.compile(
    r"^(\|\s*)(\d+\.\d+\.x)(\s*\|\s*:white_check_mark:\s*\|\s*\n\|\s*<\s*)(\d+\.\d+\.0)(\s*\|\s*:x:\s*\|)",
    re.MULTILINE,
)
SECURITY_ATTESTATION_PATTERN = re.compile(
    r"(ghcr\.io/bdperkin/findfmt:)(\d+\.\d+\.\d+)",
)
CARGO_TOML_VERSION_PATTERN = re.compile(
    r'^(\[package\]\n(?:(?!\[)[^\n]*\n)*?version\s*=\s*")([^"]+)(")',
    re.MULTILINE,
)
CARGO_LOCK_VERSION_PATTERN = re.compile(
    r'^(\[\[package\]\]\nname\s*=\s*"findfmt_rs"\nversion\s*=\s*")([^"]+)(")',
    re.MULTILINE,
)


def version_from_tag(tag: str) -> str:
    """Return the version for a ``vMAJOR.MINOR.PATCH`` release tag or raise ``ValueError``."""
    match = TAG_PATTERN.fullmatch(tag)
    if match is None:
        msg = f"release tag {tag!r} is not a vMAJOR.MINOR.PATCH tag"
        raise ValueError(msg)

    return str(match.group(1))


def _extract_fallback(path: Path, pattern: re.Pattern[str]) -> str | None:
    """Return the fallback version matched by ``pattern`` in ``path``, if present."""
    match = pattern.search(path.read_text(encoding="utf-8"))
    return str(match.group(2)) if match is not None else None


def _version_series(version: str) -> tuple[str, str]:
    """Return ``(major.minor.x, major.minor.0)`` for a ``MAJOR.MINOR.PATCH`` version."""
    major, minor, _ = version.split(".")
    return f"{major}.{minor}.x", f"{major}.{minor}.0"


def _check_security_versions(repo: Path, expected: str) -> list[str]:
    """Verify ``SECURITY.md`` supported version series if ``SECURITY.md`` exists in ``repo``."""
    security_path = repo / "SECURITY.md"
    if not security_path.is_file():
        return []

    expected_series, expected_floor = _version_series(expected)
    text = security_path.read_text(encoding="utf-8")
    match = SECURITY_SUPPORTED_PATTERN.search(text)
    if match is None:
        return ["SECURITY.md: missing Supported Versions table"]

    actual_series, actual_floor = str(match.group(2)), str(match.group(4))
    errors: list[str] = []
    if actual_series != expected_series:
        errors.append(
            f"SECURITY.md: supported version series {actual_series} != expected {expected_series}",
        )

    if actual_floor != expected_floor:
        errors.append(
            f"SECURITY.md: unsupported version floor {actual_floor} != expected {expected_floor}",
        )

    return errors


def _check_cargo_versions(repo: Path, expected: str) -> list[str]:
    """Verify ``findfmt_rs`` Cargo manifest and lockfiles match ``expected`` when present."""
    targets = (
        (
            "findfmt_rs/Cargo.toml",
            repo / "findfmt_rs" / "Cargo.toml",
            CARGO_TOML_VERSION_PATTERN,
        ),
        (
            "findfmt_rs/Cargo.lock",
            repo / "findfmt_rs" / "Cargo.lock",
            CARGO_LOCK_VERSION_PATTERN,
        ),
        (
            "findfmt_rs/fuzz/Cargo.lock",
            repo / "findfmt_rs" / "fuzz" / "Cargo.lock",
            CARGO_LOCK_VERSION_PATTERN,
        ),
    )
    errors: list[str] = []
    for rel_path, path, pattern in targets:
        if not path.is_file():
            continue

        actual = _extract_fallback(path, pattern)
        if actual is None:
            errors.append(f"{rel_path}: missing package version declaration")
        elif actual != expected:
            errors.append(
                f"{rel_path}: package version {actual} != expected {expected}",
            )

    return errors


def check_repo_fallbacks(repo: Path, expected: str) -> list[str]:
    """Verify fallback and crate version declarations in ``repo`` match ``expected``."""
    expected_fallback = f"{expected}.dev0"
    targets = {
        "pyproject.toml": (repo / "pyproject.toml", PYPROJECT_FALLBACK_PATTERN),
        "src/findfmt/__init__.py": (
            repo / "src" / "findfmt" / "__init__.py",
            INIT_FALLBACK_PATTERN,
        ),
    }
    errors: list[str] = []
    for rel_path, (path, pattern) in targets.items():
        actual = _extract_fallback(path, pattern)
        if actual is None:
            errors.append(f"{rel_path}: missing fallback version declaration")
        elif actual != expected_fallback:
            errors.append(
                f"{rel_path}: fallback version {actual} != expected {expected_fallback}",
            )

    errors.extend(_check_cargo_versions(repo, expected))
    errors.extend(_check_security_versions(repo, expected))
    return errors


def sync_fallback_versions(tag: str, repo: Path = REPO_ROOT) -> None:
    """Update fallback and crate version declarations in ``repo`` for ``tag``."""
    expected = version_from_tag(tag)
    expected_fallback = f"{expected}.dev0"
    targets = (
        (repo / "pyproject.toml", PYPROJECT_FALLBACK_PATTERN, expected_fallback),
        (
            repo / "src" / "findfmt" / "__init__.py",
            INIT_FALLBACK_PATTERN,
            expected_fallback,
        ),
        (repo / "findfmt_rs" / "Cargo.toml", CARGO_TOML_VERSION_PATTERN, expected),
        (repo / "findfmt_rs" / "Cargo.lock", CARGO_LOCK_VERSION_PATTERN, expected),
        (
            repo / "findfmt_rs" / "fuzz" / "Cargo.lock",
            CARGO_LOCK_VERSION_PATTERN,
            expected,
        ),
    )
    for path, pattern, target_ver in targets:
        if not path.is_file():
            continue

        text = path.read_text(encoding="utf-8")
        updated = pattern.sub(rf"\g<1>{target_ver}\g<3>", text, count=1)
        path.write_text(updated, encoding="utf-8")

    security_path = repo / "SECURITY.md"
    if security_path.is_file():
        expected_series, expected_floor = _version_series(expected)
        sec_text = security_path.read_text(encoding="utf-8")
        sec_text = SECURITY_SUPPORTED_PATTERN.sub(
            rf"\g<1>{expected_series}\g<3>{expected_floor}\g<5>",
            sec_text,
            count=1,
        )
        sec_text = SECURITY_ATTESTATION_PATTERN.sub(rf"\g<1>{expected}", sec_text)
        security_path.write_text(sec_text, encoding="utf-8")
