"""Unit, magic-signature, OLE2, zero-FFI, mixed-chain, and parity tests for `infer` (#811)."""

from __future__ import annotations

import gzip
import importlib
import os
import stat
import sys
import zipfile
from pathlib import Path

import pytest

import findfmt
from findfmt import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    TraversalConfig,
    _fallback,
    clear_classifiers,
    core,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt.classifiers import (
    BUILTIN_CLASSIFIERS,
    INFER_HEADER_BYTES,
    NATIVE_CLASSIFIERS,
    classify_with_infer,
    ensure_classifier_chain_available,
    has_python_only_classifiers,
    is_filetype_installed,
)
from findfmt.classifiers.infer_backend import ACTIVE_RUST_INFER
from tests.unit.test_classifiers.test_filetype_backend import PDF_BYTES, PNG_BYTES

WASM_BYTES = b"\x00asm\x01\x00\x00\x00"
MP3_BYTES = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 32
HTML_BYTES = b"<!DOCTYPE html>\n<html><body>hello</body></html>\n"
OLE2_BYTES = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_infer_normalization_registry_and_rust_ext_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `infer` registry membership, zero-extra availability, and `_rust_ext.infer_buffer_rs`."""
    assert ClassifierBackend.INFER.value == "infer"
    assert INFER_HEADER_BYTES == 8192
    assert "infer" in BUILTIN_CLASSIFIERS
    assert "infer" in NATIVE_CLASSIFIERS
    assert normalize_classifier_chain("INFER, mime_guess, infer, identify") == (
        "infer",
        "mime_guess",
        "identify",
    )
    assert has_python_only_classifiers(("infer",)) is False
    assert has_python_only_classifiers(("mime_guess", "infer", "identify")) is False
    with pytest.raises(ValueError, match="built-in"):
        register_classifier("infer", lambda _ctx: None)
    # `ensure_classifier_chain_available` never requires optional `filetype` for `infer`
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "filetype", None)
        ensure_classifier_chain_available(("infer",))
        assert is_filetype_installed() is False

    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        assert rust_ext.infer_buffer_rs(PNG_BYTES) == ("image/png", "png")
        assert rust_ext.infer_buffer_rs(PDF_BYTES) == ("application/pdf", "pdf")
        assert rust_ext.infer_buffer_rs(WASM_BYTES) == ("application/wasm", "wasm")
        assert rust_ext.infer_buffer_rs(HTML_BYTES) == ("text/html", "html")
        assert rust_ext.infer_buffer_rs(OLE2_BYTES) is None
        assert rust_ext.infer_buffer_rs(b"#!/usr/bin/env python3\n") is None
        assert rust_ext.infer_buffer_rs(b"plain text\n") is None
        assert rust_ext.infer_buffer_rs(b"") is None


def test_infer_magic_fixtures_zero_mimetypes_ffi_and_fifo_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify images, archives, PDFs, binaries, audio, HTML, `#!` fallthrough, zero FFI, and FIFOs."""
    spoofed_png = tmp_path / "spoofed.txt"
    spoofed_png.write_bytes(PNG_BYTES)
    pdf_doc = tmp_path / "report.bin"
    pdf_doc.write_bytes(PDF_BYTES)
    wasm_mod = tmp_path / "module.dat"
    wasm_mod.write_bytes(WASM_BYTES)
    mp3_clip = tmp_path / "track.raw"
    mp3_clip.write_bytes(MP3_BYTES)
    zip_arch = tmp_path / "bundle.unknown"
    with zipfile.ZipFile(zip_arch, "w") as zf:
        zf.writestr("hello.txt", "ok\n")

    gz_arch = tmp_path / "data.blob"
    gz_arch.write_bytes(gzip.compress(b"payload"))
    script = tmp_path / "deploy_job"
    script.write_bytes(b"#!/usr/bin/env python3\nprint('ok')\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    for target, expected_mime, expected_ext, media_tag in (
        (spoofed_png, "image/png", "png", "image"),
        (pdf_doc, "application/pdf", "pdf", "application"),
        (wasm_mod, "application/wasm", "wasm", "application"),
        (mp3_clip, "audio/mpeg", "mp3", "audio"),
        (zip_arch, "application/zip", "zip", "application"),
        (gz_arch, "application/gzip", "gz", "application"),
    ):
        info = findfmt.classify_file(target, classifiers="infer")
        assert info.mime_type == expected_mime
        assert {
            "file",
            "binary",
            expected_ext,
            media_tag,
            f"mime:{expected_mime}",
        } <= info.tags
        assert info.shebang is None
    # Chained `infer,identify` shares the single header read and resolves `#!`
    chained_script = findfmt.classify_file(script, classifiers=("infer", "identify"))
    assert "python" in chained_script.tags
    assert chained_script.shebang == "#!/usr/bin/env python3"
    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        html_page = tmp_path / "page.dat"
        html_page.write_bytes(HTML_BYTES)
        html_info = rust_ext.classify_file(html_page, classifiers=("infer",))
        assert html_info.mime_type == "text/html"
        assert {"file", "text", "html", "mime:text/html"} <= html_info.tags
        assert "binary" not in html_info.tags
        # Zero FFI calls to Python `mimetypes` across single-file, batch, and walker entrypoints
        with monkeypatch.context() as mp:
            mp.setitem(sys.modules, "mimetypes", None)
            assert rust_ext.classify_file_rs(spoofed_png, classifiers=("infer",)).mime_type == "image/png"
            batch_hits = rust_ext.classify_batch_rs(
                [(spoofed_png, None, None), (script, None, None)],
                include_tags=["png"],
                classifiers=("infer",),
            )
            assert [item.path.name for item in batch_hits] == ["spoofed.txt"]
            walk_hits = list(
                rust_ext.find_files_rs(
                    TraversalConfig(
                        root_paths=(tmp_path,),
                        include_tags=frozenset({"image"}),
                        classifiers=("infer",),
                    ),
                ),
            )
            assert [item.relative_path.name for item in walk_hits] == ["spoofed.txt"]
        # Parity between native Rust `infer` and pure-Python `filetype` on binary signatures
        for sample in (spoofed_png, pdf_doc, wasm_mod, mp3_clip, zip_arch, gz_arch):
            rs_info = rust_ext.classify_file(
                sample,
                root_path=tmp_path,
                classifiers=("infer",),
            )
            py_info = _fallback.classify_file(
                sample,
                root_path=tmp_path,
                classifiers=("filetype",),
            )
            assert rs_info == py_info

    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "named.pipe"
        os.mkfifo(fifo_path)
        fifo_info = findfmt.classify_file(fifo_path, classifiers="infer")
        assert fifo_info.mime_type is None
        assert "file" not in fifo_info.tags


def test_infer_ole2_compound_documents_fall_through(tmp_path: Path) -> None:
    """Ensure 8-byte OLE2 `.xls`/`.ppt`/`.msi` headers are never misclassified as Word `.doc`."""
    xls_file = tmp_path / "sheet.xls"
    xls_file.write_bytes(OLE2_BYTES)
    ppt_file = tmp_path / "slides.ppt"
    ppt_file.write_bytes(OLE2_BYTES)
    msi_file = tmp_path / "installer.msi"
    msi_file.write_bytes(OLE2_BYTES)
    for ole_doc in (xls_file, ppt_file, msi_file):
        sole_ole = findfmt.classify_file(ole_doc, classifiers="infer")
        assert sole_ole.mime_type is None
        assert "doc" not in sole_ole.tags
        chained_ole = findfmt.classify_file(ole_doc, classifiers=("infer", "identify"))
        assert "doc" not in chained_ole.tags
        assert chained_ole.mime_type != "application/msword"


def test_infer_mixed_chains_and_direct_context_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify mixed chains scope `ACTIVE_RUST_INFER` and cover all `classify_with_infer` branches."""
    png_file = tmp_path / "icon.bin"
    png_file.write_bytes(PNG_BYTES)
    txt_file = tmp_path / "plain.note"
    txt_file.write_bytes(b"just notes\n")
    seen_paths: list[str] = []

    def _custom_tail(ctx: ClassifierContext) -> ClassificationOutcome:
        seen_paths.append(ctx.path.name)
        return ClassificationOutcome(
            matched=True,
            tags=frozenset({"note_custom"}),
            mime_type="text/x-note",
        )

    register_classifier("custom_tail", _custom_tail)
    if core.is_rust_extension_loaded():
        with monkeypatch.context() as mp:
            mp.setitem(sys.modules, "filetype", None)
            noop_custom = findfmt.classify_file(
                png_file,
                classifiers="infer",
                custom_classifier=lambda _ctx: None,
            )
            assert noop_custom.mime_type == "image/png"
            assert "png" in noop_custom.tags
            png_res = findfmt.classify_file(
                png_file,
                classifiers=("infer", "custom_tail"),
            )
            assert png_res.mime_type == "image/png"
            assert seen_paths == []
            txt_res = findfmt.classify_file(
                txt_file,
                classifiers=("infer", "custom_tail"),
            )
            assert txt_res.mime_type == "text/x-note"
            assert seen_paths == ["plain.note"]
            found = list(
                findfmt.find_files(
                    TraversalConfig(
                        root_paths=(tmp_path,),
                        include_tags=frozenset({"png", "note_custom"}),
                        classifiers=("infer", "custom_tail"),
                    ),
                ),
            )
            assert sorted(f.relative_path.name for f in found) == [
                "icon.bin",
                "plain.note",
            ]
    # Direct `classify_with_infer` coverage: non-existent context, `text/*` hit, and empty extension
    missing_ctx = ClassifierContext(
        path=tmp_path / "absent.bin",
        str_path=str(tmp_path / "absent.bin"),
        exists=False,
        is_file=False,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"",
    )
    file_ctx = ClassifierContext(
        path=png_file,
        str_path=str(png_file),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"header",
    )
    tok_empty_ext = ACTIVE_RUST_INFER.set(lambda _buf: ("application/octet-stream", ""))
    try:
        assert classify_with_infer(missing_ctx).matched is False
        out_no_ext = classify_with_infer(file_ctx)
        assert out_no_ext.matched is True
        assert out_no_ext.tags == frozenset(
            {
                "file",
                "non-executable",
                "binary",
                "application",
                "mime:application/octet-stream",
            },
        )
    finally:
        ACTIVE_RUST_INFER.reset(tok_empty_ext)

    tok_text = ACTIVE_RUST_INFER.set(lambda _buf: ("text/xml", "xml"))
    try:
        out_xml = classify_with_infer(file_ctx)
        assert out_xml.matched is True
        assert {
            "file",
            "non-executable",
            "text",
            "xml",
            "mime:text/xml",
        } == out_xml.tags
    finally:
        ACTIVE_RUST_INFER.reset(tok_text)
