"""Unit tests for ``magika`` native ContextVar hooks, offline routing, and ``_rust_ext`` FFI (#814)."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol

import pytest

from findfmt import _fallback, core
from findfmt._native_hooks import (
    chain_needs_puremagic_fallback,
    resolve_native_hooks,
    scoped_rust_hooks,
)
from findfmt.classifiers.infer_backend import resolve_effective_chain
from findfmt.classifiers.magika_backend import (
    ACTIVE_RUST_MAGIKA_BUFFER,
    ACTIVE_RUST_MAGIKA_PATH,
    classify_with_magika,
    reset_python_magika_cache,
)
from findfmt.classifiers.mimetypes_backend import classify_virtual_entry
from findfmt.classifiers.protocol import ClassificationOutcome, ClassifierContext
from findfmt.classifiers.registry import register_classifier, unregister_classifier
from findfmt.models import TraversalConfig
from tests.unit.test_classifiers.test_magika_backend import content_dispatch, install_fake_magika

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _clean_magika_cache() -> Iterator[None]:
    """Reset cached Python Magika client before and after each test."""
    reset_python_magika_cache()
    yield
    reset_python_magika_cache()


def test_context_degraded_chains_and_offline_routing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify degraded single/multi-stage chains, unfollowed symlinks, and virtual offline routing."""
    monkeypatch.setitem(sys.modules, "magika", None)

    non_file_ctx = ClassifierContext(
        path=tmp_path,
        str_path=str(tmp_path),
        exists=True,
        is_file=False,
        is_dir=True,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"",
    )
    assert classify_with_magika(non_file_ctx).matched is False
    assert (
        classify_with_magika(
            ClassifierContext(
                path=tmp_path / "regular_uncompiled",
                str_path="regular_uncompiled",
                exists=True,
                is_file=True,
                is_dir=False,
                is_symlink=False,
                is_executable=False,
                follow_symlinks=False,
                symlink_target=None,
                stat_result=None,
                read_header=lambda _n: b"abc",
            ),
        ).matched
        is False
    )
    assert resolve_effective_chain(("magika",)) == ("identify",)

    target = tmp_path / "Makefile"
    target.write_bytes(b'{"a": 1}\n')
    degraded_chain_info = _fallback.classify_file(target, classifiers="magika,identify")
    assert "makefile" in degraded_chain_info.tags

    link = tmp_path / "sym_target"
    try:
        link.symlink_to(target)
    except OSError:
        pass
    else:
        sym_info = _fallback.classify_file(link, follow_symlinks=False, classifiers="magika,identify")
        assert sym_info.is_symlink is True

    tags_standalone, _, _, _ = classify_virtual_entry(Path("app.py"), classifiers="magika")
    assert "python" in tags_standalone
    tags_chained, _, _, _ = classify_virtual_entry(Path("unknown_blob"), classifiers="magika,mimetypes")
    assert tags_chained <= frozenset({"non-executable"})

    long_file = tmp_path / "long_cached_header"
    long_payload = (b"plain line\n" * 300) + b"TAIL_MARKER\n"
    long_file.write_bytes(long_payload)
    observed_tail: list[bytes] = []

    def _pre_read_custom(ctx: ClassifierContext) -> ClassificationOutcome:
        _ = ctx.read_header(8192)
        return ClassificationOutcome(matched=False)

    def _post_read_custom(ctx: ClassifierContext) -> ClassificationOutcome:
        observed_tail.append(ctx.read_header(8192))
        return ClassificationOutcome(matched=True, tags=frozenset({"custom_tail"}))

    class _TxtClient:
        def identify_stream(self, _s: object) -> SimpleNamespace:
            return SimpleNamespace(
                ok=True,
                output=SimpleNamespace(
                    label="txt",
                    mime_type="text/plain",
                    extensions=["txt"],
                    is_text=True,
                ),
            )

    install_fake_magika(monkeypatch, _TxtClient)
    register_classifier("pre_read_814", _pre_read_custom)
    register_classifier("post_read_814", _post_read_custom)
    try:
        res_info = _fallback.classify_file(
            long_file,
            classifiers=("pre_read_814", "magika", "post_read_814"),
        )
    finally:
        unregister_classifier("pre_read_814")
        unregister_classifier("post_read_814")

    assert "custom_tail" in res_info.tags
    assert observed_tail == [long_payload]


class _MagikaExtLike(Protocol):
    def magika_status_rs(self) -> str: ...

    def magika_buffer_rs(self, data: bytes, /) -> tuple[str, str, list[str], bool] | None: ...

    def magika_path_rs(self, path: Path | str, /) -> tuple[str, str, list[str], bool] | None: ...

    def magika_batch_paths_rs(
        self,
        paths: list[Path],
        /,
    ) -> list[tuple[str, str, list[str], bool] | None]: ...


def _check_rust_ext_magika_ffi(
    ext: _MagikaExtLike,
    target: Path,
    missing: Path,
    payload: bytes,
) -> None:
    """Verify ``magika_*_rs`` return shapes across both ``active`` and ``not_compiled`` modules."""
    status_code = ext.magika_status_rs()
    assert status_code in {"active", "not_compiled"}
    buf_res = ext.magika_buffer_rs(payload)
    path_res = ext.magika_path_rs(target)
    batch_res = ext.magika_batch_paths_rs([target, missing])
    assert len(batch_res) == 2
    if status_code == "not_compiled":
        assert (buf_res, path_res, batch_res) == (None, None, [None, None])
    else:
        assert buf_res is not None
        assert buf_res[1] == "json"
        assert path_res is not None
        assert path_res[1] == "json"
        assert batch_res[0] is not None
        assert batch_res[0][1] == "json"
        assert batch_res[1] is None


def test_native_hooks_gateway_and_rust_ext_entrypoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify native ContextVar hooks, synthetic contexts, core gateway, and _rust_ext wrappers."""
    target = tmp_path / "real_target"
    target.write_bytes(
        b'{\n  "name": "findfmt",\n  "version": "1.5.0",\n  "classifiers": ["magika", "identify"]\n}\n',
    )

    class MemClient:
        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            return content_dispatch(data)

    install_fake_magika(monkeypatch, MemClient)
    synth_ctx = ClassifierContext(
        path=tmp_path / "virtual_snippet",
        str_path="virtual_snippet",
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"def hello() -> int:\n    return 42\n",
    )
    assert resolve_effective_chain(("magika",), offline=False) == ("magika",)
    assert resolve_effective_chain(("magika",), offline=True) == ("identify",)
    synth_out = classify_with_magika(synth_ctx)
    assert synth_out.matched is True
    assert "python" in synth_out.tags

    fake_active_ext = SimpleNamespace(
        magika_status_rs=lambda: "active",
        magika_buffer_rs=lambda b: ("text/x-python", "python", ["py"], True) if b else None,
        magika_path_rs=lambda _p: ("application/json", "json", ["json"], True),
    )
    hooks = resolve_native_hooks(fake_active_ext)
    assert chain_needs_puremagic_fallback(fake_active_ext, ("magika",)) is False

    fake_uncompiled_ext = SimpleNamespace(magika_status_rs=lambda: "not_compiled")
    assert chain_needs_puremagic_fallback(fake_uncompiled_ext, ("magika",)) is True

    with scoped_rust_hooks(hooks):
        assert ACTIVE_RUST_MAGIKA_BUFFER.get() is not None
        assert ACTIVE_RUST_MAGIKA_PATH.get() is not None
        assert "python" in classify_with_magika(synth_ctx).tags
        empty_synth = ClassifierContext(
            path=tmp_path / "empty_virtual",
            str_path="empty_virtual",
            exists=True,
            is_file=True,
            is_dir=False,
            is_symlink=False,
            is_executable=False,
            follow_symlinks=False,
            symlink_target=None,
            stat_result=None,
            read_header=lambda _n: b"",
        )
        assert classify_with_magika(empty_synth).matched is False
        stat_ctx = ClassifierContext(
            path=target,
            str_path=str(target),
            exists=True,
            is_file=True,
            is_dir=False,
            is_symlink=False,
            is_executable=False,
            follow_symlinks=False,
            symlink_target=None,
            stat_result=target.stat(),
            read_header=lambda _n: b"",
        )
        assert "json" in classify_with_magika(stat_ctx).tags
        state_info = _fallback.classify_file(target, classifiers="magika")
        assert "json" in state_info.tags

    path_only_hooks = resolve_native_hooks(
        SimpleNamespace(
            magika_status_rs=lambda: "active",
            magika_path_rs=lambda _p: ("application/json", "json", ["json"], True),
        ),
    )
    with scoped_rust_hooks(path_only_hooks):
        assert classify_with_magika(synth_ctx).matched is False

    cfg = TraversalConfig(root_paths=(tmp_path,), classifiers=("magika",))
    found = list(core.find_files(cfg))
    assert any(item.path.name == "real_target" and "json" in item.tags for item in found)
    core_single = core.classify_file(target, classifiers="magika")
    assert "json" in core_single.tags


class _FakeActiveFfi:
    """Synthetic ``_rust_ext`` stub emulating ``classifier-magika`` active FFI hooks."""

    def magika_status_rs(self) -> str:
        return "active"

    def magika_buffer_rs(self, _data: bytes) -> tuple[str, str, list[str], bool] | None:
        return ("application/json", "json", ["json"], True)

    def magika_path_rs(self, path: Path | str) -> tuple[str, str, list[str], bool] | None:
        return ("application/json", "json", ["json"], True) if Path(path).exists() else None

    def magika_batch_paths_rs(
        self,
        paths: list[Path],
    ) -> list[tuple[str, str, list[str], bool] | None]:
        return [("application/json", "json", ["json"], True) if Path(p).exists() else None for p in paths]


class _FakeUncompiledFfi:
    """Synthetic ``_rust_ext`` stub emulating uncompiled ``classifier-magika`` FFI hooks."""

    def magika_status_rs(self) -> str:
        return "not_compiled"

    def magika_buffer_rs(self, _data: bytes) -> tuple[str, str, list[str], bool] | None:
        return None

    def magika_path_rs(self, _path: Path | str) -> tuple[str, str, list[str], bool] | None:
        return None

    def magika_batch_paths_rs(
        self,
        paths: list[Path],
    ) -> list[tuple[str, str, list[str], bool] | None]:
        return [None for _ in paths]


def test_magika_rust_ext_ffi_entrypoints(tmp_path: Path) -> None:
    """Verify ``_rust_ext.magika_*_rs`` FFI entrypoints across active and not_compiled modules."""
    json_payload = (
        b'{\n  "name": "findfmt",\n  "version": "1.5.0",\n  "classifiers": ["magika", "identify"]\n}\n'
    )
    target = tmp_path / "real_target"
    target.write_bytes(json_payload)
    missing_target = tmp_path / "nope"

    _check_rust_ext_magika_ffi(_FakeActiveFfi(), target, missing_target, json_payload)
    _check_rust_ext_magika_ffi(_FakeUncompiledFfi(), target, missing_target, json_payload)

    assert core.get_magika_status() in {"active", "not_compiled", "disabled"}
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ImportError:
        rust_ext = None

    if rust_ext is not None:
        _check_rust_ext_magika_ffi(rust_ext, target, missing_target, json_payload)
