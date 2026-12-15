"""Cross-backend parity regression tests for Magika thread safety and --from-file dispatch (#904)."""

from __future__ import annotations

import importlib
import threading
import types
from pathlib import Path
from typing import Any

import pytest

from findfmt import _fallback, core
from findfmt.classifiers.magika_backend import (
    _get_python_magika_client,
    reset_python_magika_cache,
)
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers import ingest_from_file
from tests.test_parity_904 import _PNG_HEADER, _run_parity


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
        online_items = _run_parity(
            online_cfg,
            monkeypatch,
            with_native_hooks=need_hooks,
        )
        assert [fi.relative_path.as_posix() for fi in online_items] == [
            "a.py",
            "pic.png",
        ]
        offline_cfg = TraversalConfig(
            root_paths=(tmp_path,),
            from_file=str(listing),
            offline=True,
            classifiers=chain,
        )
        offline_items = _run_parity(
            offline_cfg,
            monkeypatch,
            with_native_hooks=need_hooks,
        )
        assert [fi.relative_path.as_posix() for fi in offline_items] == [
            "a.py",
            "pic.png",
        ]

    calls: list[Path] = []
    real_core_classify = core.classify_file

    def _spy_classify(path: Path, **kwargs: Any) -> FileInfo:
        calls.append(path)
        return real_core_classify(path, **kwargs)

    monkeypatch.setattr(core, "classify_file", _spy_classify)
    direct_cfg = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(listing),
        offline=False,
    )
    direct_items = list(ingest_from_file(direct_cfg))
    assert len(direct_items) == 2
    assert len(calls) == 2
    calls.clear()
    iter_a = _fallback.find_files(direct_cfg)
    iter_b = _fallback.find_files(direct_cfg)
    first_a = next(iter_a)
    first_b = next(iter_b)
    assert first_a.relative_path.as_posix() == "a.py"
    assert first_b.relative_path.as_posix() == "a.py"
    assert len(list(ingest_from_file(direct_cfg))) == 2
    assert len(calls) == 2
    assert [fi.relative_path.as_posix() for fi in iter_a] == ["pic.png"]
    assert [fi.relative_path.as_posix() for fi in iter_b] == ["pic.png"]
    calls.clear()
    assert len(list(ingest_from_file(direct_cfg))) == 2
    assert len(calls) == 2
