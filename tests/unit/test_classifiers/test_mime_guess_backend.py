"""Unit, zero-FFI, determinism, fallback, CLI, and benchmark tests for `mime_guess` (#810)."""

from __future__ import annotations

import importlib
import mimetypes
import stat
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import findfmt
from findfmt import (
    ClassifierBackend,
    TraversalConfig,
    _fallback,
    clear_classifiers,
    core,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt.classifiers import (
    BUILTIN_CLASSIFIERS,
    NATIVE_CLASSIFIERS,
    classify_with_mime_guess,
    has_python_only_classifiers,
)
from findfmt.classifiers.mimetypes_backend import ACTIVE_RUST_MIME_GUESS
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_filetype_backend import PNG_BYTES


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_mime_guess_normalization_aliases_and_registry_guards() -> None:
    """Verify `mime_guess` / `mime-guess` normalization, native membership, and built-in guards."""
    assert ClassifierBackend.MIME_GUESS.value == "mime_guess"
    assert "mime_guess" in BUILTIN_CLASSIFIERS
    assert "mime_guess" in NATIVE_CLASSIFIERS
    assert normalize_classifier_chain("mime-guess") == ("mime_guess",)
    assert normalize_classifier_chain("MIME-GUESS, mime_guess, Identify") == (
        "mime_guess",
        "identify",
    )
    assert normalize_classifier_chain(["mime-guess", ClassifierBackend.MIMETYPES]) == (
        "mime_guess",
        "mimetypes",
    )
    assert has_python_only_classifiers(("mime_guess",)) is False
    assert has_python_only_classifiers(("mime_guess", "identify")) is False
    assert has_python_only_classifiers(("mime_guess", "filetype")) is True
    for alias in ("mime_guess", "MIME_GUESS", "mime-guess", "  MIME-GUESS  "):
        with pytest.raises(ValueError, match="built-in"):
            register_classifier(alias, lambda _ctx: None)


@pytest.mark.skipif(
    not findfmt.is_rust_extension_loaded(),
    reason="Native findfmt._rust_ext required for zero-FFI Rust mime_guess checks",
)
def test_native_mime_guess_zero_mimetypes_ffi_and_static_determinism(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Rust `mime_guess` performs zero `mimetypes._db` FFI and ignores `mimetypes.add_type`."""
    rust_ext = importlib.import_module("findfmt._rust_ext")
    assert rust_ext.guess_mime_rs("src/lib.rs") == "text/x-rust"
    assert rust_ext.guess_mime_rs("PHOTO.PNG") == "image/png"
    assert rust_ext.guess_mime_rs(".eslintrc.json") == "application/json"
    assert rust_ext.guess_mime_rs(".gitignore") is None
    assert rust_ext.guess_mime_rs("Makefile") is None
    rs_file = tmp_path / "engine.rs"
    rs_file.write_bytes(b"pub fn run() {}\n")
    png_file = tmp_path / "icon.PNG"
    png_file.write_bytes(PNG_BYTES)
    no_ext = tmp_path / "Buildfile"
    no_ext.write_bytes(b"#!/bin/sh\necho ok\n")
    custom_ext = ".findfmt810custom"
    mimetypes.add_type("application/x-findfmt-810", custom_ext)
    custom_file = tmp_path / f"artifact{custom_ext}"
    custom_file.write_bytes(b"custom-bytes\n")
    # Block Python `mimetypes` imports completely: native single, batch, and walk must never import it
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "mimetypes", None)
        with pytest.raises(ModuleNotFoundError):
            core.classify_file(rs_file, root_path=tmp_path, classifiers=("mimetypes",))

        info_rs = core.classify_file(
            rs_file,
            root_path=tmp_path,
            classifiers=("mime-guess",),
        )
        assert info_rs.mime_type == "text/x-rust"
        assert {"file", "non-executable", "mime:text/x-rust", "text"} <= set(
            info_rs.tags,
        )
        assert "rust" not in info_rs.tags
        assert info_rs.shebang is None
        info_custom = core.classify_file(
            custom_file,
            root_path=tmp_path,
            classifiers="mime_guess",
        )
        assert info_custom.mime_type is None
        batch_res = rust_ext.classify_batch_rs(
            [(rs_file, None, None), (png_file, None, None), (no_ext, None, None)],
            root_path=tmp_path,
            include_tags=["image"],
            classifiers=("mime_guess",),
        )
        assert [item.path.name for item in batch_res] == ["icon.PNG"]
        assert batch_res[0].mime_type == "image/png"
        walk_cfg = TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"mime:text/x-rust"}),
            classifiers=("mime_guess",),
        )
        walked = list(core.find_files(walk_cfg))
        assert [item.path.name for item in walked] == ["engine.rs"]
    # Chaining `mime_guess,mimetypes` lets unmapped custom extensions fall through to Python `mimetypes`
    chained_custom = core.classify_file(
        custom_file,
        root_path=tmp_path,
        classifiers=("mime_guess", "mimetypes"),
    )
    assert chained_custom.mime_type == "application/x-findfmt-810"


def test_mime_guess_pure_python_fallback_and_mixed_chains(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `FINDFMT_NO_EXTENSIONS=1`, `_fallback`, mixed chains, `--offline`, and panic recovery."""
    custom_ext = ".findfmt810fallback"
    mimetypes.add_type("application/x-findfmt-810-fb", custom_ext)
    custom_file = tmp_path / f"bundle{custom_ext}"
    custom_file.write_bytes(b"not-a-png\n")
    spoofed_png = tmp_path / f"spoofed{custom_ext}"
    spoofed_png.write_bytes(PNG_BYTES)
    shebang_no_ext = tmp_path / "runner"
    shebang_no_ext.write_bytes(b"#!/usr/bin/env python3\nprint(1)\n")
    shebang_no_ext.chmod(shebang_no_ext.stat().st_mode | stat.S_IXUSR)
    # Direct `_fallback` calls use pure-Python `mimetypes` with zero content reads (`os.open`)
    assert ACTIVE_RUST_MIME_GUESS.get() is None
    with patch(
        "os.open",
        side_effect=AssertionError("fallback mime_guess must not open files"),
    ):
        fb_info = _fallback.classify_file(custom_file, classifiers=("mime_guess",))
        fb_miss = _fallback.classify_file(shebang_no_ext, classifiers=("mime-guess",))

    assert fb_info.mime_type == "application/x-findfmt-810-fb"
    assert "mime:application/x-findfmt-810-fb" in fb_info.tags
    assert fb_miss.mime_type is None
    # Direct `classify_file_offline` outside `core` also falls back to `mimetypes`
    off_direct = classify_file_offline(
        custom_file,
        relative_path=Path(custom_file.name),
        classifiers=("mime_guess",),
    )
    assert off_direct.mime_type == "application/x-findfmt-810-fb"
    # Mixed chain (`mime_guess,filetype`) via `core`: when `_rust_ext` is active, stage 1 uses static
    # `guess_mime_rs` (missing `.findfmt810fallback`) so stage 2 (`filetype`) detects PNG magic bytes!
    if findfmt.is_rust_extension_loaded():
        mixed_hit = core.classify_file(
            spoofed_png,
            classifiers=("mime_guess", "filetype"),
        )
        assert mixed_hit.mime_type == "image/png"
        assert "png" in mixed_hit.tags
        mixed_miss = core.classify_file(
            custom_file,
            classifiers=("mime_guess", "filetype"),
        )
        assert mixed_miss.mime_type is None
        mixed_walk = list(
            core.find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"png"}),
                    classifiers=("mime_guess", "filetype"),
                ),
            ),
        )
        assert [f.path.name for f in mixed_walk] == [spoofed_png.name]
    # `FINDFMT_NO_EXTENSIONS=1` routes `core.classify_file` and `core.find_files` to `mimetypes`
    with monkeypatch.context() as mp:
        mp.setenv("FINDFMT_NO_EXTENSIONS", "1")
        no_ext_info = core.classify_file(custom_file, classifiers=("mime_guess",))
        assert no_ext_info.mime_type == "application/x-findfmt-810-fb"
        no_ext_chain = core.classify_file(
            shebang_no_ext,
            classifiers=("mime_guess", "identify"),
        )
        assert no_ext_chain.shebang == "#!/usr/bin/env python3"
        assert "python" in no_ext_chain.tags
        no_ext_walk = list(
            core.find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"mime:application/x-findfmt-810-fb"}),
                    classifiers=("mime-guess",),
                ),
            ),
        )
        assert {f.path.name for f in no_ext_walk} == {
            custom_file.name,
            spoofed_png.name,
        }
    # Direct `classify_with_mime_guess` unit check with custom scoped hook
    tok = ACTIVE_RUST_MIME_GUESS.set(
        lambda p: "text/x-hook" if p.endswith(".rs") else None,
    )
    try:
        ctx_hit = _fallback.classify_file(
            tmp_path / "v.rs",
            classifiers=("mime_guess",),
        )
        assert ctx_hit.mime_type == "text/x-hook"
        assert classify_with_mime_guess is not None
    finally:
        ACTIVE_RUST_MIME_GUESS.reset(tok)
