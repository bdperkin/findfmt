"""Wheel/sdist filename parsing and expected backend resolution for tools/smoke_wheel.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

SDIST_PREFIX = "findfmt-"
SDIST_SUFFIX = ".tar.gz"
WHEEL_NAME_FIELDS = 5  # name-version-python-abi-platform.whl


class SmokeError(Exception):
    """A smoke check failed."""


def wheel_version(wheel: Path) -> str:
    """Return the version from a wheel file name (``name-version-tags.whl``)."""
    parts = wheel.name.split("-")
    if wheel.suffix != ".whl" or len(parts) < WHEEL_NAME_FIELDS:
        msg = f"{wheel.name} is not a wheel file name"
        raise SmokeError(msg)

    return parts[1]


def is_pure_python_wheel(wheel: Path) -> bool:
    """Return True when ``wheel`` carries ``none-any`` ABI and platform tags."""
    wheel_version(wheel)
    parts = wheel.stem.split("-")
    return parts[-2] == "none" and parts[-1] == "any"


def sdist_version(sdist: Path) -> str:
    """Return the version from an sdist file name (``findfmt-version.tar.gz``)."""
    name = sdist.name
    if not (name.startswith(SDIST_PREFIX) and name.endswith(SDIST_SUFFIX)):
        msg = f"{name} is not an sdist file name"
        raise SmokeError(msg)

    version = name.removeprefix(SDIST_PREFIX).removesuffix(SDIST_SUFFIX)
    if not version:
        msg = f"{name} is not an sdist file name"
        raise SmokeError(msg)

    return version


def resolve_expected_backend(
    *,
    expect_rust: bool,
    pure_python: bool,
    wheel: Path | None,
) -> str | None:
    """Resolve expected backend (``'rust'``, ``'python'``, or ``None``) from flags and wheel tag."""
    if wheel is not None:
        pure_tag = is_pure_python_wheel(wheel)
        if expect_rust and pure_tag:
            msg = f"{wheel.name} is a pure-Python wheel, but --expect-rust was requested"
            raise SmokeError(msg)

        if pure_python and not pure_tag:
            msg = f"{wheel.name} is a native platform wheel, but --pure-python was requested"
            raise SmokeError(msg)

        return "python" if pure_tag else "rust"

    if expect_rust:
        return "rust"

    if pure_python:
        return "python"

    return None
