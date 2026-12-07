"""Native PyO3 classifier hook resolution and ContextVar lifetime management (#810, #811, #813)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from findfmt.classifiers.infer_backend import ACTIVE_RUST_INFER
from findfmt.classifiers.mimetypes_backend import ACTIVE_RUST_MIME_GUESS
from findfmt.classifiers.tree_magic_backend import ACTIVE_RUST_TREE_MAGIC, TreeMagicStatusCode

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from findfmt.models import FileInfo

    NativeHooks = tuple[
        Callable[[str], str | None] | None,
        Callable[[bytes], tuple[str, str] | None] | None,
        Callable[[bytes], tuple[str, list[str]] | None] | None,
    ]

__all__ = [
    "invoke_with_scoped_hooks",
    "is_rust_panic",
    "read_tree_magic_status",
    "resolve_native_hooks",
    "scoped_rust_hooks",
]


def is_rust_panic(exc: BaseException) -> bool:
    """Return True when ``exc`` is a PyO3 Rust panic exception (``pyo3_runtime.PanicException``)."""
    cls = type(exc)
    return cls.__name__ == "PanicException" and cls.__module__.startswith("pyo3_runtime")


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


def _resolve_mime_guess_hook(rust_ext: object) -> Callable[[str], str | None] | None:
    """Return ``rust_ext.guess_mime_rs`` when callable, else None."""
    candidate = getattr(rust_ext, "guess_mime_rs", None) if rust_ext is not None else None
    return cast("Callable[[str], str | None]", candidate) if callable(candidate) else None


def _resolve_infer_hook(rust_ext: object) -> Callable[[bytes], tuple[str, str] | None] | None:
    """Return ``rust_ext.infer_buffer_rs`` when callable, else None."""
    candidate = getattr(rust_ext, "infer_buffer_rs", None) if rust_ext is not None else None
    return cast("Callable[[bytes], tuple[str, str] | None]", candidate) if callable(candidate) else None


def _resolve_tree_magic_hook(
    rust_ext: object,
) -> Callable[[bytes], tuple[str, list[str]] | None] | None:
    """Return ``rust_ext.tree_magic_buffer_rs`` when compiled and host DB is active, else None."""
    if read_tree_magic_status(rust_ext)[0] != "active":
        return None

    candidate = getattr(rust_ext, "tree_magic_buffer_rs", None)
    return cast("Callable[[bytes], tuple[str, list[str]] | None]", candidate) if callable(candidate) else None


def resolve_native_hooks(rust_ext: object) -> NativeHooks:
    """Resolve active ``(mime_guess, infer, tree_magic)`` callables from ``rust_ext``."""
    return (
        _resolve_mime_guess_hook(rust_ext),
        _resolve_infer_hook(rust_ext),
        _resolve_tree_magic_hook(rust_ext),
    )


@contextmanager
def scoped_rust_hooks(native_hooks: NativeHooks | None = None) -> Generator[None]:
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
