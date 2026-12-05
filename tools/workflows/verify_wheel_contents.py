"""Verify wheel archive contents while allowing auditwheel `findfmt.libs/` on musllinux (#598)."""

from __future__ import annotations

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

AUDITWHEEL_LIBS_PREFIX = "findfmt.libs/"
MUSLLINUX_TAG_SUBSTRING = "musllinux"


def _parse_args(argv: Sequence[str] | None = None) -> Path:
    """Parse CLI arguments and return the target wheel directory path."""
    parser = argparse.ArgumentParser(
        prog="python3 tools/workflows/verify_wheel_contents.py",
        description=(
            "Run strict check-wheel-contents across wheels in a directory, allowing "
            "auditwheel's findfmt.libs/ shared-library directory only on musllinux wheels."
        ),
    )
    parser.add_argument("dist_dir", type=Path, help="Directory containing built *.whl archives.")
    ns = parser.parse_args(list(argv) if argv is not None else None)
    return Path(str(ns.dist_dir))


def _has_auditwheel_libs(wheel_path: Path) -> bool:
    """Return True when `wheel_path` contains an auditwheel-vendored `findfmt.libs/` entry."""
    with zipfile.ZipFile(wheel_path) as zf:
        return any(name.startswith(AUDITWHEEL_LIBS_PREFIX) for name in zf.namelist())


def build_check_command(wheel_path: Path) -> list[str]:
    """Build the `check_wheel_contents` command line for `wheel_path`."""
    base = [sys.executable, "-m", "check_wheel_contents", "--no-config"]
    if MUSLLINUX_TAG_SUBSTRING in wheel_path.name and _has_auditwheel_libs(wheel_path):
        return [*base, "--toplevel", "findfmt,findfmt.libs", "--ignore", "W010", str(wheel_path)]

    return [*base, str(wheel_path)]


def verify_wheels_in_dir(dist_dir: Path) -> int:
    """Verify every `*.whl` archive in `dist_dir` and return 0 only when all succeed."""
    wheels = sorted(dist_dir.glob("*.whl")) if dist_dir.is_dir() else []
    if not wheels:
        sys.stderr.write(f"::error::No wheel files found in {dist_dir}\n")
        return 1

    failed = False
    for wheel_path in wheels:
        proc = subprocess.run(build_check_command(wheel_path), check=False)
        if proc.returncode != 0:
            failed = True

    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for wheel content verification."""
    return verify_wheels_in_dir(_parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
