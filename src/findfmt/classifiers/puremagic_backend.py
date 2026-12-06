"""Optional pure-Python ``puremagic`` deep magic-signature classifier backend (#114)."""

from __future__ import annotations

import importlib
import io
import os
import stat
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, Protocol, cast

import identify.identify as identify_engine

from findfmt.classifiers._inspection import _check_executable
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.exceptions import (
    MissingClassifierDependencyError,
    UnsupportedClassifierRuntimeError,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from findfmt.classifiers.identify_backend import InspectionState

__all__ = [
    "PUREMAGIC_MIN_PYTHON",
    "classify_state_with_puremagic",
    "classify_with_puremagic",
    "ensure_puremagic_available",
    "get_python_version_pair",
]

PUREMAGIC_MIN_PYTHON: tuple[int, int] = (3, 12)
_PROBE_HEADER_BYTES = 2048
_FALLBACK_BUFFER_BYTES = 36870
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


class _PureMagicMatch(Protocol):
    """Structural protocol for a ``puremagic.PureMagicWithConfidence`` match record."""

    @property
    def extension(self) -> str:
        """Matched file extension (with or without a leading dot, e.g. ``'.docx'``)."""

    @property
    def mime_type(self) -> str:
        """Matched MIME type string (``type/subtype``) or empty string."""


class _PureMagicModule(Protocol):
    """Structural protocol for the optional ``puremagic`` v2+ Python package."""

    @property
    def magic_stream(
        self,
    ) -> Callable[[BinaryIO, Path | str | None], Sequence[_PureMagicMatch]]:
        """Callable inspecting a binary stream (plus optional path for deep scanners)."""


def get_python_version_pair() -> tuple[int, int]:
    """Return the active Python interpreter ``(major, minor)`` version tuple."""
    return (sys.version_info.major, sys.version_info.minor)


def ensure_puremagic_available() -> _PureMagicModule:
    """Validate Python ``>=3.12`` and import the optional ``puremagic`` package.

    Returns:
        Loaded ``puremagic`` module satisfying ``_PureMagicModule``.

    Raises:
        UnsupportedClassifierRuntimeError: When running on Python ``<3.12``.
        MissingClassifierDependencyError: When ``puremagic`` is not installed or invalid.
    """
    major, minor = get_python_version_pair()
    if (major, minor) < PUREMAGIC_MIN_PYTHON:
        min_str = f"{PUREMAGIC_MIN_PYTHON[0]}.{PUREMAGIC_MIN_PYTHON[1]}"
        raise UnsupportedClassifierRuntimeError(
            ClassifierBackend.PUREMAGIC.value,
            min_python=min_str,
            current_python=f"{major}.{minor}",
        )

    try:
        module = importlib.import_module("puremagic")
    except ImportError as exc:
        raise MissingClassifierDependencyError(
            ClassifierBackend.PUREMAGIC.value,
            package="puremagic",
            extra="puremagic",
        ) from exc

    if not callable(getattr(module, "magic_stream", None)):
        raise MissingClassifierDependencyError(
            ClassifierBackend.PUREMAGIC.value,
            package="puremagic",
            extra="puremagic",
        )

    return cast("_PureMagicModule", module)


def _resolve_bound_scan_path(
    fd: int,
    expected_stat: os.stat_result,
    fallback_path: Path,
) -> Path | None:
    """Resolve an fd-bound path on POSIX so deep scanners never reopen an unverified pathname."""
    for prefix in ("/proc/self/fd", "/dev/fd"):
        candidate = Path(f"{prefix}/{fd}")
        try:
            cand_stat = candidate.stat()
        except OSError:
            continue

        if stat.S_ISREG(cand_stat.st_mode) and (cand_stat.st_dev, cand_stat.st_ino) == (
            expected_stat.st_dev,
            expected_stat.st_ino,
        ):
            return candidate

    return fallback_path if os.name != "posix" else None


def _is_zip_safe_for_deep_scan(stream: BinaryIO) -> bool:
    """Reject ZIP archives whose inspected metadata members exceed safe decompression bounds."""
    try:
        with zipfile.ZipFile(stream) as zf:
            infos = zf.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return False

    if len(infos) > _MAX_ZIP_ENTRIES:
        return False

    return not any(
        info.file_size > _MAX_ZIP_SCAN_MEMBER_BYTES
        and (info.filename in _ZIP_INSPECTED_MEMBERS or info.filename.endswith(".fb2"))
        for info in infos
    )


def _select_deep_scan_path(
    fd: int,
    st: os.stat_result,
    path: Path,
    probe: bytes,
    stream: BinaryIO,
) -> Path | None:
    """Return an fd-bound deep-scan path when safe, or ``None`` for stream-only matching."""
    scan_path = _resolve_bound_scan_path(fd, st, path)
    if scan_path is not None and probe.startswith(b"PK\x03\x04") and not _is_zip_safe_for_deep_scan(stream):
        return None

    return scan_path


def _scan_opened_fd(
    fd: int,
    st: os.stat_result,
    path: Path,
    puremagic_mod: _PureMagicModule,
) -> tuple[Sequence[_PureMagicMatch], bytes, os.stat_result | None]:
    """Read header probe and execute ``puremagic.magic_stream`` against opened ``fd``."""
    with os.fdopen(fd, "rb") as stream:
        try:
            probe = stream.read(_PROBE_HEADER_BYTES)
        except OSError:
            return (), b"", None

        if not probe:
            return (), b"", st

        scan_path = _select_deep_scan_path(fd, st, path, probe, stream)
        try:
            stream.seek(0)
            matches = puremagic_mod.magic_stream(stream, scan_path)
        except (LookupError, ValueError, OSError):
            return (), probe, st

    return matches, probe, st


def _open_regular_stream_and_probe(
    path: Path,
    puremagic_mod: _PureMagicModule,
) -> tuple[Sequence[_PureMagicMatch], bytes, os.stat_result | None]:
    """Open ``path`` non-blocking, verify ``S_ISREG`` via ``fstat``, and run ``magic_stream``."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return (), b"", None

    try:
        st = os.fstat(fd)
    except OSError:
        os.close(fd)
        return (), b"", None

    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        return (), b"", st

    return _scan_opened_fd(fd, st, path, puremagic_mod)


def _build_puremagic_outcome(
    matches: Sequence[_PureMagicMatch],
    probe: bytes,
    base_tags: set[str],
) -> ClassificationOutcome:
    """Convert ``puremagic`` candidate matches into a normalized ``ClassificationOutcome``."""
    if not matches:
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    best = matches[0]
    raw_ext = best.extension.strip().lstrip(".").lower()
    raw_mime = (best.mime_type or "").strip()
    if getattr(best, "byte_match", None) == b"" or (
        not raw_ext and raw_mime.lower() in {"", "application/octet-stream"}
    ):
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    tags = set(base_tags)
    tags.add("text" if identify_engine.is_text(io.BytesIO(probe)) else "binary")
    if raw_ext:
        tags.add(raw_ext)
        if "." in raw_ext:
            tags.add(raw_ext.rsplit(".", 1)[-1])

    mime_val = raw_mime or None
    tags.update(mime_tags_for_type(mime_val))
    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_val,
        shebang=None,
    )


def classify_with_puremagic(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via ``puremagic`` header/footer and deep container inspection.

    Verifies regular-file status via non-blocking ``O_NONBLOCK`` + ``fstat`` before reading
    streams so named pipes (FIFOs) never block, falling back to ``ctx.read_header`` for
    synthetic in-memory contexts. Honors ``PUREMAGIC_DEEPSCAN=0`` when callers opt out of
    deep container/text scanners.
    """
    puremagic_mod = ensure_puremagic_available()
    base_tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    if not (ctx.exists and ctx.is_file):
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    matches, probe, opened_stat = _open_regular_stream_and_probe(ctx.path, puremagic_mod)
    if opened_stat is None:
        fallback_buf = ctx.read_header(_FALLBACK_BUFFER_BYTES)
        if fallback_buf:
            probe = fallback_buf[:_PROBE_HEADER_BYTES]
            try:
                matches = puremagic_mod.magic_stream(io.BytesIO(fallback_buf), None)
            except (LookupError, ValueError, OSError):
                matches = ()
    else:
        is_reg = stat.S_ISREG(opened_stat.st_mode)
        base_tags = structural_file_tags(
            exists=ctx.exists,
            is_file=is_reg,
            is_symlink=ctx.is_symlink,
            is_executable=_check_executable(ctx.path, exists=is_reg, stat_result=opened_stat),
        )
        if not is_reg:
            return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    return _build_puremagic_outcome(matches, probe, base_tags)


def classify_state_with_puremagic(state: InspectionState) -> ClassificationOutcome:
    """Classify mutable ``InspectionState`` via ``puremagic`` while caching probe metadata."""
    puremagic_mod = ensure_puremagic_available()
    if state.exists and state.is_file and state.follow_target:
        matches, probe, opened_stat = _open_regular_stream_and_probe(state.path, puremagic_mod)
        state.record_opened_header(probe, opened_stat, _PROBE_HEADER_BYTES)
    else:
        matches, probe = (), b""

    base_tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    return _build_puremagic_outcome(matches, probe, base_tags)
