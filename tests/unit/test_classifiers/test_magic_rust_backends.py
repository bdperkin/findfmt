"""Unit, container-accuracy, FIFO, zero-FFI, mixed-chain, and panic tests for #812."""

from __future__ import annotations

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
    clear_classifiers,
    core,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt import (
    classifier as py_classifier,
)
from findfmt.classifiers import (
    BUILTIN_CLASSIFIERS,
    MIMETYPE_DETECTOR_HEADER_BYTES,
    NATIVE_CLASSIFIERS,
    classify_with_file_format,
    classify_with_mimetype_detector,
    ensure_classifier_chain_available,
    has_python_only_classifiers,
)
from findfmt.classifiers.magic_rust_backends import (
    ACTIVE_RUST_FILE_FORMAT_BUFFER,
    ACTIVE_RUST_FILE_FORMAT_PATH,
    ACTIVE_RUST_MIMETYPE_DETECTOR,
)
from tests.unit.test_classifiers.test_filetype_backend import PDF_BYTES, PNG_BYTES

SVG_BYTES = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="8"></svg>\n'
HTML_BYTES = b"<!DOCTYPE html>\n<html><head><title>t</title></head><body>ok</body></html>\n"


def _build_cfb_bytes(clsid_le: bytes) -> bytes:
    """Build a minimal 1024-byte Compound File Binary v3 envelope with ``clsid_le`` at offset 592."""
    buf = bytearray(1024)
    buf[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    buf[26:28] = (0x0003).to_bytes(2, "little")
    buf[48:52] = (0).to_bytes(4, "little")
    buf[592:608] = clsid_le
    return bytes(buf)


def _build_matroska_bytes() -> bytes:
    """Build a minimal EBML Matroska video header with an H.264 video track."""
    return (
        b"\x1a\x45\xdf\xa3\x8b\x42\x82\x88matroska"
        b"\x18\x53\x80\x67\x99"
        b"\x16\x54\xae\x6b\x94"
        b"\xae\x92\x86\x8fV_MPEG4/ISO/AVC"
    )


def _write_container_suite(base: Path) -> dict[str, Path]:
    """Write `.docx`, `.xlsx`, `.epub`, `.mkv`, `.pdf`, CFB `.doc`/`.xls`, and `.zip` fixtures."""
    docx_padded = base / "padded_word.bin"
    with zipfile.ZipFile(docx_padded, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("docProps/padding.txt", "P" * 5000)
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")

    docx_compact = base / "compact_word.bin"
    with zipfile.ZipFile(docx_compact, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")

    xlsx_doc = base / "sheet.bin"
    with zipfile.ZipFile(xlsx_doc, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")

    epub_doc = base / "ebook.bin"
    with zipfile.ZipFile(epub_doc, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", "<container/>")

    generic_zip = base / "bundle.bin"
    with zipfile.ZipFile(generic_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("notes/readme.txt", "hello\n")

    mkv_clip = base / "movie.bin"
    mkv_clip.write_bytes(_build_matroska_bytes())

    pdf_doc = base / "paper.bin"
    pdf_doc.write_bytes(PDF_BYTES)

    cfb_doc = base / "legacy_word.bin"
    cfb_doc.write_bytes(
        _build_cfb_bytes(b"\x06\x09\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46"),
    )
    cfb_xls = base / "legacy_sheet.bin"
    cfb_xls.write_bytes(
        _build_cfb_bytes(b"\x20\x08\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46"),
    )

    return {
        "docx_padded": docx_padded,
        "docx_compact": docx_compact,
        "xlsx": xlsx_doc,
        "epub": epub_doc,
        "zip": generic_zip,
        "mkv": mkv_clip,
        "pdf": pdf_doc,
        "doc": cfb_doc,
        "xls": cfb_xls,
    }


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_magic_rust_normalization_aliases_and_rust_ext_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `file_format` and `mimetype_detector` registry aliases, guards, and `_rust_ext`."""
    assert ClassifierBackend.FILE_FORMAT.value == "file_format"
    assert ClassifierBackend.MIMETYPE_DETECTOR.value == "mimetype_detector"
    assert MIMETYPE_DETECTOR_HEADER_BYTES == 3072
    assert {"file_format", "mimetype_detector"} <= BUILTIN_CLASSIFIERS
    assert {"file_format", "mimetype_detector"} <= NATIVE_CLASSIFIERS
    assert normalize_classifier_chain("file-format, MIMETYPE-DETECTOR, file_format, identify") == (
        "file_format",
        "mimetype_detector",
        "identify",
    )
    assert has_python_only_classifiers(("file_format", "mimetype_detector")) is False

    for alias in ("file_format", "file-format", "mimetype_detector", "mimetype-detector"):
        with pytest.raises(ValueError, match="built-in"):
            register_classifier(alias, lambda _ctx: None)

    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "puremagic", None)
        ensure_classifier_chain_available(("file_format", "mimetype_detector"))

    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        assert rust_ext.file_format_status_rs() in {"active", "not_compiled"}
        assert rust_ext.mimetype_detector_status_rs() in {"active", "not_compiled"}
        if rust_ext.file_format_status_rs() == "active":
            assert rust_ext.file_format_buffer_rs(PNG_BYTES) == ("image/png", "png")
            assert rust_ext.file_format_buffer_rs(b"plain text\n") is None
            assert rust_ext.file_format_buffer_rs(b"") is None

        if rust_ext.mimetype_detector_status_rs() == "active":
            assert rust_ext.mimetype_detector_buffer_rs(PNG_BYTES) == ("image/png", "png", [])
            html_hit = rust_ext.mimetype_detector_buffer_rs(HTML_BYTES)
            assert html_hit is not None
            assert html_hit[0] == "text/html"
            assert html_hit[1] == "html"
            assert "text/plain" in html_hit[2]
            assert rust_ext.mimetype_detector_buffer_rs(b"plain text\n") is None
            assert rust_ext.mimetype_detector_buffer_rs(b"") is None


@pytest.mark.skipif(
    core.get_file_format_status() != "active" or core.get_mimetype_detector_status() != "active",
    reason="Active native file_format and mimetype_detector features required",
)
def test_container_accuracy_matrix_zero_ffi_and_fifo_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `.docx`, `.xlsx`, `.epub`, `.mkv`, `.pdf`, CFB `.doc`/`.xls`, `.zip`, and FIFOs."""
    fixtures = _write_container_suite(tmp_path)
    script = tmp_path / "deploy_job"
    script.write_bytes(b"#!/usr/bin/env python3\nprint('ok')\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)

    expected_ff = (
        ("docx_padded", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
        ("docx_compact", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
        ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
        ("epub", "application/epub+zip", "epub"),
        ("zip", "application/zip", "zip"),
        ("mkv", "video/matroska", "mkv"),
        ("pdf", "application/pdf", "pdf"),
        ("doc", "application/msword", "doc"),
        ("xls", "application/vnd.ms-excel", "xls"),
    )

    # Zero FFI calls to Python `mimetypes` or `puremagic` across single, batch, and walk
    rust_ext = importlib.import_module("findfmt._rust_ext")
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "mimetypes", None)
        mp.setitem(sys.modules, "puremagic", None)

        for key, exp_mime, exp_ext in expected_ff:
            info = findfmt.classify_file(fixtures[key], classifiers="file-format")
            assert info.mime_type == exp_mime
            assert {"file", "binary", exp_ext, f"mime:{exp_mime}"} <= info.tags
            assert rust_ext.file_format_path_rs(fixtures[key]) == (exp_mime, exp_ext)

        # Bounded 3 KB `mimetype_detector` sees padded >4 KB `.docx` as `application/zip`,
        # whereas compact `.docx`, `.epub`, `.mkv`, `.pdf`, and generic `.zip` match within 3 KB!
        padded_md = findfmt.classify_file(fixtures["docx_padded"], classifiers="mimetype-detector")
        assert padded_md.mime_type == "application/zip"
        compact_md = findfmt.classify_file(fixtures["docx_compact"], classifiers="mimetype_detector")
        assert compact_md.mime_type == (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert {"docx", "mime:application/zip"} <= compact_md.tags
        assert findfmt.classify_file(fixtures["epub"], classifiers="mimetype_detector").mime_type == (
            "application/epub+zip"
        )
        assert findfmt.classify_file(fixtures["pdf"], classifiers="mimetype_detector").mime_type == (
            "application/pdf"
        )

        batch_hits = rust_ext.classify_batch_rs(
            [(fixtures["docx_padded"], None, None), (script, None, None)],
            include_tags=["docx"],
            classifiers=("file_format",),
        )
        assert [item.path.name for item in batch_hits] == ["padded_word.bin"]

        walk_hits = list(
            rust_ext.find_files_rs(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"mkv", "xls"}),
                    classifiers=("file_format",),
                ),
            ),
        )
        assert sorted(item.relative_path.name for item in walk_hits) == [
            "legacy_sheet.bin",
            "movie.bin",
        ]

    # Both `file_format` and `mimetype_detector` recognize `#!/usr/bin/env python3` as
    # `text/x-python` (`py`), while plain `.py` files without `#!` fall through to `identify`!
    plain_py = tmp_path / "helper.py"
    plain_py.write_bytes(b"value = 42\n")
    for magic_stage in ("file_format", "mimetype_detector"):
        sb_hit = findfmt.classify_file(script, classifiers=magic_stage)
        assert sb_hit.mime_type == "text/x-python"
        assert {"py", "text", "mime:text/x-python"} <= sb_hit.tags

        fallthrough = findfmt.classify_file(plain_py, classifiers=(magic_stage, "identify"))
        assert "python" in fallthrough.tags

    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "named.pipe"
        os.mkfifo(fifo)
        for magic_stage in ("file_format", "mimetype_detector"):
            fifo_info = findfmt.classify_file(fifo, classifiers=magic_stage)
            assert fifo_info.mime_type is None
            assert "file" not in fifo_info.tags


def _synthetic_ctx(
    path: Path,
    *,
    exists: bool = True,
    payload: bytes = b"",
    stat_result: os.stat_result | None = None,
) -> ClassifierContext:
    """Build a synthetic ``ClassifierContext`` for unit tests."""
    return ClassifierContext(
        path=path,
        str_path=str(path),
        exists=exists,
        is_file=exists,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=stat_result,
        read_header=lambda _n: payload,
    )


def test_mixed_chains_synthetic_contexts_and_panic_recovery(tmp_path: Path) -> None:
    """Verify mixed chains, synthetic contexts, compound extensions, and panic recovery (#812)."""
    svg_file = tmp_path / "vector.dat"
    svg_file.write_bytes(SVG_BYTES)
    txt_file = tmp_path / "note.custom"
    txt_file.write_bytes(b"plain note\n")

    register_classifier(
        "tail_custom",
        lambda _ctx: ClassificationOutcome(
            matched=True,
            tags=frozenset({"custom_hit"}),
            mime_type="text/x-custom",
        ),
    )

    if core.get_file_format_status() == "active" and core.get_mimetype_detector_status() == "active":
        for stage in ("file_format", "mimetype_detector"):
            hit_svg = findfmt.classify_file(svg_file, classifiers=(stage, "tail_custom"))
            assert hit_svg.mime_type == "image/svg+xml"
            assert "svg" in hit_svg.tags

            hit_txt = findfmt.classify_file(txt_file, classifiers=(stage, "tail_custom"))
            assert hit_txt.mime_type == "text/x-custom"
            assert "custom_hit" in hit_txt.tags

    # Direct synthetic context coverage (absent entry, `stat_result=None` buffer hook, compound ext)
    absent_ctx = _synthetic_ctx(tmp_path / "absent.bin", exists=False)
    assert classify_with_file_format(absent_ctx).matched is False
    assert classify_with_mimetype_detector(absent_ctx).matched is False

    empty_file = tmp_path / "empty.dat"
    empty_file.write_bytes(b"")
    synth_ctx = _synthetic_ctx(tmp_path / "virtual_only.bin", payload=b"ARCHIVE")
    empty_synth_ctx = _synthetic_ctx(tmp_path / "virtual_empty.bin")
    ff_tok = ACTIVE_RUST_FILE_FORMAT_BUFFER.set(
        lambda buf: ("text/x-archive", ".tar.gz") if buf == b"ARCHIVE" else None,
    )
    md_tok = ACTIVE_RUST_MIMETYPE_DETECTOR.set(
        lambda buf: (
            ("application/x-tar", "tar.gz", ["application/gzip"])
            if buf == b"ARCHIVE"
            else (("image/svg+xml", "svg", ["text/plain"]) if buf in {b"SVG", SVG_BYTES} else None)
        ),
    )
    try:
        ff_out = classify_with_file_format(synth_ctx)
        assert ff_out.matched is True
        assert {"text", "tar.gz", "gz", "mime:text/x-archive"} <= ff_out.tags
        assert (
            classify_with_file_format(
                _synthetic_ctx(svg_file, payload=b"ARCHIVE", stat_result=svg_file.stat()),
            ).matched
            is True
        )
        assert classify_with_file_format(empty_synth_ctx).matched is False

        md_out = classify_with_mimetype_detector(synth_ctx)
        assert md_out.matched is True
        assert {"binary", "tar.gz", "gz", "mime:application/gzip"} <= md_out.tags
        md_svg = classify_with_mimetype_detector(_synthetic_ctx(tmp_path / "v.bin", payload=b"SVG"))
        assert {"text", "svg", "mime:text/plain"} <= md_svg.tags
        assert (
            classify_with_mimetype_detector(_synthetic_ctx(tmp_path / "m.bin", payload=b"MISS")).matched
            is False
        )
        assert classify_with_mimetype_detector(empty_synth_ctx).matched is False
        assert py_classifier.classify_file(svg_file, classifiers="mimetype_detector").mime_type == (
            "image/svg+xml"
        )
        assert py_classifier.classify_file(
            empty_file,
            classifiers=("mimetype_detector", "tail_custom"),
        ).mime_type == ("text/x-custom")
    finally:
        ACTIVE_RUST_MIMETYPE_DETECTOR.reset(md_tok)
        ACTIVE_RUST_FILE_FORMAT_BUFFER.reset(ff_tok)

    path_only_tok = ACTIVE_RUST_FILE_FORMAT_PATH.set(
        lambda p: ("image/png", "png") if Path(p).name == "vector.dat" else None,
    )
    try:
        assert classify_with_file_format(synth_ctx).matched is False
        assert py_classifier.classify_file(svg_file, classifiers="file_format").mime_type == "image/png"
        assert py_classifier.classify_file(
            txt_file,
            classifiers=("file_format", "tail_custom"),
        ).mime_type == ("text/x-custom")
    finally:
        ACTIVE_RUST_FILE_FORMAT_PATH.reset(path_only_tok)
