"""CLI, `--diagnostics`, fallback warnings, `puremagic` delegation, and `--offline` tests (#812)."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

import findfmt
from findfmt import (
    ClassificationOutcome,
    TraversalConfig,
    clear_classifiers,
    core,
    register_classifier,
)
from findfmt.classifiers import (
    is_puremagic_installed,
    magic_rust_backends,
    puremagic_backend,
)
from findfmt.classifiers.identify_backend import InspectionState
from findfmt.classifiers.magic_rust_backends import (
    classify_state_with_mimetype_detector,
)
from findfmt.cli import _tree_magic_diagnostics as tm_diag
from findfmt.cli._tree_magic_diagnostics import (
    emit_optional_backend_warnings,
    format_magic_rust_fallback_warnings,
)
from findfmt.cli.diagnostics import get_diagnostics
from tests.unit.test_classifiers.test_filetype_backend import PNG_BYTES
from tests.unit.test_classifiers.test_puremagic_backend import _make_fake_puremagic

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_diagnostics_labels_and_fallback_warnings_for_magic_rust_backends(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify `--diagnostics` labels and stderr warnings across active, uncompiled, and disabled."""
    assert format_magic_rust_fallback_warnings(("identify",)) == []
    emit_optional_backend_warnings(("identify",))
    assert capsys.readouterr().err == ""
    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_file_format_status", lambda: "active")
        mp.setattr(tm_diag, "get_mimetype_detector_status", lambda: "active")
        diag = get_diagnostics()
        assert "file_format: active" in diag
        assert "mimetype_detector: active" in diag
        assert format_magic_rust_fallback_warnings(("file_format", "mimetype_detector")) == []
    # When `puremagic` IS installed, inactive Rust backends delegate silently without warnings
    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_file_format_status", lambda: "disabled")
        mp.setattr(tm_diag, "is_puremagic_installed", lambda: True)
        assert format_magic_rust_fallback_warnings(("file_format",)) == []
    # When `puremagic` is NOT available, uncompiled / disabled backends emit localized warnings
    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_file_format_status", lambda: "not_compiled")
        mp.setattr(tm_diag, "get_mimetype_detector_status", lambda: "disabled")
        mp.setattr(tm_diag, "is_puremagic_installed", lambda: False)
        diag_deg = get_diagnostics()
        assert "file_format: not compiled (enable Cargo feature 'classifier-file-format')" in diag_deg
        assert "mimetype_detector: disabled (native extension inactive)" in diag_deg
        sole_warn = format_magic_rust_fallback_warnings(("file_format",))
        assert len(sole_warn) == 1
        assert "classifier-file-format" in sole_warn[0]
        assert "falling back to 'identify'" in sole_warn[0]
        chain_warns = format_magic_rust_fallback_warnings(
            ("file_format", "mimetype_detector"),
        )
        assert len(chain_warns) == 2
        assert "skipping to next classifier in chain" in chain_warns[0]
        assert "native Rust extension is inactive" in chain_warns[1]
        emit_optional_backend_warnings(("mimetype_detector",))
        assert "falling back to 'identify'" in capsys.readouterr().err


def _fake_png_puremagic() -> object:
    """Build a synthetic ``puremagic`` module double matching PNG headers on any Python >=3.11."""
    return _make_fake_puremagic(
        lambda data, _fn: (
            [SimpleNamespace(extension=".png", mime_type="image/png")] if data.startswith(b"\x89PNG") else []
        ),
    )


def test_pure_python_fallback_with_puremagic_and_uncompiled_gateway(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `FINDFMT_NO_EXTENSIONS=1`, uncompiled `puremagic` delegation, and mixed chains."""
    spoofed_png = tmp_path / "photo.dat"
    spoofed_png.write_bytes(PNG_BYTES)
    # 1. `FINDFMT_NO_EXTENSIONS=1` WITH `puremagic` available delegates to `puremagic`
    with monkeypatch.context() as mp:
        mp.setenv("FINDFMT_NO_EXTENSIONS", "1")
        mp.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
        mp.setitem(sys.modules, "puremagic", _fake_png_puremagic())
        assert is_puremagic_installed() is True
        for stage in ("file_format", "mimetype_detector"):
            pm_hit = findfmt.classify_file(spoofed_png, classifiers=stage)
            assert pm_hit.mime_type == "image/png"
            assert "png" in pm_hit.tags
            # Direct `ClassifierContext` path (`classify_with_*` via `--offline` / custom hook)
            pm_chain = findfmt.classify_file(
                spoofed_png,
                classifiers=(stage,),
                custom_classifier=lambda _ctx: None,
            )
            assert pm_chain.mime_type == "image/png"
            # Directory / non-file entry with `FINDFMT_NO_EXTENSIONS=1` passes unmatched cleanly,
            # and TOCTOU file replacement refreshes `InspectionState` metadata cross-platform!
            dir_info = findfmt.classify_file(tmp_path, classifiers=stage)
            assert dir_info.mime_type is None

        replacement_txt = tmp_path / "replaced.dat"
        replacement_txt.write_bytes(b"plain replacement\n")
        swapped_state = InspectionState(
            path=replacement_txt,
            str_path=str(replacement_txt),
            exists=True,
            is_file=True,
            is_symlink=False,
            follow_symlinks=False,
            follow_target=True,
            symlink_target=None,
            size_bytes=9999,
            stat_result=spoofed_png.stat(),
            is_executable=False,
        )
        swapped_out = classify_state_with_mimetype_detector(swapped_state)
        assert swapped_out.matched is False
        assert swapped_state.size_bytes == len(b"plain replacement\n")
    # Uncompiled native extension (`not_compiled`) routes through `puremagic` via gateway
    # while still preserving active native `infer_buffer_rs` in mixed `("infer", "file_format")` chains!
    infer_calls: list[int] = []

    def _fake_infer_buf(buf: bytes) -> tuple[str, str] | None:
        infer_calls.append(len(buf))
        return ("image/png", "png") if buf.startswith(b"\x89PNG") else None

    fake_uncompiled_ext = SimpleNamespace(
        infer_buffer_rs=_fake_infer_buf,
        file_format_status_rs=lambda: "not_compiled",
        mimetype_detector_status_rs=lambda: "not_compiled",
    )
    with monkeypatch.context() as mp:
        mp.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
        mp.setitem(sys.modules, "puremagic", _fake_png_puremagic())
        mp.setattr(core, "_get_rust_ext", lambda: fake_uncompiled_ext)
        uncomp_hit = core.classify_file(spoofed_png, classifiers="file_format")
        assert uncomp_hit.mime_type == "image/png"
        mixed_hit = core.classify_file(
            spoofed_png,
            classifiers=("infer", "file_format"),
        )
        assert mixed_hit.mime_type == "image/png"
        mixed_walk = list(
            core.find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"png"}),
                    classifiers=("infer", "file_format"),
                ),
            ),
        )
        assert [item.path.name for item in mixed_walk] == ["photo.dat"]
        assert len(infer_calls) >= 2


def test_pure_python_fallback_without_puremagic_degradation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `FINDFMT_NO_EXTENSIONS=1` without `puremagic` (and Python 3.11) degrades cleanly."""
    py_script = tmp_path / "worker.py"
    py_script.write_bytes(b"#!/usr/bin/env python3\nx = 1\n")
    with monkeypatch.context() as mp:
        mp.setenv("FINDFMT_NO_EXTENSIONS", "1")
        mp.setitem(sys.modules, "puremagic", None)
        assert is_puremagic_installed() is False
        for stage in ("file_format", "mimetype_detector"):
            sole_fb = findfmt.classify_file(py_script, classifiers=stage)
            assert "python" in sole_fb.tags
            chained_fb = findfmt.classify_file(
                tmp_path / "icon.png",
                classifiers=(stage, "mimetypes"),
            )
            assert chained_fb.mime_type == "image/png"
            register_classifier(
                "miss_tail",
                lambda _ctx: ClassificationOutcome(matched=False),
            )
            miss_fb = findfmt.classify_file(py_script, classifiers=(stage, "miss_tail"))
            assert miss_fb.mime_type is None
            assert "file" in miss_fb.tags
            clear_classifiers()
    # Simulated Python 3.11 runtime makes `is_puremagic_installed()` return False cleanly
    with monkeypatch.context() as mp:
        mp.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 11))
        assert magic_rust_backends.is_puremagic_installed() is False
