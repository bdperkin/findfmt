"""Filesystem device boundary resolution and validation utilities."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import os
    from collections.abc import Callable
    from pathlib import Path

__all__ = ["check_device_boundary", "resolve_device"]


def check_device_boundary(
    path: Path,
    root_dev: int | None,
    *,
    entry: os.DirEntry[str] | None = None,
    follow_symlinks: bool = True,
) -> bool:
    """Check whether a path resides on the designated root filesystem device."""
    if root_dev is None:
        return True

    with contextlib.suppress(OSError, RuntimeError):
        st = (
            entry.stat(follow_symlinks=follow_symlinks)
            if entry is not None
            else path.stat(follow_symlinks=follow_symlinks)
        )
        dev = st.st_dev or path.stat(follow_symlinks=follow_symlinks).st_dev
        return dev == root_dev

    return False


def resolve_device(
    root: Path,
    *,
    one_file_system: bool,
    root_dev: int | None,
) -> int | None:
    """Resolve the active filesystem device identifier for traversal."""
    if one_file_system:
        with contextlib.suppress(OSError, RuntimeError):
            return root_dev if root_dev is not None else root.stat().st_dev

    return None


def _resolve_device_strict(
    root: Path,
    *,
    one_file_system: bool,
    root_dev: int | None,
    on_error: Callable[[OSError], None] | None = None,
) -> tuple[int | None, bool]:
    """Resolve root device ID failing closed via ``on_error`` when ``-x`` cannot stat root."""
    if not one_file_system:
        return None, True

    if root_dev is not None:
        return root_dev, True

    try:
        return root.stat().st_dev, True
    except (OSError, RuntimeError) as err:
        if isinstance(err, OSError) and on_error is not None:
            if not err.filename:
                err.filename = str(root)

            on_error(err)

        return None, False
