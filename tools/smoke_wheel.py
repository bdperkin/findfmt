"""Smoke-test an installed findfmt wheel or sdist in a clean environment (#496, #358, #594).

CI installs the built wheel into a fresh virtual environment on the minimum and maximum supported
Python on Linux, macOS, and Windows (plus the built sdist and pure-Python fallback wheel on Linux),
then runs this script with that environment's interpreter. It checks the installed package, not the
source tree: the version matches the distribution archive, the expected Rust or pure-Python backend
is active, the console scripts run, and user-visible behavior works without a traceback.

Usage:
    smoke_env/bin/python tools/smoke_wheel.py --wheel dist/findfmt-1.4.3-cp311-abi3-linux_x86_64.whl
    pure_env/bin/python tools/smoke_wheel.py --wheel dist-pure/findfmt-1.4.3-py3-none-any.whl --pure-python
    sdist_env/bin/python tools/smoke_wheel.py --sdist dist/findfmt-1.4.3.tar.gz --expect-rust
"""

from __future__ import annotations

import argparse
import gettext
import importlib
import importlib.metadata
import importlib.util
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import findfmt
from findfmt.i18n import _, get_current_translation, set_locale

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.smoke_wheel_archive import (  # noqa: E402 - repo root added to sys.path for standalone script
    SDIST_PREFIX,
    SDIST_SUFFIX,
    WHEEL_NAME_FIELDS,
    SmokeError,
    is_pure_python_wheel,
    resolve_expected_backend,
    sdist_version,
    wheel_version,
)

__all__ = [
    "REPO_ROOT",
    "SDIST_PREFIX",
    "SDIST_SUFFIX",
    "WHEEL_NAME_FIELDS",
    "WRAPPERS",
    "SmokeError",
    "check_backend",
    "check_commands",
    "check_installed",
    "check_translations",
    "is_pure_python_wheel",
    "main",
    "resolve_expected_backend",
    "run",
    "script",
    "sdist_version",
    "wheel_version",
]
WRAPPERS = (
    "findfilefmt",
    "findfilemime",
    "findfiles",
    "findfmt0",
    "findshebang",
    "findsummary",
)


def script(name: str) -> str:
    """Return the path of an installed console script next to this interpreter."""
    found = shutil.which(name, path=sysconfig.get_path("scripts"))
    if found is None:
        msg = f"console script {name!r} is not installed"
        raise SmokeError(msg)

    return found


def run(name: str, *args: str, expect: int = 0) -> str:
    """Run an installed console script and return its standard output.

    Raises:
        SmokeError: On an unexpected exit status, or if a traceback is printed.
    """
    result = subprocess.run(  # noqa: PLW1510 - the exit status is checked below
        [script(name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    command = " ".join([name, *args])
    if "Traceback" in result.stdout + result.stderr:
        msg = f"{command} printed a traceback:\n{result.stderr}"
        raise SmokeError(msg)

    if result.returncode != expect:
        msg = f"{command} exited {result.returncode}, expected {expect}:\n{result.stderr}"
        raise SmokeError(msg)

    return result.stdout


def check_installed(version: str | None, *, allow_source: bool) -> None:
    """Check that findfmt is imported from the environment, with the expected version."""
    location = Path(findfmt.__file__).resolve()
    if not allow_source and location.is_relative_to(REPO_ROOT / "src"):
        msg = f"findfmt was imported from the source tree ({location}), not the installed wheel"
        raise SmokeError(msg)

    installed = importlib.metadata.version("findfmt")
    if version is not None and installed != version:
        msg = f"installed findfmt is {installed}, expected {version}"
        raise SmokeError(msg)

    if installed not in run("findfmt", "--version"):
        msg = f"findfmt --version does not report {installed}"
        raise SmokeError(msg)


def _can_import_rust_ext() -> bool:
    """Return True when ``findfmt._rust_ext`` can be imported as a live module."""
    try:
        module = importlib.import_module("findfmt._rust_ext")
    except ImportError:
        return False

    return module is not None


def _verify_rust_backend() -> None:
    """Assert that ``findfmt._rust_ext`` is installed and active across Python API and CLI."""
    if not _can_import_rust_ext():
        msg = "findfmt._rust_ext is not importable; expected native Rust extension"
        raise SmokeError(msg)

    if not (
        findfmt.is_rust_extension_loaded()
        and findfmt.is_rust_backend_active()
        and findfmt.get_active_backend() == "rust"
    ):
        msg = f"expected active rust backend, got {findfmt.get_active_backend()!r}"
        raise SmokeError(msg)

    if "Backend: rust" not in run("findfmt", "--diagnostics").splitlines():
        msg = "findfmt --diagnostics does not report Backend: rust"
        raise SmokeError(msg)


def _is_rust_ext_present() -> bool:
    """Return True when ``findfmt._rust_ext`` exists on disk or in ``sys.modules`` without loading it."""
    if importlib.util.find_spec("findfmt._rust_ext") is not None:
        return True

    return _can_import_rust_ext()


def _verify_python_backend() -> None:
    """Assert that ``findfmt._rust_ext`` is absent and the pure-Python fallback is active."""
    if _is_rust_ext_present():
        msg = "findfmt._rust_ext is present; expected pure-Python fallback wheel"
        raise SmokeError(msg)

    if (
        findfmt.is_rust_extension_loaded()
        or findfmt.is_rust_backend_active()
        or findfmt.get_active_backend() != "python"
    ):
        msg = f"expected active python fallback backend, got {findfmt.get_active_backend()!r}"
        raise SmokeError(msg)

    if "Backend: python" not in run("findfmt", "--diagnostics").splitlines():
        msg = "findfmt --diagnostics does not report Backend: python"
        raise SmokeError(msg)


def check_backend(expected_backend: str | None) -> None:
    """Verify active backend matches ``expected_backend`` (or CLI diagnostics when unspecified)."""
    if expected_backend == "rust":
        _verify_rust_backend()
        return

    if expected_backend == "python":
        _verify_python_backend()
        return

    active = findfmt.get_active_backend()
    if f"Backend: {active}" not in run("findfmt", "--diagnostics").splitlines():
        msg = f"findfmt --diagnostics does not report Backend: {active}"
        raise SmokeError(msg)


def check_commands(tree: Path) -> None:
    """Run the CLI and every wrapper against a small tree."""
    (tree / "script.py").write_text("print('hi')\n", encoding="utf-8")
    (tree / "blob.bin").write_bytes(b"\0" * 2048)
    run("findfmt", "--help")
    if f"Python: {platform.python_version()}" not in run("findfmt", "--diagnostics"):
        msg = "findfmt --diagnostics does not report the running Python"
        raise SmokeError(msg)

    if run("findfmt", "-t", "python", "-l", str(tree)).split() != ["script.py"]:
        msg = "findfmt -t python did not list exactly script.py"
        raise SmokeError(msg)

    if "[2.0 KiB] blob.bin" not in run("findfmt", "-h", "-l", str(tree)):
        msg = "findfmt -h does not print IEC size labels"
        raise SmokeError(msg)

    run("findfmt", "-t", "no-such-tag", "--exit-status", str(tree), expect=1)
    for wrapper in WRAPPERS:
        run(wrapper, "--help")

    run("findfiles", "-t", "no-such-tag", "--exit-status", str(tree), expect=1)


def check_translations() -> None:
    """Check that the compiled message catalogs shipped in the wheel load."""
    try:
        if set_locale("de") != "de" or not isinstance(
            get_current_translation(),
            gettext.GNUTranslations,
        ):
            msg = "the German message catalog is not installed"
            raise SmokeError(msg)

        if _("not installed") != "nicht installiert":
            msg = "the German message catalog does not translate"
            raise SmokeError(msg)
    finally:
        set_locale("C")


def main(argv: list[str] | None = None) -> int:
    """Run every smoke check and return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    dist_group = parser.add_mutually_exclusive_group()
    dist_group.add_argument(
        "--wheel",
        type=Path,
        help="wheel that was installed (checks its version)",
    )
    dist_group.add_argument(
        "--sdist",
        type=Path,
        help="sdist that was installed (checks its version)",
    )
    backend_group = parser.add_mutually_exclusive_group()
    backend_group.add_argument(
        "--expect-rust",
        action="store_true",
        help="require findfmt._rust_ext to be installed and active",
    )
    backend_group.add_argument(
        "--pure-python",
        action="store_true",
        help="require findfmt._rust_ext to be absent and pure-Python fallback active",
    )
    parser.add_argument(
        "--allow-source",
        action="store_true",
        help="accept findfmt imported from the source tree (development installs)",
    )
    args = parser.parse_args(argv)

    def _expected_version() -> str | None:
        """Extract the expected package version from --wheel or --sdist when given."""
        if args.wheel is not None:
            return wheel_version(args.wheel)

        if args.sdist is not None:
            return sdist_version(args.sdist)

        return None

    with tempfile.TemporaryDirectory() as tree:
        checks: list[tuple[str, Callable[[], None]]] = [
            (
                "installed package",
                lambda: check_installed(
                    _expected_version(),
                    allow_source=args.allow_source,
                ),
            ),
            (
                "backend",
                lambda: check_backend(
                    resolve_expected_backend(
                        expect_rust=args.expect_rust,
                        pure_python=args.pure_python,
                        wheel=args.wheel,
                    ),
                ),
            ),
            ("console scripts", lambda: check_commands(Path(tree))),
            ("translations", check_translations),
        ]
        try:
            for name, check in checks:
                check()
                print(f"ok: {name}")
        except SmokeError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1

    print(f"findfmt wheel smoke test passed on Python {platform.python_version()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
