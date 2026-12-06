"""Descriptor-bound deep-scan path staging and ZIP decompression guards for ``puremagic`` (#114)."""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from collections.abc import Generator

__all__ = ["bound_deep_scan_path"]

_MAX_SPOOL_BYTES = 32 * 1024 * 1024
_MAX_ZIP_SCAN_MEMBER_BYTES = 16 * 1024 * 1024
_MAX_ZIP_ENTRIES = 65_536
_ZIP_INSPECTED_MEMBERS: frozenset[str] = frozenset(
    {
        "[Content_Types].xml",
        "mimetype",
        "docProps/app.xml",
        "version.json",
        "install.rdf",
    },
)
_SAFE_SUFFIX_RE = re.compile(r"^(?:\.[A-Za-z0-9_-]{1,16}){1,2}$")


def _proc_fd_candidate(fd: int) -> Path:
    """Return the Linux procfs magic-link path for open descriptor ``fd``."""
    return Path(f"/proc/self/fd/{fd}")


def _resolve_proc_fd_path(fd: int, expected_stat: os.stat_result) -> Path | None:
    """Return ``/proc/self/fd/<fd>`` when it resolves to the ``expected_stat`` regular file."""
    candidate = _proc_fd_candidate(fd)
    try:
        cand_stat = candidate.stat()
    except OSError:
        return None

    if stat.S_ISREG(cand_stat.st_mode) and (cand_stat.st_dev, cand_stat.st_ino) == (
        expected_stat.st_dev,
        expected_stat.st_ino,
    ):
        return candidate

    return None


def _extract_scan_suffix(path: Path) -> str:
    """Return up to two safe trailing extensions (e.g. ``.cbz``, ``.fb2.zip``) from ``path``."""
    joined = "".join(path.suffixes[-2:]).lower()
    if _SAFE_SUFFIX_RE.fullmatch(joined):
        return joined

    single = path.suffix.lower()
    return single if _SAFE_SUFFIX_RE.fullmatch(single) else ""


def _is_zip_safe_for_deep_scan(stream: BinaryIO) -> bool:
    """Reject ZIP archives whose inspected metadata members exceed safe decompression bounds."""
    try:
        with zipfile.ZipFile(stream) as zf:
            infos = zf.infolist()
    except (zipfile.BadZipFile, NotImplementedError, OSError, ValueError):
        return False

    if len(infos) > _MAX_ZIP_ENTRIES:
        return False

    return not any(
        info.file_size > _MAX_ZIP_SCAN_MEMBER_BYTES
        and (info.filename in _ZIP_INSPECTED_MEMBERS or info.filename.endswith(".fb2"))
        for info in infos
    )


def _is_deep_scan_permitted(probe: bytes, stream: BinaryIO) -> bool:
    """Return ``True`` when deep-scan inspection is enabled and archive bounds pass."""
    if os.getenv("PUREMAGIC_DEEPSCAN") == "0":
        return False

    return not probe.startswith(b"PK\x03\x04") or _is_zip_safe_for_deep_scan(stream)


def _spool_bounded(stream: BinaryIO, dest: Path, max_bytes: int) -> bool:
    """Copy ``stream`` into ``dest`` while enforcing ``max_bytes`` against concurrent growth."""
    stream.seek(0)
    remaining = max_bytes
    with dest.open("wb") as out:
        while chunk := stream.read(min(65_536, remaining + 1)):
            if len(chunk) > remaining:
                return False

            out.write(chunk)
            remaining -= len(chunk)

    return True


def _stage_scan_entry(
    proc_path: Path | None,
    path: Path,
    stream: BinaryIO,
) -> tuple[Path | None, Path | None]:
    """Stage a private descriptor-bound entry, returning ``(None, None)`` if staging fails."""
    try:
        tmp_dir = Path(tempfile.mkdtemp(prefix="findfmt-pm-"))
    except OSError:
        return None, None

    entry = tmp_dir / f"scan{_extract_scan_suffix(path)}"
    try:
        if proc_path is not None:
            entry.symlink_to(proc_path)
        elif not _spool_bounded(stream, entry, _MAX_SPOOL_BYTES):
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return None, None
    except OSError:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None, None

    return tmp_dir, entry


@contextlib.contextmanager
def bound_deep_scan_path(
    fd: int,
    st: os.stat_result,
    path: Path,
    probe: bytes,
    stream: BinaryIO,
) -> Generator[Path | None]:
    """Yield an extension-preserving regular-file path bound to ``fd`` without reopening ``path``."""
    if not _is_deep_scan_permitted(probe, stream) or (
        (proc_path := _resolve_proc_fd_path(fd, st)) is None and st.st_size > _MAX_SPOOL_BYTES
    ):
        yield None
        return

    tmp_dir, entry = _stage_scan_entry(proc_path, path, stream)
    try:
        yield entry
    finally:
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)
