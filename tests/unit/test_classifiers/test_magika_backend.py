"""Unit tests for ``magika`` prediction normalization, Python fallback, and I/O safety (#814)."""

from __future__ import annotations

import os
import stat
import sys
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, BinaryIO, Self

import pytest

from findfmt import _fallback
from findfmt.classifiers.magika_backend import (
    _build_magika_outcome,
    _get_python_magika_client,
    _normalize_python_magika_result,
    _predict_python_magika_bytes,
    _predict_python_magika_path,
    classify_with_magika,
    is_generic_magika_prediction,
    is_python_magika_installed,
    reset_python_magika_cache,
)
from findfmt.classifiers.protocol import ClassifierContext

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture(autouse=True)
def _clean_magika_cache() -> Iterator[None]:
    """Reset cached Python Magika client before and after each test."""
    reset_python_magika_cache()
    yield
    reset_python_magika_cache()


def install_fake_magika(
    monkeypatch: pytest.MonkeyPatch,
    magika_cls: object,
) -> ModuleType:
    """Register a synthetic ``magika`` module in ``sys.modules``."""
    mod = ModuleType("magika")
    mod.__dict__["Magika"] = magika_cls
    monkeypatch.setitem(sys.modules, "magika", mod)
    return mod


def make_fake_result(
    label: str,
    mime_type: str,
    extensions: list[str],
    *,
    is_text: bool = True,
    use_info_attr: bool = False,
) -> SimpleNamespace:
    """Build a synthetic ``MagikaResult`` supporting both 1.x ``output`` and 2.x ``info`` shapes."""
    payload = SimpleNamespace(
        label=label,
        mime_type=mime_type,
        extensions=extensions,
        is_text=is_text,
    )
    if use_info_attr:
        return SimpleNamespace(ok=True, output=None, info=payload)

    return SimpleNamespace(ok=True, output=payload)


def content_dispatch(raw: bytes) -> SimpleNamespace:
    """Classify synthetic test snippets for extensionless JSON, YAML, Python, Markdown, and Shell."""
    text = raw.decode("utf-8", errors="ignore")
    if text.lstrip().startswith("{"):
        return make_fake_result("json", "application/json", [".json"], is_text=True)

    if text.startswith("---\n") or "apiVersion:" in text:
        return make_fake_result(
            "yaml",
            "application/x-yaml",
            ["yaml", "yml"],
            is_text=True,
        )

    if "def " in text:
        return make_fake_result("python", "text/x-python", ["py", "pyi"], is_text=True)

    if text.startswith("# "):
        return make_fake_result(
            "markdown",
            "text/markdown",
            ["md"],
            is_text=True,
            use_info_attr=True,
        )

    if text.startswith("#!/bin/sh"):
        return make_fake_result("shell", "text/x-shellscript", ["sh"], is_text=True)

    return make_fake_result("txt", "text/plain", ["txt"], is_text=True)


def test_generic_filters_and_result_normalization() -> None:
    """Verify generic Magika catch-alls are rejected and 1.x/2.x results normalize cleanly."""
    assert is_generic_magika_prediction("txt", "text/x-python") is True
    assert is_generic_magika_prediction("unknown", "image/png") is True
    assert is_generic_magika_prediction("empty", "inode/x-empty") is True
    assert is_generic_magika_prediction("python", "text/plain") is True
    assert is_generic_magika_prediction("python", "application/octet-stream") is True
    assert is_generic_magika_prediction("python", "text/x-python") is False
    assert _normalize_python_magika_result(SimpleNamespace(ok=False, output=object())) is None
    assert (
        _normalize_python_magika_result(
            SimpleNamespace(ok=True, output=None, info=None),
        )
        is None
    )
    assert _normalize_python_magika_result(make_fake_result("txt", "text/plain", ["txt"])) is None
    ct_fallback = SimpleNamespace(
        ok=True,
        output=SimpleNamespace(
            label="",
            ct_label="TOML",
            mime_type="application/toml",
            extensions=[".toml", ""],
        ),
    )
    assert _normalize_python_magika_result(ct_fallback) == (
        "application/toml",
        "toml",
        ["toml"],
        False,
    )
    text_mime_outcome = _build_magika_outcome(
        {"file"},
        ("text/markdown", "", ["", ".md"], False),
    )
    assert text_mime_outcome.matched is True
    assert {"file", "text", "md", "mime:text/markdown"} <= text_mime_outcome.tags
    bin_outcome = _build_magika_outcome({"file"}, ("image/png", "png", ["png"], False))
    assert {"file", "binary", "png", "image", "mime:image/png"} <= bin_outcome.tags


def test_python_magika_client_discovery_caching_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify dynamic import, client caching, class-swap invalidation, and error handling."""
    monkeypatch.setitem(sys.modules, "magika", None)
    assert is_python_magika_installed() is False
    assert _get_python_magika_client() is None
    install_fake_magika(monkeypatch, "not-callable")
    assert is_python_magika_installed() is False
    assert _get_python_magika_client() is None

    def _broken_cls() -> object:
        msg = "onnx init error"
        raise RuntimeError(msg)

    install_fake_magika(monkeypatch, _broken_cls)
    assert is_python_magika_installed() is True
    assert _get_python_magika_client() is None
    init_calls = 0

    class FakeClientA:
        def __init__(self) -> None:
            nonlocal init_calls
            init_calls += 1

        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            if data == b"boom":
                msg = "bad bytes"
                raise ValueError(msg)

            return content_dispatch(data)

    install_fake_magika(monkeypatch, FakeClientA)
    first = _get_python_magika_client()
    second = _get_python_magika_client()
    assert first is second
    assert init_calls == 1
    assert _predict_python_magika_bytes(b"") is None
    assert _predict_python_magika_bytes(b"boom") is None
    assert _predict_python_magika_bytes(b'{"k": 1}') == (
        "application/json",
        "json",
        ["json"],
        True,
    )

    class FakeClientNoBytes:
        pass

    install_fake_magika(monkeypatch, FakeClientNoBytes)
    assert _predict_python_magika_bytes(b'{"k": 1}') is None


def test_python_magika_path_io_guards_and_extensionless_formats(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-blocking O_NONBLOCK + fstat guards and extensionless code/text detection."""

    class StreamClient:
        def identify_stream(self, stream: BinaryIO) -> SimpleNamespace:
            data = stream.read()
            if data == b"raise_stream":
                msg = "corrupt stream"
                raise RuntimeError(msg)

            return content_dispatch(data)

        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            return content_dispatch(data)

    install_fake_magika(monkeypatch, StreamClient)
    assert _predict_python_magika_path(tmp_path / "missing") == (None, b"", None)
    empty_file = tmp_path / "empty_file"
    empty_file.write_bytes(b"")
    pred_empty, probe_empty, st_empty = _predict_python_magika_path(empty_file)
    assert pred_empty is None
    assert probe_empty == b""
    assert st_empty is not None
    err_stream = tmp_path / "err_stream"
    err_stream.write_bytes(b"raise_stream")
    pred_err, probe_err, st_err = _predict_python_magika_path(err_stream)
    assert pred_err is None
    assert probe_err == b"raise_stream"
    assert st_err is not None
    samples = {
        "extless_json": (b'{"service": "findfmt", "tier": 3}\n', "json"),
        "extless_yaml": (b"---\napiVersion: v1\nkind: ConfigMap\n", "yaml"),
        "extless_py": (b"def compute(x: int) -> int:\n    return x + 1\n", "python"),
        "extless_md": (b"# Title\n\n- item one\n", "markdown"),
        "extless_sh": (b"#!/bin/sh\necho ok\n", "shell"),
    }
    for name, (payload, expected_tag) in samples.items():
        target = tmp_path / name
        target.write_bytes(payload)
        info = _fallback.classify_file(target, classifiers="magika")
        assert expected_tag in info.tags
        assert "text" in info.tags

    makefile = tmp_path / "Makefile"
    makefile.write_bytes(b"plain prose without code features\n")
    chained_info = _fallback.classify_file(makefile, classifiers="magika,identify")
    assert "makefile" in chained_info.tags

    class BytesOnlyClient:
        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            return content_dispatch(data)

    install_fake_magika(monkeypatch, BytesOnlyClient)
    reset_python_magika_cache()
    info_bytes_only = _fallback.classify_file(
        tmp_path / "extless_json",
        classifiers="magika",
    )
    assert "json" in info_bytes_only.tags


def test_python_magika_low_level_os_error_and_non_regular_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise fstat OSError, non-regular fstat mode, and stream.read OSError safely across OSes."""
    sample = tmp_path / "sample"
    sample.write_bytes(b'{"a": 1}\n')

    class SimpleClient:
        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            return content_dispatch(data)

    install_fake_magika(monkeypatch, SimpleClient)
    real_fstat = os.fstat

    def _failing_fstat(_fd: int) -> os.stat_result:
        msg = "fstat failure"
        raise OSError(msg)

    monkeypatch.setattr(os, "fstat", _failing_fstat)
    assert _predict_python_magika_path(sample) == (None, b"", None)

    def _fifo_fstat(fd: int) -> os.stat_result:
        st = real_fstat(fd)
        vals = list(st)
        vals[0] = stat.S_IFIFO | 0o600
        return os.stat_result(vals)

    monkeypatch.setattr(os, "fstat", _fifo_fstat)
    pred_fifo, _, st_fifo = _predict_python_magika_path(sample)
    assert pred_fifo is None
    assert st_fifo is not None
    ctx_swapped = ClassifierContext(
        path=sample,
        str_path=str(sample),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=sample.stat(),
        read_header=lambda _n: b'{"a": 1}',
    )
    out_swapped = classify_with_magika(ctx_swapped)
    assert out_swapped.matched is False
    assert "file" not in out_swapped.tags
    monkeypatch.setattr(os, "fstat", real_fstat)

    class BrokenReader:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _n: int = -1) -> bytes:
            msg = "read failure"
            raise OSError(msg)

    real_close = os.close

    def _broken_fdopen(fd: int, _mode: str) -> BrokenReader:
        real_close(fd)
        return BrokenReader()

    monkeypatch.setattr(os, "fdopen", _broken_fdopen)
    assert _predict_python_magika_path(sample) == (None, b"", None)
