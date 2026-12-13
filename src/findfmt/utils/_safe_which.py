"""Safe executable lookup avoiding Windows CWD hijacking and relative PATH entries (#923)."""

from __future__ import annotations

import os
import shutil
from pathlib import PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["safe_which"]


def _which_in_windows_dirs(
    cmd: str,
    abs_dirs: list[str],
    env: Mapping[str, str],
) -> str | None:
    """Resolve ``cmd`` strictly inside absolute Windows directories with PATHEXT expansion."""
    raw_pathext = env.get("PATHEXT") or os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD")
    exts = [ext for ext in raw_pathext.split(";") if ext]
    names = [cmd] if PureWindowsPath(cmd).suffix else [cmd, *(f"{cmd}{ext}" for ext in exts)]
    for directory in abs_dirs:
        base = PureWindowsPath(directory)
        for name in names:
            candidate = shutil.which(str(base / name))
            if candidate is not None:
                return candidate

    return None


def safe_which(cmd: str, env: Mapping[str, str] | None = None) -> str | None:
    """Resolve executable from absolute PATH entries without Windows CWD lookup."""
    path_cls = PureWindowsPath if os.name == "nt" else PurePosixPath
    if path_cls(cmd).name != cmd:
        return shutil.which(cmd)

    active_env = os.environ if env is None else env
    raw_path = active_env.get("PATH")
    if raw_path is None:
        raw_path = os.environ.get("PATH", os.defpath)

    abs_dirs = [entry for entry in raw_path.split(os.pathsep) if entry and path_cls(entry).is_absolute()]
    if not abs_dirs:
        return None

    if os.name == "nt":
        return _which_in_windows_dirs(cmd, abs_dirs, active_env)

    return shutil.which(cmd, path=os.pathsep.join(abs_dirs))
