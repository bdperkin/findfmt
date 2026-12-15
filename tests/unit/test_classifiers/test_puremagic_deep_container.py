"""Deep container and PUREMAGIC_DEEPSCAN integration tests for `puremagic` (#114)."""

from __future__ import annotations

import importlib
import os
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from findfmt import core
from tests.unit.test_classifiers.test_puremagic_backend import PNG_BYTES


def _write_ooxml(path: Path, part_name: str, content_type: str) -> None:
    """Write a minimal ECMA-376 OOXML ZIP archive to `path`."""
    ct_xml = f'<Types><Override PartName="{part_name}" ContentType="{content_type}"/></Types>'.encode()
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "_rels/.rels",
            b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>',
        )
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr(part_name.lstrip("/"), b"<root/>")


@pytest.mark.skipif(
    sys.version_info < (3, 12),
    reason="puremagic>=2 requires Python >=3.12",
)
def test_real_puremagic_deep_container_and_deepscan_env_control(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify real `puremagic` v2+ deep container scan, TOCTOU fd binding, and `PUREMAGIC_DEEPSCAN`."""
    monkeypatch.setenv("PUREMAGIC_DEEPSCAN", "1")
    docx_no_ext = tmp_path / "mystery_word_bundle"
    _write_ooxml(
        docx_no_ext,
        "/word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    )
    xlsx_no_ext = tmp_path / "mystery_sheet"
    _write_ooxml(
        xlsx_no_ext,
        "/xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    )
    apk_file = tmp_path / "package.bin"
    with zipfile.ZipFile(apk_file, "w") as zf:
        zf.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\n")
        zf.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00")

    cbz_file = tmp_path / "comic.cbz"
    with zipfile.ZipFile(cbz_file, "w") as zf:
        zf.writestr("page01.png", PNG_BYTES)

    png_spoofed = tmp_path / "photo.txt"
    png_spoofed.write_bytes(PNG_BYTES)
    plain_yaml = tmp_path / "config.yaml"
    plain_yaml.write_text("service:\n  port: 8080\n", encoding="utf-8")
    docx_res = core.classify_file(docx_no_ext, classifiers=("puremagic",))
    assert docx_res.mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert {"file", "binary", "docx", "application"} <= set(docx_res.tags)
    xlsx_res = core.classify_file(xlsx_no_ext, classifiers=("puremagic",))
    assert xlsx_res.mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert "xlsx" in xlsx_res.tags
    apk_res = core.classify_file(apk_file, classifiers=("puremagic",))
    assert apk_res.mime_type == "application/vnd.android.package-archive"
    assert {"apk", "binary"} <= set(apk_res.tags)
    cbz_res = core.classify_file(cbz_file, classifiers=("puremagic",))
    assert cbz_res.mime_type == "application/vnd.comicbook+zip"
    assert {"cbz", "binary"} <= set(cbz_res.tags)
    if hasattr(os, "mkfifo"):
        real_pm = importlib.import_module("puremagic")
        orig_magic_stream = real_pm.magic_stream
        swapped_docx = tmp_path / "race_word_bundle"
        _write_ooxml(
            swapped_docx,
            "/word/document.xml",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        )

        def _swap_then_scan(
            stream: object,
            filename: Path | str | None = None,
        ) -> object:
            swapped_docx.unlink()
            os.mkfifo(swapped_docx)
            return orig_magic_stream(stream, filename)

        with patch.object(real_pm, "magic_stream", side_effect=_swap_then_scan):
            raced = core.classify_file(swapped_docx, classifiers=("puremagic",))

        assert "docx" in raced.tags

    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    png_res = core.classify_file(png_spoofed, classifiers=("puremagic",))
    assert png_res.mime_type == "image/png"
    assert {"png", "binary", "image", "mime:image/png"} <= set(png_res.tags)
    monkeypatch.setenv("PUREMAGIC_DEEPSCAN", "0")
    assert "apk" not in core.classify_file(apk_file, classifiers=("puremagic",)).tags
    assert "xlsx" not in core.classify_file(xlsx_no_ext, classifiers=("puremagic",)).tags
    assert {"yaml", "text"} <= set(
        core.classify_file(plain_yaml, classifiers=("puremagic", "identify")).tags,
    )
