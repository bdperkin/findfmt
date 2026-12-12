"""Cross-backend parity regression tests for classifier, unreadable/TOCTOU, and --from-file (#904)."""

from __future__ import annotations

import gzip
import importlib
import io
import os
import stat
import tarfile
import threading
import types
from pathlib import Path
from typing import Any

import pytest

from findfmt import _fallback, core
from findfmt._native_hooks import resolve_native_hooks, scoped_rust_hooks
from findfmt.classifiers.identify_backend import InspectionState
from findfmt.classifiers.magika_backend import _get_python_magika_client, reset_python_magika_cache
from findfmt.classifiers.registry import register_classifier, unregister_classifier
from findfmt.exceptions import UnsupportedClassifierError
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers import ingest_from_file
from tests.test_parity_assertions import assert_file_info_parity, assert_traversal_parity_with_ext

_PNG_HEADER = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
)
_PDF_HEADER = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def _maybe_rust_ext(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType | None:
    """Return compiled ``findfmt._rust_ext`` (activated on ``core``) or ``None``."""
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ModuleNotFoundError:
        return None

    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    monkeypatch.setattr(core, "_RUST_EXT", rust_ext)
    return rust_ext


def _run_parity(
    config: TraversalConfig,
    monkeypatch: pytest.MonkeyPatch,
    *,
    with_native_hooks: bool = False,
) -> list[FileInfo]:
    """Run ``_fallback.find_files`` always, plus full Rust parity whenever ``_rust_ext`` is built."""
    rust_ext = _maybe_rust_ext(monkeypatch)
    if rust_ext is not None:
        if with_native_hooks:
            with scoped_rust_hooks(resolve_native_hooks(rust_ext)):
                return assert_traversal_parity_with_ext(config, rust_ext, monkeypatch)

        return assert_traversal_parity_with_ext(config, rust_ext, monkeypatch)

    return list(_fallback.find_files(config))


def _make_tar_gz_bytes() -> bytes:
    """Build a minimal valid ``.tar.gz`` archive payload in memory."""
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        payload = b"hello\n"
        info = tarfile.TarInfo(name="a.txt")
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))

    return gzip.compress(tar_buf.getvalue())


def _is_posix_non_root() -> bool:
    """Return True on POSIX systems when running as a non-root user (chmod 000 enforced)."""
    return os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0


@pytest.mark.skipif(not _is_posix_non_root(), reason="POSIX non-root chmod 000 enforcement required")
def test_k5_unreadable_chmod_000_and_fifo_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K5] Unreadable chmod 000/0111 files and FIFO entries match between Rust and Python."""
    rust_ext = _maybe_rust_ext(monkeypatch)
    cases = (
        ("locked.py", 0o000, b"x = 1\n"),
        ("mystery", 0o000, b"plain text\n"),
        ("info.plist", 0o000, b"<plist/>"),
        ("run_me", 0o111, b"#!/usr/bin/env python3\n"),
        ("run_script.py", 0o111, b"print(1)\n"),
    )
    created: list[Path] = []
    try:
        for name, mode, body in cases:
            f = tmp_path / name
            f.write_bytes(body)
            f.chmod(mode)
            created.append(f)

        link_locked = tmp_path / "link_locked.py"
        link_locked.symlink_to(tmp_path / "locked.py")

        for target in (*created, link_locked):
            for follow in (False, True):
                py_info = _fallback.classify_file(target, root_path=tmp_path, follow_symlinks=follow)
                if rust_ext is not None:
                    rs_info = core.classify_file(target, root_path=tmp_path, follow_symlinks=follow)
                    assert_file_info_parity(rs_info, py_info)

        cfg = TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False, follow_symlinks=False)
        items = _run_parity(cfg, monkeypatch)
        by_name = {fi.path.name: fi for fi in items}
        assert "file" in by_name["locked.py"].tags
        assert "python" in by_name["locked.py"].tags
        assert by_name["mystery"].tags == frozenset()
        assert by_name["info.plist"].tags == frozenset({"plist"})
        assert by_name["run_me"].tags == frozenset()
        assert "executable" in by_name["run_script.py"].tags
    finally:
        for f in created:
            f.chmod(0o644)


def test_k5_python_record_opened_header_fifo_clears_buffer(tmp_path: Path) -> None:
    """[K5] InspectionState.record_opened_header leaves buffer=None when opened_stat is non-regular."""
    sample = tmp_path / "target.py"
    sample.write_text("x = 1\n", encoding="utf-8")
    st = sample.stat()
    fifo_stat = os.stat_result((stat.S_IFIFO | 0o600, *st[1:]))
    state = InspectionState(
        path=sample,
        str_path=str(sample),
        exists=True,
        is_file=True,
        is_symlink=False,
        follow_symlinks=True,
        follow_target=True,
        symlink_target=None,
        size_bytes=st.st_size,
        stat_result=st,
        is_executable=False,
    )
    state.record_opened_header(b"", fifo_stat, 2048)
    assert state.buffer is None
    assert state.is_file is False
    assert state.header_complete is True


def test_k6b_non_default_classifier_chains_and_compound_extensions_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K6b] Non-default classifier chains and file_format compound extensions match across backends."""
    (tmp_path / "script.py").write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(_PNG_HEADER)
    (tmp_path / "doc.pdf").write_bytes(_PDF_HEADER)
    (tmp_path / "archive.tar.gz").write_bytes(_make_tar_gz_bytes())
    (tmp_path / "README").write_text("hello world\n", encoding="utf-8")

    chains: tuple[tuple[tuple[str, ...], bool], ...] = (
        (("mimetypes",), False),
        (("mime_guess",), True),
        (("infer",), True),
        (("infer", "mime_guess", "identify"), True),
        (("file_format", "identify"), True),
        (("mimetype_detector", "identify"), True),
        (("file_format", "mimetype_detector", "identify"), True),
    )
    for chain, need_hooks in chains:
        cfg = TraversalConfig(root_paths=(tmp_path,), respect_gitignore=False, classifiers=chain)
        items = _run_parity(cfg, monkeypatch, with_native_hooks=need_hooks)
        assert len(items) == 5

    # Verify compound extension tag splitting when file_format is compiled in native extension
    rust_ext = _maybe_rust_ext(monkeypatch)
    if rust_ext is not None and core.get_file_format_status() == "active":
        ff_cfg = TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            classifiers=("file_format",),
        )
        ff_items = _run_parity(ff_cfg, monkeypatch, with_native_hooks=True)
        by_name = {fi.path.name: fi for fi in ff_items}
        assert "gz" in by_name["archive.tar.gz"].tags


def test_k6a_rust_unsupported_classifier_error_lists_all_eight_native_backends(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[K6a] Native UnsupportedClassifierError lists all 8 built-in Rust classifier backends."""
    sample = tmp_path / "hello.py"
    sample.write_text("x = 1\n", encoding="utf-8")
    rust_ext = _maybe_rust_ext(monkeypatch)
    if rust_ext is None:
        pytest.skip("findfmt._rust_ext is not compiled in this environment")

    custom_name = "parity_904_custom_only"
    register_classifier(custom_name, lambda _ctx: None)
    try:
        with pytest.raises(UnsupportedClassifierError) as exc_info:
            rust_ext.classify_file_rs(sample, classifiers=(custom_name,))
    finally:
        unregister_classifier(custom_name)

    msg = str(exc_info.value)
    for expected in (
        "file_format",
        "identify",
        "infer",
        "magika",
        "mime_guess",
        "mimetype_detector",
        "mimetypes",
        "tree_magic",
    ):
        assert expected in msg


def test_k6d_magika_python_cache_thread_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    """[K6d] _CACHED_PY_MAGIKA lock prevents duplicate client creation under concurrent threads."""
    init_calls = 0
    init_lock = threading.Lock()

    class _FakeMagika:
        def __init__(self) -> None:
            nonlocal init_calls
            with init_lock:
                init_calls += 1

    fake_mod = types.ModuleType("magika")
    fake_mod.__dict__["Magika"] = _FakeMagika
    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name: fake_mod if name == "magika" else importlib.import_module(name),
    )
    reset_python_magika_cache()
    barrier = threading.Barrier(8)
    clients: list[object | None] = []
    clients_lock = threading.Lock()

    def _worker() -> None:
        barrier.wait()
        client = _get_python_magika_client()
        with clients_lock:
            clients.append(client)

    threads = [threading.Thread(target=_worker) for _ in range(8)]
    for t in threads:
        t.start()

    for t in threads:
        t.join()

    try:
        assert init_calls == 1
        assert len(clients) == 8
        assert all(c is clients[0] for c in clients)
    finally:
        reset_python_magika_cache()


def test_n11_online_and_offline_from_file_dispatch_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """[N11] Online --from-file dispatches through core.classify_file and matches _fallback."""
    (tmp_path / "a.py").write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "pic.png").write_bytes(_PNG_HEADER)
    listing = tmp_path / "paths.txt"
    listing.write_text("a.py\npic.png\n", encoding="utf-8")

    for chain, need_hooks in (
        (("identify",), False),
        (("mimetypes",), False),
        (("mime_guess",), True),
        (("infer", "identify"), True),
    ):
        online_cfg = TraversalConfig(
            root_paths=(tmp_path,),
            from_file=str(listing),
            offline=False,
            classifiers=chain,
        )
        online_items = _run_parity(online_cfg, monkeypatch, with_native_hooks=need_hooks)
        assert [fi.relative_path.as_posix() for fi in online_items] == ["a.py", "pic.png"]

        offline_cfg = TraversalConfig(
            root_paths=(tmp_path,),
            from_file=str(listing),
            offline=True,
            classifiers=chain,
        )
        offline_items = _run_parity(offline_cfg, monkeypatch, with_native_hooks=need_hooks)
        assert [fi.relative_path.as_posix() for fi in offline_items] == ["a.py", "pic.png"]

    # Confirm direct ingest_from_file invokes core.classify_file (not bypassing gateway)
    calls: list[Path] = []
    real_core_classify = core.classify_file

    def _spy_classify(path: Path, **kwargs: Any) -> FileInfo:
        calls.append(path)
        return real_core_classify(path, **kwargs)

    monkeypatch.setattr(core, "classify_file", _spy_classify)
    direct_cfg = TraversalConfig(root_paths=(tmp_path,), from_file=str(listing), offline=False)
    direct_items = list(ingest_from_file(direct_cfg))
    assert len(direct_items) == 2
    assert len(calls) == 2

    # Interleaving two fallback listing iterators must not leak _ONLINE_CLASSIFY_OVERRIDE
    calls.clear()
    iter_a = _fallback.find_files(direct_cfg)
    iter_b = _fallback.find_files(direct_cfg)
    first_a = next(iter_a)
    first_b = next(iter_b)
    assert first_a.relative_path.as_posix() == "a.py"
    assert first_b.relative_path.as_posix() == "a.py"
    # Direct ingest_from_file while iter_a and iter_b are suspended still uses core.classify_file
    assert len(list(ingest_from_file(direct_cfg))) == 2
    assert len(calls) == 2
    assert [fi.relative_path.as_posix() for fi in iter_a] == ["pic.png"]
    assert [fi.relative_path.as_posix() for fi in iter_b] == ["pic.png"]
    calls.clear()
    assert len(list(ingest_from_file(direct_cfg))) == 2
    assert len(calls) == 2
