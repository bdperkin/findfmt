"""Optional Rust ``magika`` AI-powered text/code content backend and Python fallback (#814)."""

from __future__ import annotations

import importlib
import os
import stat
import threading
from contextvars import ContextVar
from typing import TYPE_CHECKING

from findfmt.classifiers._inspection import _check_executable
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierContext,
    mime_tags_for_type,
    structural_file_tags,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from findfmt.classifiers.identify_backend import InspectionState

    RustMagikaBufferHook = Callable[[bytes], tuple[str, str, list[str], bool] | None]
    RustMagikaPathHook = Callable[[Path | str], tuple[str, str, list[str], bool] | None]

__all__ = [
    "ACTIVE_RUST_MAGIKA_BUFFER",
    "ACTIVE_RUST_MAGIKA_PATH",
    "MagikaTuple",
    "classify_state_with_magika",
    "classify_with_magika",
    "is_generic_magika_prediction",
    "is_python_magika_installed",
    "reset_python_magika_cache",
]
MagikaTuple = tuple[str, str, list[str], bool]
_PROBE_REFRESH_BYTES: int = 2048
_SYNTHETIC_MAGIKA_BYTES: int = 65_536
_GENERIC_MAGIKA_LABELS: frozenset[str] = frozenset(
    {"", "txt", "unknown", "empty", "undefined", "unsupported", "directory", "symlink"},
)
_GENERIC_MAGIKA_MIMES: frozenset[str] = frozenset(
    {
        "",
        "text/plain",
        "application/octet-stream",
        "inode/x-empty",
        "inode/directory",
        "inode/symlink",
    },
)
ACTIVE_RUST_MAGIKA_BUFFER: ContextVar[Callable[[bytes], MagikaTuple | None] | None] = ContextVar(
    "ACTIVE_RUST_MAGIKA_BUFFER",
    default=None,
)
ACTIVE_RUST_MAGIKA_PATH: ContextVar[Callable[[Path | str], MagikaTuple | None] | None] = ContextVar(
    "ACTIVE_RUST_MAGIKA_PATH",
    default=None,
)
_CACHED_PY_MAGIKA: list[tuple[object, object]] = []
_CACHED_PY_MAGIKA_LOCK = threading.Lock()


def reset_python_magika_cache() -> None:
    """Clear the cached Python ``magika.Magika`` client instance."""
    with _CACHED_PY_MAGIKA_LOCK:
        _CACHED_PY_MAGIKA.clear()


def is_generic_magika_prediction(label: str, mime_type: str) -> bool:
    """Return True when ``(label, mime_type)`` represents a generic or low-confidence catch-all."""
    return (
        label.strip().lower() in _GENERIC_MAGIKA_LABELS or mime_type.strip().lower() in _GENERIC_MAGIKA_MIMES
    )


def is_python_magika_installed() -> bool:
    """Return True when the optional Python ``magika`` package is importable."""
    try:
        mod = importlib.import_module("magika")
    except ImportError:
        return False

    return callable(getattr(mod, "Magika", None))


def _get_python_magika_client() -> object | None:
    """Instantiate and cache ``magika.Magika()`` when installed in the Python environment."""
    try:
        mod = importlib.import_module("magika")
    except ImportError:
        return None

    magika_cls = getattr(mod, "Magika", None)
    if not callable(magika_cls):
        return None

    with _CACHED_PY_MAGIKA_LOCK:
        if _CACHED_PY_MAGIKA and _CACHED_PY_MAGIKA[0][0] is magika_cls:
            return _CACHED_PY_MAGIKA[0][1]

        try:
            client = magika_cls()
        except (OSError, RuntimeError, ValueError):
            return None

        _CACHED_PY_MAGIKA.clear()
        _CACHED_PY_MAGIKA.append((magika_cls, client))
        return client


def _normalize_python_magika_result(result: object) -> MagikaTuple | None:
    """Extract ``(mime_type, label, extensions, is_text)`` from a Python ``MagikaResult``."""
    if not getattr(result, "ok", True):
        return None

    info = getattr(result, "output", None)
    if info is None:
        info = getattr(result, "info", None)

    if info is None:
        return None

    raw_label = str(getattr(info, "label", "") or getattr(info, "ct_label", "")).strip()
    raw_mime = str(getattr(info, "mime_type", "")).strip()
    if is_generic_magika_prediction(raw_label, raw_mime):
        return None

    raw_exts = getattr(info, "extensions", ()) or ()
    extensions = [cleaned for item in raw_exts if (cleaned := str(item).strip().lstrip(".").lower())]
    is_text = bool(getattr(info, "is_text", raw_mime.lower().startswith("text/")))
    return (raw_mime, raw_label.lower(), extensions, is_text)


def _predict_python_magika_bytes(data: bytes) -> MagikaTuple | None:
    """Run Python ``magika.Magika.identify_bytes`` on a non-empty byte buffer."""
    if not data:
        return None

    client = _get_python_magika_client()
    identify_bytes = getattr(client, "identify_bytes", None)
    if not callable(identify_bytes):
        return None

    try:
        raw_res = identify_bytes(data)
    except (OSError, RuntimeError, ValueError):
        return None

    return _normalize_python_magika_result(raw_res)


def _open_regular_magika_fd(
    path: Path,
    *,
    follow_symlinks: bool = False,
) -> tuple[int | None, os.stat_result | None]:
    """Open ``path`` non-blocking and return ``(fd, stat_result)`` only for regular files."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    if not follow_symlinks:
        flags |= getattr(os, "O_NOFOLLOW", 0)

    try:
        fd = os.open(path, flags)
    except OSError:
        return None, None

    try:
        st = os.fstat(fd)
    except OSError:
        os.close(fd)
        return None, None

    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        return None, st

    return fd, st


def _predict_python_magika_path(
    path: Path,
    *,
    follow_symlinks: bool = False,
) -> tuple[MagikaTuple | None, bytes, os.stat_result | None]:
    """Open ``path`` non-blocking, verify ``S_ISREG`` via ``fstat``, and classify via Python ``magika``."""
    fd, st = _open_regular_magika_fd(path, follow_symlinks=follow_symlinks)
    if fd is None:
        return None, b"", st

    with os.fdopen(fd, "rb") as stream:
        try:
            probe = stream.read(_PROBE_REFRESH_BYTES)
        except OSError:
            return None, b"", None

        if not probe:
            return None, b"", st

        client = _get_python_magika_client()
        identify_stream = getattr(client, "identify_stream", None)
        try:
            if callable(identify_stream):
                stream.seek(0)
                return (
                    _normalize_python_magika_result(identify_stream(stream)),
                    probe,
                    st,
                )

            stream.seek(0)
            payload = stream.read(_SYNTHETIC_MAGIKA_BYTES)
        except (OSError, RuntimeError, ValueError):
            return None, probe, st

    return _predict_python_magika_bytes(payload), probe, st


def _build_magika_outcome(
    base_tags: set[str],
    prediction: MagikaTuple | None,
) -> ClassificationOutcome:
    """Convert an optional ``MagikaTuple`` into a ``ClassificationOutcome``."""
    if prediction is None:
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    mime_type, label, extensions, is_text = prediction
    tags = set(base_tags)
    lowered_mime = mime_type.strip().lower()
    tags.add("text" if (is_text or lowered_mime.startswith("text/")) else "binary")
    clean_label = label.strip().lower()
    if clean_label:
        tags.add(clean_label)

    for ext in extensions:
        clean_ext = ext.strip().lstrip(".").lower()
        if clean_ext:
            tags.add(clean_ext)

    tags.update(mime_tags_for_type(mime_type))
    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_type,
        shebang=None,
    )


def _classify_ctx_with_python_magika(
    ctx: ClassifierContext,
    base_tags: set[str],
) -> ClassificationOutcome:
    """Delegate ``ClassifierContext`` classification to Python ``magika`` when installed."""
    pred, _probe, opened_st = _predict_python_magika_path(
        ctx.path,
        follow_symlinks=ctx.follow_symlinks,
    )
    if opened_st is None:
        return _build_magika_outcome(
            base_tags,
            _predict_python_magika_bytes(ctx.read_header(_SYNTHETIC_MAGIKA_BYTES)),
        )

    is_reg = stat.S_ISREG(opened_st.st_mode)
    refreshed = structural_file_tags(
        exists=ctx.exists,
        is_file=is_reg,
        is_symlink=ctx.is_symlink,
        is_executable=_check_executable(ctx.path, exists=is_reg, stat_result=opened_st),
    )
    return _build_magika_outcome(refreshed, pred if is_reg else None)


def _classify_ctx_with_native_hooks(
    ctx: ClassifierContext,
    base_tags: set[str],
    path_hook: RustMagikaPathHook | None,
    buf_hook: RustMagikaBufferHook | None,
) -> ClassificationOutcome:
    """Delegate ``ClassifierContext`` classification to active native Rust ``magika`` hooks."""
    if ctx.stat_result is not None and path_hook is not None:
        return _build_magika_outcome(base_tags, path_hook(ctx.path))

    if buf_hook is None:
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    buf = ctx.read_header(_SYNTHETIC_MAGIKA_BYTES)
    return _build_magika_outcome(base_tags, buf_hook(buf) if buf else None)


def classify_with_magika(ctx: ClassifierContext) -> ClassificationOutcome:
    """Classify ``ctx`` via native ``magika``, optional Python ``magika``, or pass unmatched (#814)."""
    base_tags = structural_file_tags(
        exists=ctx.exists,
        is_file=ctx.is_file,
        is_symlink=ctx.is_symlink,
        is_executable=ctx.is_executable,
    )
    if not (ctx.exists and ctx.is_file):
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    path_hook = ACTIVE_RUST_MAGIKA_PATH.get()
    buf_hook = ACTIVE_RUST_MAGIKA_BUFFER.get()
    if path_hook is not None or buf_hook is not None:
        return _classify_ctx_with_native_hooks(ctx, base_tags, path_hook, buf_hook)

    if is_python_magika_installed():
        return _classify_ctx_with_python_magika(ctx, base_tags)

    return ClassificationOutcome(matched=False, tags=frozenset(base_tags))


def classify_state_with_magika(state: InspectionState) -> ClassificationOutcome:
    """Classify mutable ``InspectionState`` via native ``magika`` or Python ``magika`` fallback (#814)."""
    base_tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    if not (state.exists and state.is_file and state.follow_target):
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    path_hook = ACTIVE_RUST_MAGIKA_PATH.get()
    if path_hook is not None:
        return _build_magika_outcome(base_tags, path_hook(state.path))

    if not is_python_magika_installed():
        return ClassificationOutcome(matched=False, tags=frozenset(base_tags))

    pred, probe, opened_st = _predict_python_magika_path(
        state.path,
        follow_symlinks=state.follow_symlinks,
    )
    state.record_opened_header(probe, opened_st, _PROBE_REFRESH_BYTES)
    fresh_tags = structural_file_tags(
        exists=state.exists,
        is_file=state.is_file,
        is_symlink=state.is_symlink,
        is_executable=state.is_executable,
    )
    return _build_magika_outcome(fresh_tags, pred)
