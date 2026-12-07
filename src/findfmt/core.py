"""Runtime dispatch gateway between findfmt._rust_ext and pure-Python fallback (#578, #583)."""

from __future__ import annotations

import importlib
import os
from collections import Counter
from contextlib import contextmanager
from functools import partial
from typing import TYPE_CHECKING, Literal, cast

from findfmt import _fallback
from findfmt.classifiers.infer_backend import ACTIVE_RUST_INFER
from findfmt.classifiers.mimetypes_backend import ACTIVE_RUST_MIME_GUESS
from findfmt.classifiers.registry import (
    ensure_classifier_chain_available,
    has_python_only_classifiers,
    normalize_classifier_chain,
)
from findfmt.classifiers.tree_magic_backend import ACTIVE_RUST_TREE_MAGIC, TreeMagicStatusCode
from findfmt.traversal._pruning import ACTIVE_RUST_BATCH_HOOKS

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Iterator, Sequence
    from pathlib import Path
    from types import ModuleType

    from findfmt.classifiers.protocol import CustomClassifier
    from findfmt.models import FileInfo, TraversalConfig

    _NativeHooks = tuple[
        Callable[[str], str | None] | None,
        Callable[[bytes], tuple[str, str] | None] | None,
        Callable[[bytes], tuple[str, list[str]] | None] | None,
    ]

__all__ = [
    "classify_file",
    "find_files",
    "get_active_backend",
    "get_tree_magic_status",
    "is_rust_backend_active",
    "is_rust_extension_loaded",
]

_DISABLE_ENV_VAR = "FINDFMT_NO_EXTENSIONS"
_TRUTHY_ENV_VALUES: frozenset[str] = frozenset({"1", "true", "yes", "on"})


def _are_extensions_disabled() -> bool:
    """Return True when native extensions are disabled via FINDFMT_NO_EXTENSIONS."""
    return os.environ.get(_DISABLE_ENV_VAR, "").strip().lower() in _TRUTHY_ENV_VALUES


def _import_rust_ext() -> ModuleType | None:
    """Import findfmt._rust_ext unless disabled via environment or unavailable."""
    if _are_extensions_disabled():
        return None

    try:
        return importlib.import_module("findfmt._rust_ext")
    except ImportError:
        return None


_RUST_EXT: ModuleType | None = _import_rust_ext()


def _get_rust_ext() -> ModuleType | None:
    """Return the active native extension module when loaded and enabled."""
    if _are_extensions_disabled():
        return None

    return _RUST_EXT


def _is_rust_panic(exc: BaseException) -> bool:
    """Return True when exc is a PyO3 Rust panic exception (pyo3_runtime.PanicException)."""
    cls = type(exc)
    return cls.__name__ == "PanicException" and cls.__module__.startswith("pyo3_runtime")


def _is_native_direntry(entry: os.DirEntry[str] | None) -> bool:
    """Return True when entry is None or an authentic OS scandir DirEntry instance."""
    return entry is None or type(entry) is os.DirEntry


def is_rust_extension_loaded() -> bool:
    """Return True when findfmt._rust_ext imported cleanly and is not disabled."""
    return _get_rust_ext() is not None


def is_rust_backend_active() -> bool:
    """Return True when findfmt._rust_ext is enabled and exposes gateway entrypoints."""
    rust_ext = _get_rust_ext()
    return rust_ext is not None and (
        callable(getattr(rust_ext, "find_files", None)) or callable(getattr(rust_ext, "classify_file", None))
    )


def get_active_backend() -> Literal["rust", "python"]:
    """Return the active runtime execution backend identifier ('rust' or 'python')."""
    return "rust" if is_rust_backend_active() else "python"


def get_tree_magic_status() -> tuple[TreeMagicStatusCode, str | None]:
    """Return ``(status_code, magic_db_path)`` for the optional ``tree_magic`` backend (#813)."""
    rust_ext = _get_rust_ext()
    probe = getattr(rust_ext, "tree_magic_status_rs", None) if rust_ext is not None else None
    if not callable(probe):
        return ("disabled", None)

    try:
        code, db_path = cast("tuple[TreeMagicStatusCode, str | None]", probe())
    except BaseException as exc:
        if not _is_rust_panic(exc):
            raise

        return ("disabled", None)

    return code, db_path


def _get_rust_mime_guess() -> Callable[[str], str | None] | None:
    """Return ``_rust_ext.guess_mime_rs`` when active and callable, else None."""
    rust_ext = _get_rust_ext()
    candidate = getattr(rust_ext, "guess_mime_rs", None) if rust_ext is not None else None
    return cast("Callable[[str], str | None]", candidate) if callable(candidate) else None


def _get_rust_infer() -> Callable[[bytes], tuple[str, str] | None] | None:
    """Return ``_rust_ext.infer_buffer_rs`` when active and callable, else None."""
    rust_ext = _get_rust_ext()
    candidate = getattr(rust_ext, "infer_buffer_rs", None) if rust_ext is not None else None
    return cast("Callable[[bytes], tuple[str, str] | None]", candidate) if callable(candidate) else None


def _get_rust_tree_magic() -> Callable[[bytes], tuple[str, list[str]] | None] | None:
    """Return ``_rust_ext.tree_magic_buffer_rs`` when compiled and host DB is active, else None."""
    if get_tree_magic_status()[0] != "active":
        return None

    candidate = getattr(_get_rust_ext(), "tree_magic_buffer_rs", None)
    return cast("Callable[[bytes], tuple[str, list[str]] | None]", candidate) if callable(candidate) else None


def _resolve_native_hooks() -> _NativeHooks:
    """Resolve active ``(mime_guess, infer, tree_magic)`` callables from ``_rust_ext``."""
    return (_get_rust_mime_guess(), _get_rust_infer(), _get_rust_tree_magic())


@contextmanager
def _scoped_rust_hooks(native_hooks: _NativeHooks | None = None) -> Generator[None]:
    """Bind native classifier hooks across a gateway step."""
    mime_hook, infer_hook, tm_hook = native_hooks if native_hooks is not None else (None, None, None)
    mime_token = ACTIVE_RUST_MIME_GUESS.set(mime_hook)
    infer_token = ACTIVE_RUST_INFER.set(infer_hook)
    tm_token = ACTIVE_RUST_TREE_MAGIC.set(tm_hook)
    try:
        yield
    finally:
        ACTIVE_RUST_TREE_MAGIC.reset(tm_token)
        ACTIVE_RUST_INFER.reset(infer_token)
        ACTIVE_RUST_MIME_GUESS.reset(mime_token)


def _get_rust_ext_for_chain(
    chain: Sequence[str],
    custom_classifier: CustomClassifier | None = None,
) -> ModuleType | None:
    """Return the active Rust extension when ``chain`` contains no Python-only hooks."""
    if has_python_only_classifiers(chain, custom_classifier):
        return None

    return _get_rust_ext()


def _invoke_with_scoped_hooks(
    run_fallback: Callable[[], FileInfo],
    *,
    panicked: bool,
) -> FileInfo:
    """Execute ``run_fallback`` with scoped Rust hooks, retrying cleanly if a hook panics."""
    if not panicked:
        try:
            with _scoped_rust_hooks(_resolve_native_hooks()):
                return run_fallback()
        except BaseException as exc:
            if not _is_rust_panic(exc):
                raise

    with _scoped_rust_hooks():
        return run_fallback()


def classify_file(  # noqa: PLR0913 - public API signature parity
    path: Path,
    root_path: Path | None = None,
    prefix: Path | None = None,
    accumulated_size: int | None = None,
    *,
    entry: os.DirEntry[str] | None = None,
    follow_symlinks: bool = False,
    classifiers: Sequence[str] | str | None = None,
    custom_classifier: CustomClassifier | None = None,
) -> FileInfo:
    """Classify a file via findfmt._rust_ext when available, falling back to pure Python."""
    if custom_classifier is not None and not callable(custom_classifier):
        msg = "custom_classifier must be callable or None"
        raise TypeError(msg)

    chain = normalize_classifier_chain(classifiers)
    rust_ext = _get_rust_ext_for_chain(chain, custom_classifier)
    rust_classify: Callable[..., FileInfo] | None = (
        getattr(rust_ext, "classify_file", None)
        if rust_ext is not None and _is_native_direntry(entry)
        else None
    )
    panicked = False
    if rust_classify is not None:
        try:
            return rust_classify(
                path,
                root_path,
                prefix,
                accumulated_size,
                entry=entry,
                follow_symlinks=follow_symlinks,
                classifiers=chain,
            )
        except BaseException as exc:
            if not _is_rust_panic(exc):
                raise

            panicked = True

    return _invoke_with_scoped_hooks(
        partial(
            _fallback.classify_file,
            path,
            root_path,
            prefix,
            accumulated_size,
            entry=entry,
            follow_symlinks=follow_symlinks,
            classifiers=chain,
            custom_classifier=custom_classifier,
        ),
        panicked=panicked,
    )


def _classify_traversal_batch(
    candidates: Sequence[tuple[Path, os.DirEntry[str] | None, int | None]],
    config: TraversalConfig,
    root_path: Path,
    prefix: Path | None,
) -> list[FileInfo] | None:
    """Run combined GIL-released Rust header classification + tag/shebang filtering when active."""
    rust_ext = _get_rust_ext_for_chain(config.classifiers, config.custom_classifier)
    rust_batch: Callable[..., list[FileInfo]] | None = (
        getattr(rust_ext, "classify_batch_rs", None)
        if rust_ext is not None and all(_is_native_direntry(entry) for _, entry, _ in candidates)
        else None
    )
    if rust_batch is None:
        return None

    try:
        return rust_batch(
            candidates,
            root_path=root_path,
            prefix=prefix,
            follow_symlinks=config.follow_symlinks,
            include_tags=config.include_tags,
            exclude_tags=config.exclude_tags,
            all_tags=config.all_tags,
            shebang_filter=config.shebang_filter,
            classifiers=config.classifiers,
        )
    except BaseException as exc:
        if not _is_rust_panic(exc):
            raise

        return None


def _replay_after_panic(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    remaining_skips: Counter[tuple[Path, Path]],
) -> Iterator[FileInfo]:
    """Replay pure-Python traversal after a mid-stream Rust panic without duplicating items."""
    for file_info in _fallback.find_files(config, on_error=on_error):
        key = (file_info.path, file_info.relative_path)
        if remaining_skips[key] > 0:
            remaining_skips[key] -= 1
        else:
            yield file_info


def _iter_fallback_with_hooks(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    hooks: tuple[Callable[..., FileInfo], Callable[..., list[FileInfo] | None]] | None,
    native_hooks: _NativeHooks | None = None,
) -> Iterator[FileInfo]:
    """Advance _fallback.find_files step-by-step while scoping Rust hooks per step."""
    remaining_skips: Counter[tuple[Path, Path]] = Counter()
    fallback_iter = _fallback.find_files(config, on_error=on_error)
    while True:
        batch_token = ACTIVE_RUST_BATCH_HOOKS.set(hooks)
        try:
            with _scoped_rust_hooks(native_hooks):
                item = next(fallback_iter)
        except StopIteration:
            return
        except BaseException as exc:
            if not _is_rust_panic(exc):
                raise

            yield from _replay_after_panic(config, on_error, remaining_skips)
            return
        finally:
            ACTIVE_RUST_BATCH_HOOKS.reset(batch_token)

        remaining_skips[(item.path, item.relative_path)] += 1
        yield item


def find_files(
    config: TraversalConfig,
    *,
    on_error: Callable[[OSError], None] | None = None,
) -> Iterator[FileInfo]:
    """Discover and classify files via findfmt._rust_ext when available, falling back to pure Python."""
    ensure_classifier_chain_available(config.classifiers)
    rust_ext = _get_rust_ext_for_chain(config.classifiers, config.custom_classifier)
    rust_find: Callable[..., Iterable[FileInfo]] | None = (
        getattr(rust_ext, "find_files", None) if rust_ext is not None else None
    )
    native_hooks = _resolve_native_hooks()
    if rust_find is not None:
        remaining_skips: Counter[tuple[Path, Path]] = Counter()
        try:
            rust_iter = iter(rust_find(config, on_error=on_error))
            while True:
                try:
                    with _scoped_rust_hooks(native_hooks):
                        file_info = next(rust_iter)
                except StopIteration:
                    break

                remaining_skips[(file_info.path, file_info.relative_path)] += 1
                yield file_info
        except BaseException as exc:
            if not _is_rust_panic(exc):
                raise

            yield from _replay_after_panic(config, on_error, remaining_skips)
            return
        else:
            return

    hooks = (classify_file, _classify_traversal_batch) if rust_ext is not None else None
    yield from _iter_fallback_with_hooks(config, on_error, hooks, native_hooks)
