"""Verify a release tag, fallback versions, and built distribution versions (#327, #609, #623, #841).

The release workflow runs this twice: once before the quality gate to reject anything that is not a
``vMAJOR.MINOR.PATCH`` tag or has out-of-sync fallback versions, and once after ``uv build`` so a
mis-versioned build (for example a ``.devN`` version built from a branch) fails before anything is
published. Maintainers can also pass ``--write`` during release preparation to synchronize fallback
and Cargo versions across ``pyproject.toml``, ``src/findfmt/__init__.py``, ``findfmt_rs/Cargo.toml``,
``findfmt_rs/Cargo.lock``, ``findfmt_rs/fuzz/Cargo.lock``, and ``SECURITY.md``.

Usage:
    python tools/verify_release_version.py --tag v1.2.0 --repo .
    python tools/verify_release_version.py --tag v1.2.0 --write
    python tools/verify_release_version.py --tag v1.2.0 --dist dist
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import zipfile
from email.parser import HeaderParser
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.verify_release_repo import (  # noqa: E402 - repo root added to sys.path for standalone script
    CARGO_LOCK_VERSION_PATTERN,
    CARGO_TOML_VERSION_PATTERN,
    INIT_FALLBACK_PATTERN,
    PYPROJECT_FALLBACK_PATTERN,
    SECURITY_ATTESTATION_PATTERN,
    SECURITY_SUPPORTED_PATTERN,
    TAG_PATTERN,
    check_repo_fallbacks,
    sync_fallback_versions,
    version_from_tag,
)

__all__ = [
    "CARGO_LOCK_VERSION_PATTERN",
    "CARGO_TOML_VERSION_PATTERN",
    "INIT_FALLBACK_PATTERN",
    "PYPROJECT_FALLBACK_PATTERN",
    "REPO_ROOT",
    "SECURITY_ATTESTATION_PATTERN",
    "SECURITY_SUPPORTED_PATTERN",
    "TAG_PATTERN",
    "check",
    "main",
    "sync_fallback_versions",
    "version_from_tag",
]


def _metadata_version(text: str) -> str | None:
    """Return the ``Version`` header from core metadata text, if present."""
    return HeaderParser().parsestr(text).get("Version")


def _wheel_version(path: Path) -> str | None:
    """Return the version declared in a wheel's ``*.dist-info/METADATA``."""
    with zipfile.ZipFile(path) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
        return _metadata_version(zf.read(name).decode("utf-8"))


def _sdist_version(path: Path) -> str | None:
    """Return the version declared in an sdist's top-level ``PKG-INFO``."""
    with tarfile.open(path, "r:gz") as tf:
        member = next(m for m in tf.getmembers() if m.name.count("/") == 1 and m.name.endswith("/PKG-INFO"))
        handle = tf.extractfile(member)
        assert handle is not None
        return _metadata_version(handle.read().decode("utf-8"))


def _verify_archive_version(
    path: Path,
    expected: str,
    reader: Callable[[Path], str | None],
) -> str | None:
    """Return an error string if ``path`` lacks ``Version`` or disagrees with ``expected``."""
    version = reader(path)
    if version is None:
        return f"{path.name}: metadata has no Version header"

    if version != expected:
        return f"{path.name}: built version {version} != tag version {expected}"

    return None


def _check_dist_artifacts(
    dist: Path,
    expected: str,
    *,
    wheels_only: bool = False,
    expect_wheels: int | None = None,
) -> list[str]:
    """Verify all built wheels (and sdist unless ``wheels_only``) in ``dist`` declare ``expected``."""
    errors: list[str] = []
    wheels = sorted(dist.glob("*.whl"))
    if expect_wheels is not None and len(wheels) != expect_wheels:
        errors.append(f"expected {expect_wheels} *.whl in {dist}, found {len(wheels)}")
    elif expect_wheels is None and not wheels:
        errors.append(f"expected at least one *.whl in {dist}, found 0")

    for wheel in wheels:
        err = _verify_archive_version(wheel, expected, _wheel_version)
        if err is not None:
            errors.append(err)

    if wheels_only:
        return errors

    sdists = sorted(dist.glob("*.tar.gz"))
    if len(sdists) != 1:
        errors.append(f"expected exactly one *.tar.gz in {dist}, found {len(sdists)}")
        return errors

    sdist_err = _verify_archive_version(sdists[0], expected, _sdist_version)
    if sdist_err is not None:
        errors.append(sdist_err)

    return errors


def check(
    tag: str,
    dist: Path | None = None,
    repo: Path | None = None,
    *,
    wheels_only: bool = False,
    expect_wheels: int | None = None,
) -> list[str]:
    """Return human-readable validation errors for ``tag``, ``dist``, and ``repo`` declarations."""
    try:
        expected = version_from_tag(tag)
    except ValueError as exc:
        return [str(exc)]

    errors: list[str] = []
    if repo is not None:
        errors.extend(check_repo_fallbacks(repo, expected))

    if dist is not None:
        errors.extend(
            _check_dist_artifacts(
                dist,
                expected,
                wheels_only=wheels_only,
                expect_wheels=expect_wheels,
            ),
        )

    return errors


def main(argv: list[str] | None = None) -> int:
    """Run the check or sync from the command line and return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", required=True, help="release tag, for example v1.2.0")
    parser.add_argument(
        "--dist",
        type=Path,
        help="directory with the built wheel(s) and sdist",
    )
    parser.add_argument(
        "--wheels-only",
        action="store_true",
        help="verify *.whl files only (skipping *.tar.gz check for per-target wheel legs)",
    )
    parser.add_argument(
        "--expect-wheels",
        type=int,
        default=None,
        help="require an exact number of *.whl files in --dist",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        help="repository root to verify or update fallback version declarations",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="update fallback and Cargo versions in the repository for --tag",
    )
    args = parser.parse_args(argv)
    repo = (args.repo or REPO_ROOT) if args.write else args.repo
    if args.write and TAG_PATTERN.fullmatch(args.tag) is not None:
        assert repo is not None
        sync_fallback_versions(args.tag, repo)

    errors = check(
        args.tag,
        args.dist,
        repo,
        wheels_only=args.wheels_only,
        expect_wheels=args.expect_wheels,
    )
    for error in errors:
        sys.stderr.write(f"Error: {error}\n")

    if errors:
        return 1

    scope = f"tag and artifacts in {args.dist}" if args.dist else "tag"
    sys.stdout.write(f"OK: {scope} match version {version_from_tag(args.tag)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
