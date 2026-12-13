"""Bounded non-blocking regular-file reader for ignore specs and Git pointers (#925)."""

from __future__ import annotations

import os
import stat
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

__all__: list[str] = []

MAX_IGNORE_FILE_BYTES = 4 * 1024 * 1024
MAX_GIT_POINTER_BYTES = 64 * 1024
_READ_CHUNK_BYTES = 65_536


def read_regular_file_bounded(
    path: Path,
    *,
    max_bytes: int = MAX_IGNORE_FILE_BYTES,
) -> bytes | None:
    """Open ``path`` non-blocking, verify ``S_ISREG`` via ``fstat``, and read at most ``max_bytes``."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return None

    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
            return None

        chunks: list[bytes] = []
        remaining = max_bytes
        while True:
            chunk = os.read(fd, min(_READ_CHUNK_BYTES, remaining + 1))
            if not chunk:
                break

            if len(chunk) > remaining:
                return None

            chunks.append(chunk)
            remaining -= len(chunk)

        return b"".join(chunks)
    except OSError:
        return None
    finally:
        os.close(fd)
