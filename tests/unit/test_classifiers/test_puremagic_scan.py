"""Unit tests for descriptor-bound deep-scan path staging and ZIP decompression bounds (#114)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from findfmt import core
from findfmt.classifiers import _puremagic_scan, puremagic_backend
from tests.unit.test_classifiers.test_puremagic_backend import (
    PDF_BYTES,
    _make_fake_puremagic,
)
from tests.unit.test_classifiers.test_puremagic_deep_container import _write_ooxml


def test_puremagic_scan_suffix_and_descriptor_staging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify symlink procfs binding, non-procfs spool fallback, and compound/unsafe suffixes."""
    monkeypatch.setenv("PUREMAGIC_DEEPSCAN", "1")
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    observed: list[tuple[str | None, tuple[int, int] | None]] = []

    def _inspect_scan_path(
        _data: bytes,
        fn: Path | str | None,
    ) -> list[SimpleNamespace]:
        if fn is None:
            observed.append((None, None))
        else:
            p = Path(fn)
            st = p.stat()
            observed.append((p.name, (st.st_dev, st.st_ino)))

        return [SimpleNamespace(extension=".pdf", mime_type="application/pdf")]

    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(_inspect_scan_path),
    )
    target = tmp_path / "target.pdf"
    target.write_bytes(PDF_BYTES)
    target_id = (target.stat().st_dev, target.stat().st_ino)
    with patch.object(_puremagic_scan, "_proc_fd_candidate", return_value=target):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags

    assert observed[-1] == ("scan.pdf", target_id)
    other = tmp_path / "other.pdf"
    other.write_bytes(PDF_BYTES)
    with patch.object(_puremagic_scan, "_proc_fd_candidate", return_value=other):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags

    assert observed[-1][0] == "scan.pdf"
    assert observed[-1][1] != target_id
    with patch.object(
        _puremagic_scan,
        "_proc_fd_candidate",
        return_value=tmp_path / "absent",
    ):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags
        assert observed[-1][0] == "scan.pdf"
        with monkeypatch.context() as mp:
            mp.setattr(_puremagic_scan, "_MAX_SPOOL_BYTES", 1)
            assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags

        assert observed[-1] == (None, None)

    compound = tmp_path / "book.fb2.zip"
    compound.write_bytes(PDF_BYTES)
    core.classify_file(compound, classifiers=("puremagic",))
    assert observed[-1][0] == "scan.fb2.zip"
    mixed_bad = tmp_path / "doc.bad$ext.cbz"
    mixed_bad.write_bytes(PDF_BYTES)
    core.classify_file(mixed_bad, classifiers=("puremagic",))
    assert observed[-1][0] == "scan.cbz"
    fully_bad = tmp_path / "doc.bad$ext"
    fully_bad.write_bytes(PDF_BYTES)
    core.classify_file(fully_bad, classifiers=("puremagic",))
    assert observed[-1][0] == "scan"


def test_puremagic_scan_staging_errors_and_concurrent_growth(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `mkdtemp`/entry `OSError` and concurrent growth past `_MAX_SPOOL_BYTES` yield `None`."""
    monkeypatch.setenv("PUREMAGIC_DEEPSCAN", "1")
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    seen_paths: list[Path | str | None] = []
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(
            lambda _d, fn: (
                seen_paths.append(fn) or [SimpleNamespace(extension=".pdf", mime_type="application/pdf")]
            ),
        ),
    )
    growing = tmp_path / "growing.pdf"
    growing.write_bytes(PDF_BYTES)

    def _extend_after_fstat(_fd: int) -> Path:
        with growing.open("ab") as fh:
            fh.write(b"CONCURRENT_TAIL")

        return tmp_path / "absent"

    with (
        monkeypatch.context() as mp,
        patch.object(
            _puremagic_scan,
            "_proc_fd_candidate",
            side_effect=_extend_after_fstat,
        ),
    ):
        mp.setattr(_puremagic_scan, "_MAX_SPOOL_BYTES", len(PDF_BYTES))
        assert "pdf" in core.classify_file(growing, classifiers=("puremagic",)).tags
        assert seen_paths[-1] is None

    target = tmp_path / "target.pdf"
    target.write_bytes(PDF_BYTES)
    staging_root = tmp_path / "staging_root"
    staging_root.mkdir()
    with patch.object(
        _puremagic_scan.tempfile,
        "mkdtemp",
        side_effect=OSError("disk full"),
    ):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags
        assert seen_paths[-1] is None

    def _tracked_mkdtemp(*, prefix: str) -> str:
        created = staging_root / f"{prefix}dir"
        created.mkdir()
        return str(created)

    with (
        patch.object(
            _puremagic_scan,
            "_proc_fd_candidate",
            return_value=tmp_path / "absent",
        ),
        patch.object(_puremagic_scan.tempfile, "mkdtemp", side_effect=_tracked_mkdtemp),
        patch.object(
            _puremagic_scan,
            "_spool_bounded",
            side_effect=OSError("spool failed"),
        ),
    ):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags
        assert seen_paths[-1] is None
        assert list(staging_root.iterdir()) == []

    with (
        patch.object(
            _puremagic_scan,
            "_proc_fd_candidate",
            return_value=tmp_path / "absent",
        ),
        patch.object(_puremagic_scan.tempfile, "mkdtemp", side_effect=_tracked_mkdtemp),
        patch.object(_puremagic_scan, "_spool_bounded", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        core.classify_file(target, classifiers=("puremagic",))

    assert list(staging_root.iterdir()) == []


def test_puremagic_zip_decompression_and_version_safety_bounds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify corrupted, unsupported-version, or oversized ZIP members fall back to stream-only."""
    monkeypatch.setenv("PUREMAGIC_DEEPSCAN", "1")
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    seen_names: list[str | None] = []
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(
            lambda _d, fn: (
                seen_names.append(Path(fn).name if fn is not None else None)
                or [SimpleNamespace(extension=".zip", mime_type="application/zip")]
            ),
        ),
    )
    good_zip = tmp_path / "good.docx"
    _write_ooxml(
        good_zip,
        "/word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    )
    corrupt_zip = tmp_path / "corrupt.zip"
    corrupt_zip.write_bytes(b"PK\x03\x04\x00not_a_real_central_directory")
    # Central-directory extract_version > 63 causes `zipfile.ZipFile` to raise NotImplementedError
    raw_zip = bytearray(good_zip.read_bytes())
    cd_pos = raw_zip.rfind(b"PK\x01\x02")
    assert cd_pos != -1
    raw_zip[cd_pos + 6] = 99
    unsupported_ver_zip = tmp_path / "v99.zip"
    unsupported_ver_zip.write_bytes(bytes(raw_zip))
    assert "zip" in core.classify_file(good_zip, classifiers=("puremagic",)).tags
    assert seen_names[-1] == "scan.docx"
    assert "zip" in core.classify_file(corrupt_zip, classifiers=("puremagic",)).tags
    assert seen_names[-1] is None
    assert "zip" in core.classify_file(unsupported_ver_zip, classifiers=("puremagic",)).tags
    assert seen_names[-1] is None
    with monkeypatch.context() as mp:
        mp.setattr(_puremagic_scan, "_MAX_ZIP_ENTRIES", 1)
        assert "zip" in core.classify_file(good_zip, classifiers=("puremagic",)).tags
        assert seen_names[-1] is None

    with monkeypatch.context() as mp:
        mp.setattr(_puremagic_scan, "_MAX_ZIP_SCAN_MEMBER_BYTES", 16)
        assert "zip" in core.classify_file(good_zip, classifiers=("puremagic",)).tags
        assert seen_names[-1] is None

    with monkeypatch.context() as mp:
        mp.setenv("PUREMAGIC_DEEPSCAN", "0")
        assert "zip" in core.classify_file(good_zip, classifiers=("puremagic",)).tags
        assert seen_names[-1] is None
