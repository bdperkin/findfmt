"""Unit tests for the optional `filetype` magic-number classifier backend (#113)."""

from __future__ import annotations

import os
import stat
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from findfmt import _fallback, core
from findfmt.classifiers import (
    FILETYPE_HEADER_BYTES,
    ClassifierBackend,
    ClassifierContext,
    classify_with_filetype,
)
from findfmt.classifiers._inspection import _read_initial_buffer

if TYPE_CHECKING:
    from pathlib import Path

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"
ZIP_BYTES = b"PK\x03\x04\x14\x00\x00\x00\x08\x00" + b"\x00" * 32
GZIP_BYTES = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03"
MP3_BYTES = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 32
TAR_BYTES = b"\x00" * 257 + b"ustar\x0000" + b"\x00" * 256


@pytest.mark.parametrize(
    "case",
    [
        ("sample.png", PNG_BYTES, "png", "image/png", "image"),
        ("spoofed_png.txt", PNG_BYTES, "png", "image/png", "image"),
        ("report.pdf", PDF_BYTES, "pdf", "application/pdf", "application"),
        ("archive.zip", ZIP_BYTES, "zip", "application/zip", "application"),
        ("shallow_container.docx", ZIP_BYTES, "zip", "application/zip", "application"),
        ("bundle.tar.gz", GZIP_BYTES, "gz", "application/gzip", "application"),
        ("track.mp3", MP3_BYTES, "mp3", "audio/mpeg", "audio"),
        ("deep_offset.tar", TAR_BYTES, "tar", "application/x-tar", "application"),
    ],
)
def test_filetype_magic_signature_detection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, bytes, str, str, str],
) -> None:
    """Verify binary magic-number detection across `core`, `_fallback`, and `FINDFMT_NO_EXTENSIONS=1`."""
    filename, payload, expected_ext, expected_mime, expected_media = case
    assert FILETYPE_HEADER_BYTES == 8192
    target = tmp_path / filename
    target.write_bytes(payload)
    core_info = core.classify_file(
        target,
        root_path=tmp_path,
        classifiers=("filetype",),
    )
    fallback_info = _fallback.classify_file(
        target,
        root_path=tmp_path,
        classifiers="FILETYPE",
    )
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    no_ext_info = core.classify_file(
        target,
        root_path=tmp_path,
        classifiers=[ClassifierBackend.FILETYPE],
    )
    assert core_info == fallback_info == no_ext_info
    assert core_info.mime_type == expected_mime
    assert core_info.shebang is None
    assert {
        "file",
        "binary",
        expected_ext,
        expected_media,
        f"mime:{expected_mime}",
    } <= set(core_info.tags)


def test_filetype_priority_chains_and_single_open_header_reuse(tmp_path: Path) -> None:
    """Verify priority-chain short-circuiting, fallthrough, and single-open header sharing."""
    known_txt = tmp_path / "readme.txt"
    known_txt.write_text("hello world\n", encoding="utf-8")
    noext_png = tmp_path / "mystery_asset"
    noext_png.write_bytes(PNG_BYTES)
    noext_script = tmp_path / "deploy_runner"
    noext_script.write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
    noext_script.chmod(noext_script.stat().st_mode | stat.S_IXUSR)
    empty_file = tmp_path / "empty.bin"
    empty_file.write_bytes(b"")
    # Standalone filetype misses plain text and 0-byte files cleanly
    miss_script = core.classify_file(noext_script, classifiers=("filetype",))
    assert miss_script.mime_type is None
    assert miss_script.shebang is None
    assert "python" not in miss_script.tags
    assert core.classify_file(empty_file, classifiers=("filetype",)).mime_type is None
    assert (
        core.classify_file(
            tmp_path / "missing.png",
            classifiers=("filetype",),
        ).mime_type
        is None
    )
    assert core.classify_file(tmp_path, classifiers=("filetype",)).mime_type is None
    # mimetypes -> filetype -> identify: known extension short-circuits before opening file
    with patch(
        "os.open",
        side_effect=AssertionError("mimetypes stage must short-circuit"),
    ):
        short_txt = core.classify_file(
            known_txt,
            classifiers=("mimetypes", "filetype", "identify"),
        )

    assert short_txt.mime_type == "text/plain"
    # Extensionless PNG misses mimetypes and matches filetype without invoking identify
    chain_png = core.classify_file(
        noext_png,
        classifiers=("mimetypes", "filetype", "identify"),
    )
    assert chain_png.mime_type == "image/png"
    assert {"png", "binary", "image", "mime:image/png"} <= set(chain_png.tags)
    # Extensionless Python script misses mimetypes + filetype and falls through to identify in 1 open()
    open_calls: list[Path] = []
    real_read = _read_initial_buffer

    def _spy_read(
        p: Path,
        max_bytes: int = 2048,
        *,
        follow_symlinks: bool = False,
    ) -> tuple[bytes, os.stat_result | None]:
        open_calls.append(p)
        return real_read(p, max_bytes=max_bytes, follow_symlinks=follow_symlinks)

    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        side_effect=_spy_read,
    ):
        chain_script = core.classify_file(
            noext_script,
            classifiers=("mimetypes", "filetype", "identify"),
        )

    assert open_calls == [noext_script]
    assert chain_script.shebang == "#!/usr/bin/env python3"
    assert "python" in chain_script.tags


def test_filetype_fifo_safety_stat_refresh_and_blank_extension(tmp_path: Path) -> None:
    """Ensure named pipes never block and TOCTOU swaps/replacements refresh structural tags."""
    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "unwritten.pipe"
        os.mkfifo(fifo_path)
        fifo_info = core.classify_file(fifo_path, classifiers=("filetype",))
        assert fifo_info.mime_type is None
        assert "file" not in fifo_info.tags
    # Simulate TOCTOU swap from regular file during initial stat to FIFO on open() across all OSes
    swapped = tmp_path / "swapped_target.bin"
    swapped.write_bytes(PNG_BYTES)
    orig_st = swapped.stat()
    fifo_stat = os.stat_result((stat.S_IFIFO | 0o600, *orig_st[1:]))
    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        return_value=(b"", fifo_stat),
    ):
        swapped_info = core.classify_file(swapped, classifiers=("filetype",))

    assert swapped_info.mime_type is None
    assert "file" not in swapped_info.tags
    # Simulate replacement race: non-executable stat replaced by executable PDF on open()
    replaced_pdf = tmp_path / "replaced_exec.exe"
    replaced_pdf.write_bytes(PDF_BYTES)
    replaced_pdf.chmod(0o644)
    st_init = replaced_pdf.stat()
    exec_stat = os.stat_result(
        (stat.S_IFREG | 0o755, st_init.st_ino + 1, *st_init[2:]),
    )
    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        return_value=(PDF_BYTES, exec_stat),
    ):
        replaced_info = core.classify_file(replaced_pdf, classifiers=("filetype",))

    assert replaced_info.is_executable is True
    assert "executable" in replaced_info.tags
    assert "non-executable" not in replaced_info.tags
    # Cover synthetic filetype match with blank extension string
    ctx = ClassifierContext(
        path=swapped,
        str_path=str(swapped),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=orig_st,
        read_header=lambda _n: b"CUSTOM",
    )
    blank_match = SimpleNamespace(extension="   ", mime="application/x-custom")
    fake_mod = SimpleNamespace(guess=lambda _buf: blank_match)
    with patch(
        "findfmt.classifiers.filetype_backend.ensure_filetype_available",
        return_value=fake_mod,
    ):
        outcome = classify_with_filetype(ctx)

    assert outcome.matched is True
    assert outcome.mime_type == "application/x-custom"
    assert {"file", "binary", "application", "mime:application/x-custom"} <= set(
        outcome.tags,
    )
    assert "" not in outcome.tags
