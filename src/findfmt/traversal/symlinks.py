"""Symlink cycle tracking and resolution utilities."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["init_visited_dirs", "should_skip_symlink_dir"]


class _VisitedDirSet(set["Path"]):
    """``set[Path]`` carrying a companion POSIX ``(st_dev, st_ino)`` set for bind-mount cycles."""

    __slots__ = ("inodes",)

    def __init__(self) -> None:
        super().__init__()
        self.inodes: set[tuple[int, int]] = set()


def _dir_inode_key(path: Path) -> tuple[int, int] | None:
    """Return ``(st_dev, st_ino)`` for ``path`` when non-zero inode identity is available."""
    with contextlib.suppress(OSError, RuntimeError):
        st = path.stat()
        if st.st_ino != 0:
            return (st.st_dev, st.st_ino)

    return None


def init_visited_dirs(
    root: Path,
    *,
    follow_symlinks: bool,
    visited: set[Path] | None,
) -> set[Path] | None:
    """Initialize or reuse the tracking set for visited directories."""
    if not follow_symlinks or visited is not None:
        return visited

    active = _VisitedDirSet()
    with contextlib.suppress(OSError, RuntimeError):
        active.add(root.resolve())

    inode_key = _dir_inode_key(root)
    if inode_key is not None:
        active.inodes.add(inode_key)

    return active


def _mark_inode_if_new(subdir: Path, visited: set[Path]) -> bool:
    """Return True if ``subdir``'s POSIX inode is already tracked in ``visited``; else record it."""
    if not isinstance(visited, _VisitedDirSet):
        return False

    inode_key = _dir_inode_key(subdir)
    if inode_key is None:
        return False

    if inode_key in visited.inodes:
        return True

    visited.inodes.add(inode_key)
    return False


def should_skip_symlink_dir(
    subdir: Path,
    *,
    follow_symlinks: bool,
    visited: set[Path] | None,
) -> bool:
    """Determine whether a directory should be skipped to break symlink or bind-mount loops."""
    if not (follow_symlinks and visited is not None):
        return False

    try:
        resolved = subdir.resolve()
    except (OSError, RuntimeError):
        return True

    if resolved in visited or _mark_inode_if_new(subdir, visited):
        return True

    visited.add(resolved)
    return False
