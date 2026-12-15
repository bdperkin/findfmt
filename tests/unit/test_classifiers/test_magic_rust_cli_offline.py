"""CLI `--from-file`, `--offline`, feature-status panic, and direct file_format hook tests (#812)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from tools.benchmark import build_parser, measure_traversal
from typer.testing import CliRunner

from findfmt import clear_classifiers, core
from findfmt._native_hooks import read_feature_status
from findfmt.classifiers import (
    classify_with_file_format,
    classify_with_mimetype_detector,
    is_puremagic_installed,
    magic_rust_backends,
    puremagic_backend,
)
from findfmt.cli.main import app
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_filetype_backend import PNG_BYTES
from tests.unit.test_classifiers.test_magic_rust_backends import _synthetic_ctx
from tests.unit.test_classifiers.test_magic_rust_cli import _fake_png_puremagic

RUNNER = CliRunner()


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_magic_rust_cli_from_file_offline_and_benchmark(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CLI `--from-file`, `--offline` degradation, and `tools/benchmark.py` (#812)."""
    (tmp_path / "photo.dat").write_bytes(PNG_BYTES)
    (tmp_path / "worker.py").write_bytes(b"#!/usr/bin/env python3\nx = 1\n")
    manifest = tmp_path / "manifest.txt"
    manifest.write_bytes(b"photo.dat\nworker.py\n")
    for flag in ("file-format", "mimetype-detector"):
        off_sole = classify_file_offline(
            Path("worker.py"),
            relative_path=Path("worker.py"),
            classifiers=flag,
        )
        assert "python" in off_sole.tags
        off_chain = classify_file_offline(
            Path("photo.png"),
            relative_path=Path("photo.png"),
            classifiers=(flag, "mimetypes"),
        )
        assert off_chain.mime_type == "image/png"
        # Pure-Python without `puremagic` (e.g. Python 3.11 fallback job) degrades to `identify`
        with monkeypatch.context() as mp:
            mp.setenv("FINDFMT_NO_EXTENSIONS", "1")
            mp.setitem(sys.modules, "puremagic", None)
            res_fb = RUNNER.invoke(
                app,
                [
                    "--no-config",
                    "--from-file",
                    str(manifest),
                    "--classifier",
                    flag,
                    "-t",
                    "python",
                    str(tmp_path),
                ],
            )
            assert res_fb.exit_code == 0
            assert "worker.py" in res_fb.stdout

    parsed_ff = build_parser().parse_args(
        ["--target-dir", str(tmp_path), "--classifier", "file_format", "--tag", "png"],
    )
    assert parsed_ff.classifier == "file_format"
    has_both_active = (
        core.get_file_format_status() == "active" and core.get_mimetype_detector_status() == "active"
    )
    if has_both_active or is_puremagic_installed():
        for flag in ("file-format", "mimetype-detector"):
            res_cli = RUNNER.invoke(
                app,
                [
                    "--no-config",
                    "--from-file",
                    str(manifest),
                    "--classifier",
                    flag,
                    "-t",
                    "png",
                    "--list-tags",
                    str(tmp_path),
                ],
            )
            assert res_cli.exit_code == 0
            assert "photo.dat" in res_cli.stdout
            assert "worker.py" not in res_cli.stdout

        assert (
            measure_traversal(
                tmp_path,
                "ff_unit",
                tag_filter="png",
                classifiers="file_format",
            ).files_count
            == 1
        )
        assert (
            measure_traversal(
                tmp_path,
                "md_unit",
                tag_filter="png",
                classifiers="mimetype_detector",
            ).files_count
            == 1
        )


class _FakePyO3PanicError(BaseException):
    """Simulate ``pyo3_runtime.PanicException`` for ``read_feature_status`` unit tests."""


_FakePyO3PanicError.__module__ = "pyo3_runtime"
_FakePyO3PanicError.__name__ = "PanicException"


def _panicking_feature_status() -> str:
    msg = "simulated status panic"
    raise _FakePyO3PanicError(msg)


def _failing_feature_status() -> str:
    msg = "unexpected status error"
    raise RuntimeError(msg)


def test_read_feature_status_panic_vs_error() -> None:
    """Verify ``read_feature_status`` recovers from PyO3 panics and propagates Python errors."""
    assert read_feature_status(None, "file_format_status_rs") == "disabled"
    panicking_ext = SimpleNamespace(file_format_status_rs=_panicking_feature_status)
    assert read_feature_status(panicking_ext, "file_format_status_rs") == "disabled"
    failing_ext = SimpleNamespace(file_format_status_rs=_failing_feature_status)
    with pytest.raises(RuntimeError, match="unexpected status error"):
        read_feature_status(failing_ext, "file_format_status_rs")


def test_direct_classify_with_file_format_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover direct ``classify_with_file_format`` path-hook, empty-ext, and fallback branches."""
    sample = tmp_path / "sample.dat"
    sample.write_bytes(PNG_BYTES)
    ctx = _synthetic_ctx(sample, payload=PNG_BYTES, stat_result=sample.stat())
    # Path hook active + empty extension string (`clean_ext == ""`)
    path_tok = magic_rust_backends.ACTIVE_RUST_FILE_FORMAT_PATH.set(
        lambda _p: ("application/x-custom", ""),
    )
    try:
        hit = classify_with_file_format(ctx)
        assert hit.matched is True
        assert hit.mime_type == "application/x-custom"
        assert "mime:application/x-custom" in hit.tags
    finally:
        magic_rust_backends.ACTIVE_RUST_FILE_FORMAT_PATH.reset(path_tok)
    # Neither path nor buffer hook active -> `puremagic` delegation vs unmatched pass-through
    with monkeypatch.context() as mp:
        mp.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
        mp.setitem(sys.modules, "puremagic", _fake_png_puremagic())
        pm_out = classify_with_file_format(ctx)
        assert pm_out.matched is True
        assert pm_out.mime_type == "image/png"
        assert classify_with_mimetype_detector(ctx).mime_type == "image/png"

    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "puremagic", None)
        miss_out = classify_with_file_format(ctx)
        assert miss_out.matched is False
        assert "file" in miss_out.tags
        assert classify_with_mimetype_detector(ctx).matched is False
