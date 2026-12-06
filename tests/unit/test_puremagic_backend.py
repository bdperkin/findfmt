"""Unit tests for the optional `puremagic` deep magic-signature classifier backend (#114)."""

from __future__ import annotations

import contextlib
import os
import stat
import sys
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, BinaryIO
from unittest.mock import patch

import pytest

from findfmt import _fallback, core
from findfmt.classifiers import (
    ClassifierBackend,
    ClassifierContext,
    classify_with_puremagic,
    puremagic_backend,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"


class _FakePureMagicModule(ModuleType):
    """Typed synthetic `puremagic` module double exposing `magic_stream`."""

    def __init__(
        self,
        handler: Callable[[bytes, Path | str | None], list[SimpleNamespace]],
    ) -> None:
        super().__init__("puremagic")
        self._handler = handler

    def magic_stream(
        self,
        stream: BinaryIO,
        filename: Path | str | None = None,
    ) -> list[SimpleNamespace]:
        """Delegate `puremagic.magic_stream` reads to the test handler."""
        return self._handler(stream.read(), filename)


def _make_fake_puremagic(
    handler: Callable[[bytes, Path | str | None], list[SimpleNamespace]],
) -> ModuleType:
    """Create a synthetic `puremagic` module dispatching `magic_stream` to `handler`."""
    return _FakePureMagicModule(handler)


def test_puremagic_protocol_matches_text_vs_binary_and_single_open_chain(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise all `puremagic_backend` match, compound-ext, text/binary, and chain branches."""
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))

    bin_doc = tmp_path / "report.bin"
    bin_doc.write_bytes(b"\xd0\xcf\x11\xe0DOCX")
    tar_gz = tmp_path / "archive.tgz"
    tar_gz.write_bytes(b"\x1f\x8b\x08\x00TGZ")
    json_doc = tmp_path / "data.json"
    json_doc.write_text('{"ok": true}\n', encoding="utf-8")
    blank_ext = tmp_path / "custom.dat"
    blank_ext.write_bytes(b"\x00CUSTOM")
    octet_miss = tmp_path / "unknown.bin"
    octet_miss.write_bytes(b"\x00OCTET")
    ext_only_miss = tmp_path / "spoofed.yaml"
    ext_only_miss.write_bytes(b"\x00SPOOF_YAML")
    script_miss = tmp_path / "runner"
    script_miss.write_text("#!/usr/bin/env python3\nprint(1)\n", encoding="utf-8")
    script_miss.chmod(script_miss.stat().st_mode | stat.S_IXUSR)
    empty_file = tmp_path / "empty.dat"
    empty_file.write_bytes(b"")

    seen_scan_paths: list[Path | str | None] = []
    by_payload: dict[bytes, list[SimpleNamespace]] = {
        b"\xd0\xcf\x11\xe0DOCX": [
            SimpleNamespace(extension=".docx", mime_type="application/msword-ooxml"),
        ],
        b"\x1f\x8b\x08\x00TGZ": [
            SimpleNamespace(extension=".tar.gz", mime_type="application/gzip"),
        ],
        b'{"ok": true}\n': [SimpleNamespace(extension=".json", mime_type="application/json")],
        b"\x00CUSTOM": [SimpleNamespace(extension="  ", mime_type="application/x-custom")],
        b"\x00OCTET": [SimpleNamespace(extension="", mime_type="application/octet-stream")],
        b"\x00SPOOF_YAML": [
            SimpleNamespace(byte_match=b"", extension=".yaml", mime_type="application/yaml"),
        ],
        b"\x00SYNTH": [SimpleNamespace(extension=".png", mime_type="")],
    }

    def _dispatch(data: bytes, filename: Path | str | None) -> list[SimpleNamespace]:
        seen_scan_paths.append(filename)
        return by_payload.get(data, [])

    monkeypatch.setitem(sys.modules, "puremagic", _make_fake_puremagic(_dispatch))

    docx_info = core.classify_file(bin_doc, classifiers=("puremagic",))
    assert {"file", "binary", "docx", "application", "mime:application/msword-ooxml"} <= set(docx_info.tags)
    if os.name == "posix" and seen_scan_paths[0] is not None:
        assert str(seen_scan_paths[0]).startswith(("/proc/self/fd/", "/dev/fd/"))

    tgz_info = _fallback.classify_file(tar_gz, classifiers=[ClassifierBackend.PUREMAGIC])
    assert {"file", "binary", "tar.gz", "gz", "application", "mime:application/gzip"} <= set(tgz_info.tags)

    json_info = core.classify_file(json_doc, classifiers="PUREMAGIC")
    assert {"file", "text", "json", "application", "mime:application/json"} <= set(json_info.tags)
    assert "binary" not in json_info.tags

    custom_info = core.classify_file(blank_ext, classifiers=("puremagic",))
    assert custom_info.mime_type == "application/x-custom"
    assert "" not in custom_info.tags

    # Catch-all `application/octet-stream`, `byte_match=b""`, and 0-byte/missing/dir miss cleanly
    assert core.classify_file(octet_miss, classifiers=("puremagic",)).mime_type is None
    assert core.classify_file(ext_only_miss, classifiers=("puremagic",)).mime_type is None
    assert core.classify_file(empty_file, classifiers=("puremagic",)).mime_type is None
    assert core.classify_file(tmp_path / "absent.bin", classifiers=("puremagic",)).mime_type is None
    assert core.classify_file(tmp_path, classifiers=("puremagic",)).mime_type is None

    # Miss on `puremagic` caches the 2048-byte probe on `InspectionState` so `identify` does not reopen
    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        side_effect=AssertionError("identify must reuse puremagic's cached header probe"),
    ):
        chained = core.classify_file(script_miss, classifiers=("puremagic", "identify"))

    assert chained.shebang == "#!/usr/bin/env python3"
    assert "python" in chained.tags


def test_puremagic_fifo_and_toctou_stat_refresh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FIFO non-blocking safety and TOCTOU `fstat` metadata refresh."""
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(
            lambda data, _fn: (
                [SimpleNamespace(extension=".pdf", mime_type="application/pdf")]
                if data.startswith(b"%PDF")
                else [SimpleNamespace(extension=".png", mime_type="")]
            ),
        ),
    )

    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "named.fifo"
        os.mkfifo(fifo_path)
        fifo_res = core.classify_file(fifo_path, classifiers=("puremagic",))
        assert fifo_res.mime_type is None
        assert "file" not in fifo_res.tags

    target = tmp_path / "target.pdf"
    target.write_bytes(PDF_BYTES)
    target.chmod(0o644)
    st_orig = target.stat()
    fifo_stat = os.stat_result((stat.S_IFIFO | 0o600, *st_orig[1:]))
    exec_stat = os.stat_result((stat.S_IFREG | 0o755, st_orig.st_ino + 1, *st_orig[2:]))

    direct_ctx = ClassifierContext(
        path=target,
        str_path=str(target),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=st_orig,
        read_header=lambda _n: PDF_BYTES,
    )

    # TOCTOU swap to FIFO during `os.open` on both `core.classify_file` and `classify_with_puremagic`
    with patch("os.fstat", return_value=fifo_stat):
        swapped = core.classify_file(target, classifiers=("puremagic",))
        assert swapped.mime_type is None
        assert "file" not in swapped.tags

        direct_swapped = classify_with_puremagic(direct_ctx)
        assert direct_swapped.matched is False
        assert "file" not in direct_swapped.tags

    # TOCTOU replacement refreshes `is_executable` (POSIX mode bits vs Windows `PATHEXT`)
    with patch("os.fstat", return_value=exec_stat):
        replaced = core.classify_file(target, classifiers=("puremagic",))
        direct_replaced = classify_with_puremagic(direct_ctx)

    if os.name == "nt":
        assert replaced.is_executable is False
        assert "non-executable" in replaced.tags
        assert "non-executable" in direct_replaced.tags
    else:
        assert replaced.is_executable is True
        assert "executable" in replaced.tags
        assert "non-executable" not in replaced.tags
        assert "executable" in direct_replaced.tags
        assert "non-executable" not in direct_replaced.tags

    with (
        patch("os.fstat", return_value=exec_stat),
        patch("findfmt.classifiers._inspection.os.name", "nt"),
    ):
        assert "non-executable" in classify_with_puremagic(direct_ctx).tags

    # `os.fstat` OSError closes fd and falls back cleanly
    with patch("os.fstat", side_effect=OSError("fstat failed")):
        assert core.classify_file(target, classifiers=("puremagic",)).mime_type is None


def test_puremagic_error_recovery_and_in_memory_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify synthetic in-memory contexts, preserved probes, retryable reads, and procfs fallbacks."""
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(lambda _d, _fn: [SimpleNamespace(extension=".png", mime_type="")]),
    )
    target = tmp_path / "target.pdf"
    target.write_bytes(PDF_BYTES)

    virtual_ctx = ClassifierContext(
        path=tmp_path / "in_memory_only.dat",
        str_path="in_memory_only.dat",
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"\x00SYNTH",
    )
    virt_match = classify_with_puremagic(virtual_ctx)
    assert virt_match.matched is True
    assert virt_match.mime_type is None
    assert {"file", "binary", "png"} <= set(virt_match.tags)

    empty_virt_ctx = ClassifierContext(
        path=tmp_path / "empty_in_memory.dat",
        str_path="empty_in_memory.dat",
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: b"",
    )
    assert classify_with_puremagic(empty_virt_ctx).matched is False

    # `magic_stream` raising LookupError preserves `probe` so downstream `identify` does not see bogus EOF
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(lambda _d, _f: (_ for _ in ()).throw(LookupError("unknown"))),
    )
    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        side_effect=AssertionError("identify must reuse preserved probe after magic_stream error"),
    ):
        preserved = core.classify_file(target, classifiers=("puremagic", "identify"))

    assert "pdf" in preserved.tags
    assert classify_with_puremagic(virtual_ctx).matched is False

    # Failed probe `stream.read` leaves header cache retryable instead of recording EOF
    @contextlib.contextmanager
    def _unreadable_fdopen(raw_fd: int, _mode: str) -> Generator[SimpleNamespace]:
        def _fail_read(_n: int = -1) -> bytes:
            msg = "transient read error"
            raise OSError(msg)

        try:
            yield SimpleNamespace(read=_fail_read)
        finally:
            os.close(raw_fd)

    with patch("os.fdopen", side_effect=_unreadable_fdopen):
        retried = core.classify_file(target, classifiers=("puremagic", "identify"))

    assert "pdf" in retried.tags

    # Missing `/proc/self/fd` & `/dev/fd` passes `None` on POSIX and `target` on Windows
    seen_fallback_paths: list[Path | str | None] = []
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(
            lambda _d, fn: (
                seen_fallback_paths.append(fn)
                or [SimpleNamespace(extension=".pdf", mime_type="application/pdf")]
            ),
        ),
    )

    class _NoProcFdPath:
        def __init__(self, _raw: str) -> None:
            pass

        def stat(self) -> os.stat_result:
            msg = "no procfs"
            raise OSError(msg)

    with patch.object(puremagic_backend, "Path", _NoProcFdPath):
        assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags
        with patch.object(puremagic_backend.os, "name", "nt"):
            assert "pdf" in core.classify_file(target, classifiers=("puremagic",)).tags

    assert seen_fallback_paths == [None if os.name == "posix" else target, target]
