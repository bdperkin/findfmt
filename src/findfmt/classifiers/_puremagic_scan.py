"""Descriptor-bound deep-scan path staging and ZIP decompression guards for ``puremagic`` (#114)."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import stat
import struct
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
_MAX_ZIP_CD_BYTES = 4 * 1024 * 1024
_EOCD_MIN_BYTES = 22
_EOCD_MAX_TAIL_BYTES = _EOCD_MIN_BYTES + 65_535
_EOCD_SIG = b"PK\x05\x06"
_EOCD64_LOCATOR_SIG = b"PK\x06\x07"
_EOCD64_SIG = b"PK\x06\x06"
_EOCD64_LOCATOR_BYTES = 20
_EOCD64_MIN_BYTES = 56
_U16_MAX = 0xFFFF
_U32_MAX = 0xFFFFFFFF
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


def _is_zip64_eocd_bounded(stream: BinaryIO, eocd_offset: int) -> bool:
    """Validate ZIP64 EOCD entry count and central-directory size before ``zipfile.ZipFile``."""
    loc_off = eocd_offset - _EOCD64_LOCATOR_BYTES
    if loc_off < 0:
        return False

    try:
        stream.seek(loc_off)
        locator = stream.read(_EOCD64_LOCATOR_BYTES)
        if len(locator) < _EOCD64_LOCATOR_BYTES or locator[:4] != _EOCD64_LOCATOR_SIG:
            return False

        (eocd64_off,) = struct.unpack_from("<Q", locator, 8)
        stream.seek(eocd64_off)
        eocd64 = stream.read(_EOCD64_MIN_BYTES)
        stream.seek(0)
    except OSError:
        return False

    if len(eocd64) < _EOCD64_MIN_BYTES or eocd64[:4] != _EOCD64_SIG:
        return False

    total_entries, cd_size = struct.unpack_from("<QQ", eocd64, 32)
    return total_entries <= _MAX_ZIP_ENTRIES and cd_size <= _MAX_ZIP_CD_BYTES


def _is_zip_eocd_bounded(stream: BinaryIO) -> bool:
    """Pre-check ZIP/ZIP64 EOCD entry count and central-directory size before ``zipfile.ZipFile``."""
    try:
        stream_len = stream.seek(0, io.SEEK_END)
        if stream_len < _EOCD_MIN_BYTES:
            return False

        tail_len = min(stream_len, _EOCD_MAX_TAIL_BYTES)
        tail_start = stream_len - tail_len
        stream.seek(tail_start)
        tail = stream.read(tail_len)
        stream.seek(0)
    except OSError:
        return False

    pos = tail.rfind(_EOCD_SIG)
    if pos < 0 or len(tail) - pos < _EOCD_MIN_BYTES:
        return False

    total_entries, cd_size = struct.unpack_from("<HI", tail, pos + 10)
    has_zip64_loc = (
        pos >= _EOCD64_LOCATOR_BYTES and tail[pos - _EOCD64_LOCATOR_BYTES : pos - 16] == _EOCD64_LOCATOR_SIG
    )
    if has_zip64_loc or total_entries == _U16_MAX or cd_size == _U32_MAX:
        return _is_zip64_eocd_bounded(stream, tail_start + pos)

    return total_entries <= _MAX_ZIP_ENTRIES and cd_size <= _MAX_ZIP_CD_BYTES


def _is_zip_safe_for_deep_scan(stream: BinaryIO) -> bool:
    """Reject ZIP archives whose central directory or inspected members exceed safe bounds."""
    if not _is_zip_eocd_bounded(stream):
        return False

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


def _populate_scan_entry(
    tmp_dir: Path,
    proc_path: Path | None,
    path: Path,
    stream: BinaryIO,
) -> Path | None:
    """Populate ``tmp_dir`` with a descriptor-bound entry, returning ``None`` on ``OSError``."""
    entry = tmp_dir / f"scan{_extract_scan_suffix(path)}"
    try:
        if proc_path is not None:
            entry.symlink_to(proc_path)
        elif not _spool_bounded(stream, entry, _MAX_SPOOL_BYTES):
            entry.unlink(missing_ok=True)
            return None
    except OSError:
        entry.unlink(missing_ok=True)
        return None

    return entry


@contextlib.contextmanager
def bound_deep_scan_path(
    fd: int,
    st: os.stat_result,
    path: Path,
    probe: bytes,
    stream: BinaryIO,
) -> Generator[Path | None]:
    """Yield an extension-preserving regular-file path bound to ``fd`` without reopening ``path``."""
    if st.st_size > _MAX_SPOOL_BYTES or not _is_deep_scan_permitted(probe, stream):
        yield None
        return

    proc_path = _resolve_proc_fd_path(fd, st)
    try:
        tmp_dir = Path(tempfile.mkdtemp(prefix="findfmt-pm-"))
    except OSError:
        yield None
        return

    try:
        yield _populate_scan_entry(tmp_dir, proc_path, path, stream)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
