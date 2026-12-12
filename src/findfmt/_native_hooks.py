"""Native PyO3 classifier hook resolution and ContextVar lifetime management (#810-#814)."""

from __future__ import annotations

import importlib
import os
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, cast

from findfmt.classifiers.infer_backend import ACTIVE_RUST_INFER
from findfmt.classifiers.magic_rust_backends import (
    ACTIVE_RUST_FILE_FORMAT_BUFFER,
    ACTIVE_RUST_FILE_FORMAT_PATH,
    ACTIVE_RUST_MIMETYPE_DETECTOR,
    RustFeatureStatusCode,
    is_puremagic_installed,
)
from findfmt.classifiers.magika_backend import (
    ACTIVE_RUST_MAGIKA_BUFFER,
    ACTIVE_RUST_MAGIKA_PATH,
    MagikaTuple,
    is_python_magika_installed,
)
from findfmt.classifiers.mimetypes_backend import ACTIVE_RUST_MIME_GUESS
from findfmt.classifiers.tree_magic_backend import ACTIVE_RUST_TREE_MAGIC, TreeMagicStatusCode

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Sequence
    from pathlib import Path
    from types import ModuleType

    from findfmt.models import FileInfo, TraversalConfig

    ErrorKey = tuple[int | None, str | None]

    BatchClassifyHook = Callable[
        [
            Sequence[tuple[Path, os.DirEntry[str] | None, int | None]],
            TraversalConfig,
            Path,
            Path | None,
        ],
        list[FileInfo] | None,
    ]

    NativeHooks = tuple[
        Callable[[str], str | None] | None,
        Callable[[bytes], tuple[str, str] | None] | None,
        Callable[[bytes], tuple[str, str] | None] | None,
        Callable[[Path | str], tuple[str, str] | None] | None,
        Callable[[bytes], tuple[str, str, list[str]] | None] | None,
        Callable[[bytes], tuple[str, list[str]] | None] | None,
        Callable[[bytes], MagikaTuple | None] | None,
        Callable[[Path | str], MagikaTuple | None] | None,
    ]

ACTIVE_RUST_BATCH_HOOKS: ContextVar[tuple[Callable[..., FileInfo], BatchClassifyHook] | None] = ContextVar(
    "ACTIVE_RUST_BATCH_HOOKS",
    default=None,
)

__all__ = [
    "ACTIVE_RUST_BATCH_HOOKS",
    "chain_needs_puremagic_fallback",
    "invoke_with_scoped_hooks",
    "is_rust_panic",
    "read_feature_status",
    "read_tree_magic_status",
    "resolve_native_hooks",
    "scoped_rust_hooks",
]


_DISABLE_ENV_VAR = "FINDFMT_NO_EXTENSIONS"
_TRUTHY_ENV_VALUES: frozenset[str] = frozenset({"1", "true", "yes", "on"})


def _are_extensions_disabled() -> bool:
    """Return True when native extensions are disabled via FINDFMT_NO_EXTENSIONS."""
    return os.environ.get(_DISABLE_ENV_VAR, "").strip().lower() in _TRUTHY_ENV_VALUES


def _get_fallback() -> ModuleType:
    """Lazily import the pure-Python fallback module on demand."""
    return importlib.import_module("findfmt._fallback")


def is_rust_panic(exc: BaseException) -> bool:
    """Return True when ``exc`` is a PyO3 Rust panic exception (``pyo3_runtime.PanicException``)."""
    cls = type(exc)
    return cls.__name__ == "PanicException" and cls.__module__.startswith("pyo3_runtime")


def read_feature_status(rust_ext: object, probe_attr: str) -> RustFeatureStatusCode:
    """Read ``'active'`` / ``'not_compiled'`` / ``'disabled'`` from ``rust_ext.<probe_attr>()``."""
    probe = getattr(rust_ext, probe_attr, None) if rust_ext is not None else None
    if not callable(probe):
        return "disabled"

    try:
        code = cast("RustFeatureStatusCode", probe())
    except BaseException as exc:
        if not is_rust_panic(exc):
            raise

        return "disabled"

    return code


def read_tree_magic_status(rust_ext: object) -> tuple[TreeMagicStatusCode, str | None]:
    """Read ``(status_code, magic_db_path)`` from an active ``_rust_ext`` module handle."""
    probe = getattr(rust_ext, "tree_magic_status_rs", None) if rust_ext is not None else None
    if not callable(probe):
        return ("disabled", None)

    try:
        code, db_path = cast("tuple[TreeMagicStatusCode, str | None]", probe())
    except BaseException as exc:
        if not is_rust_panic(exc):
            raise

        return ("disabled", None)

    return code, db_path


def chain_needs_puremagic_fallback(rust_ext: object, chain: Sequence[str]) -> bool:
    """Return True when an uncompiled optional Rust backend can delegate to Python fallback."""
    ff_uncompiled = (
        "file_format" in chain and read_feature_status(rust_ext, "file_format_status_rs") != "active"
    )
    md_uncompiled = (
        "mimetype_detector" in chain
        and read_feature_status(rust_ext, "mimetype_detector_status_rs") != "active"
    )
    mg_uncompiled = "magika" in chain and read_feature_status(rust_ext, "magika_status_rs") != "active"
    return ((ff_uncompiled or md_uncompiled) and is_puremagic_installed()) or (
        mg_uncompiled and is_python_magika_installed()
    )


def _callable_attr(rust_ext: object, attr: str) -> object | None:
    """Return ``getattr(rust_ext, attr)`` when callable, else None."""
    candidate = getattr(rust_ext, attr, None) if rust_ext is not None else None
    return candidate if callable(candidate) else None


def resolve_native_hooks(rust_ext: object) -> NativeHooks:
    """Resolve active native classifier callables from ``rust_ext``."""
    ff_active = read_feature_status(rust_ext, "file_format_status_rs") == "active"
    md_active = read_feature_status(rust_ext, "mimetype_detector_status_rs") == "active"
    tm_active = read_tree_magic_status(rust_ext)[0] == "active"
    mg_active = read_feature_status(rust_ext, "magika_status_rs") == "active"
    return (
        cast("Callable[[str], str | None] | None", _callable_attr(rust_ext, "guess_mime_rs")),
        cast("Callable[[bytes], tuple[str, str] | None] | None", _callable_attr(rust_ext, "infer_buffer_rs")),
        cast(
            "Callable[[bytes], tuple[str, str] | None] | None",
            _callable_attr(rust_ext, "file_format_buffer_rs") if ff_active else None,
        ),
        cast(
            "Callable[[Path | str], tuple[str, str] | None] | None",
            _callable_attr(rust_ext, "file_format_path_rs") if ff_active else None,
        ),
        cast(
            "Callable[[bytes], tuple[str, str, list[str]] | None] | None",
            _callable_attr(rust_ext, "mimetype_detector_buffer_rs") if md_active else None,
        ),
        cast(
            "Callable[[bytes], tuple[str, list[str]] | None] | None",
            _callable_attr(rust_ext, "tree_magic_buffer_rs") if tm_active else None,
        ),
        cast(
            "Callable[[bytes], MagikaTuple | None] | None",
            _callable_attr(rust_ext, "magika_buffer_rs") if mg_active else None,
        ),
        cast(
            "Callable[[Path | str], MagikaTuple | None] | None",
            _callable_attr(rust_ext, "magika_path_rs") if mg_active else None,
        ),
    )


_EMPTY_HOOKS: NativeHooks = (None, None, None, None, None, None, None, None)


@contextmanager
def scoped_rust_hooks(native_hooks: NativeHooks | None = None) -> Generator[None]:
    """Bind native classifier hooks across a gateway step."""
    mime_h, infer_h, ff_buf_h, ff_path_h, md_h, tm_h, mg_buf_h, mg_path_h = (
        native_hooks if native_hooks is not None else _EMPTY_HOOKS
    )
    mime_tok = ACTIVE_RUST_MIME_GUESS.set(mime_h)
    infer_tok = ACTIVE_RUST_INFER.set(infer_h)
    ff_buf_tok = ACTIVE_RUST_FILE_FORMAT_BUFFER.set(ff_buf_h)
    ff_path_tok = ACTIVE_RUST_FILE_FORMAT_PATH.set(ff_path_h)
    md_tok = ACTIVE_RUST_MIMETYPE_DETECTOR.set(md_h)
    tm_tok = ACTIVE_RUST_TREE_MAGIC.set(tm_h)
    mg_buf_tok = ACTIVE_RUST_MAGIKA_BUFFER.set(mg_buf_h)
    mg_path_tok = ACTIVE_RUST_MAGIKA_PATH.set(mg_path_h)
    try:
        yield
    finally:
        ACTIVE_RUST_MAGIKA_PATH.reset(mg_path_tok)
        ACTIVE_RUST_MAGIKA_BUFFER.reset(mg_buf_tok)
        ACTIVE_RUST_TREE_MAGIC.reset(tm_tok)
        ACTIVE_RUST_MIMETYPE_DETECTOR.reset(md_tok)
        ACTIVE_RUST_FILE_FORMAT_PATH.reset(ff_path_tok)
        ACTIVE_RUST_FILE_FORMAT_BUFFER.reset(ff_buf_tok)
        ACTIVE_RUST_INFER.reset(infer_tok)
        ACTIVE_RUST_MIME_GUESS.reset(mime_tok)


def invoke_with_scoped_hooks(
    run_fallback: Callable[[], FileInfo],
    *,
    rust_ext: object,
    panicked: bool,
) -> FileInfo:
    """Execute ``run_fallback`` with scoped Rust hooks, retrying cleanly if a hook panics."""
    if not panicked:
        try:
            with scoped_rust_hooks(resolve_native_hooks(rust_ext)):
                return run_fallback()
        except BaseException as exc:
            if not is_rust_panic(exc):
                raise

    with scoped_rust_hooks():
        return run_fallback()


def _error_key(err: OSError) -> ErrorKey:
    """Build a stable deduplication key for an ``OSError`` reported via ``on_error``."""
    raw_name = err.filename
    return (err.errno, None if raw_name is None else os.fsdecode(raw_name))


def track_on_error(
    on_error: Callable[[OSError], None] | None,
    seen_errors: Counter[ErrorKey],
) -> Callable[[OSError], None] | None:
    """Wrap ``on_error`` to record delivered errors before any mid-stream Rust panic."""
    if on_error is None:
        return None

    def _record(err: OSError) -> None:
        """Record an error key and forward it to the wrapped callback."""
        seen_errors[_error_key(err)] += 1
        on_error(err)

    return _record


def dedup_on_error(
    on_error: Callable[[OSError], None] | None,
    seen_errors: Counter[ErrorKey],
) -> Callable[[OSError], None] | None:
    """Wrap ``on_error`` to suppress errors already delivered before a Rust panic replay."""
    if on_error is None:
        return None

    def _dedup(err: OSError) -> None:
        """Drop errors already delivered pre-panic and forward new errors."""
        key = _error_key(err)
        if seen_errors[key] > 0:
            seen_errors[key] -= 1
            return

        on_error(err)

    return _dedup


def replay_after_panic(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    remaining_skips: Counter[tuple[Path, Path]],
    seen_errors: Counter[ErrorKey],
) -> Iterator[FileInfo]:
    """Replay pure-Python traversal after a mid-stream Rust panic with native hooks cleared."""
    replay_iter = cast(
        "Iterator[FileInfo]",
        _get_fallback().find_files(config, on_error=dedup_on_error(on_error, seen_errors)),
    )
    while True:
        batch_token = ACTIVE_RUST_BATCH_HOOKS.set(None)
        try:
            with scoped_rust_hooks():
                file_info = next(replay_iter)
        except StopIteration:
            return
        finally:
            ACTIVE_RUST_BATCH_HOOKS.reset(batch_token)

        key = (file_info.path, file_info.relative_path)
        if remaining_skips[key] > 0:
            remaining_skips[key] -= 1
        else:
            yield file_info


def iter_fallback_with_hooks(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    hooks: tuple[Callable[..., FileInfo], Callable[..., list[FileInfo] | None]] | None,
    native_hooks: NativeHooks | None = None,
) -> Iterator[FileInfo]:
    """Advance _fallback.find_files step-by-step while scoping Rust hooks per step."""
    remaining_skips: Counter[tuple[Path, Path]] = Counter()
    seen_errors: Counter[ErrorKey] = Counter()
    fallback_iter = cast(
        "Iterator[FileInfo]",
        _get_fallback().find_files(config, on_error=track_on_error(on_error, seen_errors)),
    )
    while True:
        batch_token = ACTIVE_RUST_BATCH_HOOKS.set(hooks)
        try:
            with scoped_rust_hooks(native_hooks):
                item = next(fallback_iter)
        except StopIteration:
            return
        except BaseException as exc:
            if not is_rust_panic(exc):
                raise

            break
        finally:
            ACTIVE_RUST_BATCH_HOOKS.reset(batch_token)

        remaining_skips[(item.path, item.relative_path)] += 1
        yield item

    yield from replay_after_panic(config, on_error, remaining_skips, seen_errors)
