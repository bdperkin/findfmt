"""Unit tests for ``_rust_ext.magika_*_rs`` FFI entrypoints (#814)."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Protocol

from findfmt import core


class _MagikaExtLike(Protocol):
    def magika_status_rs(self) -> str: ...

    def magika_buffer_rs(
        self,
        data: bytes,
        /,
    ) -> tuple[str, str, list[str], bool] | None: ...

    def magika_path_rs(
        self,
        path: Path | str,
        /,
    ) -> tuple[str, str, list[str], bool] | None: ...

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


class _FakeActiveFfi:
    """Synthetic ``_rust_ext`` stub emulating ``classifier-magika`` active FFI hooks."""

    def magika_status_rs(self) -> str:
        return "active"

    def magika_buffer_rs(self, _data: bytes) -> tuple[str, str, list[str], bool] | None:
        return ("application/json", "json", ["json"], True)

    def magika_path_rs(
        self,
        path: Path | str,
    ) -> tuple[str, str, list[str], bool] | None:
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

    def magika_path_rs(
        self,
        _path: Path | str,
    ) -> tuple[str, str, list[str], bool] | None:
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
    _check_rust_ext_magika_ffi(
        _FakeUncompiledFfi(),
        target,
        missing_target,
        json_payload,
    )
    assert core.get_magika_status() in {"active", "not_compiled", "disabled"}
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ImportError:
        rust_ext = None

    if rust_ext is not None:
        _check_rust_ext_magika_ffi(rust_ext, target, missing_target, json_payload)
