"""Gateway hook, mixed-chain, FIFO safety, and status edge-case tests for `tree_magic` (#813)."""

from __future__ import annotations

import importlib
import os
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

import findfmt
from findfmt import TraversalConfig, _fallback, clear_classifiers, core
from tests.unit.test_classifiers.test_tree_magic_backend import SVG_BYTES, XHTML_BYTES

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_core_tree_magic_status_hooks_mixed_chains_and_fifo_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `core.get_tree_magic_status`, `_get_rust_tree_magic`, mixed chains, parity, and FIFOs."""
    svg_file = tmp_path / "vector.unknownext"
    svg_file.write_bytes(SVG_BYTES)
    xhtml_file = tmp_path / "page.unknownext"
    xhtml_file.write_bytes(XHTML_BYTES)
    py_file = tmp_path / "script.py"
    py_file.write_bytes(b"x = 1\n")
    # Parity between `_rust_ext`, `core`, and `_fallback` across standalone and chained `tree_magic`
    if core.is_rust_extension_loaded() and core.get_tree_magic_status()[0] != "active":
        rust_ext = importlib.import_module("findfmt._rust_ext")
        for chain in (("tree_magic",), ("tree_magic", "mimetypes")):
            for target in (svg_file, py_file):
                rs_info = rust_ext.classify_file(
                    target,
                    root_path=tmp_path,
                    classifiers=chain,
                )
                py_info = _fallback.classify_file(
                    target,
                    root_path=tmp_path,
                    classifiers=chain,
                )
                assert rs_info == py_info

        for chain in (
            ("tree_magic",),
            ("tree_magic", "mime_guess"),
            ("tree_magic", "infer", "identify"),
        ):
            for target in (svg_file, py_file):
                rs_chained = rust_ext.classify_file(
                    target,
                    root_path=tmp_path,
                    classifiers=chain,
                )
                py_chained = core.classify_file(
                    target,
                    root_path=tmp_path,
                    classifiers=chain,
                    custom_classifier=lambda _ctx: None,
                )
                assert rs_chained == py_chained

        batch_res = rust_ext.classify_batch_rs(
            [(py_file, None, None)],
            include_tags=["python"],
            classifiers=("tree_magic",),
        )
        assert [item.path.name for item in batch_res] == ["script.py"]
        walk_res = list(
            rust_ext.find_files_rs(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"python"}),
                    classifiers=("tree_magic",),
                ),
            ),
        )
        assert [item.relative_path.name for item in walk_res] == ["script.py"]
    # Simulate active `_rust_ext` with `tree_magic_status_rs` and `tree_magic_buffer_rs`

    def _mock_buffer_rs(buf: bytes) -> tuple[str, list[str]] | None:
        if b"<!DOCTYPE svg" in buf:
            return ("image/svg+xml", ["application/xml", "text/plain"])

        if b"W3C//DTD XHTML" in buf:
            return ("application/xhtml+xml", ["application/xml", "text/plain"])

        return None

    fake_ext_active = SimpleNamespace(
        tree_magic_status_rs=lambda: ("active", "/usr/share/mime/magic"),
        tree_magic_buffer_rs=_mock_buffer_rs,
    )
    with monkeypatch.context() as mp:
        mp.setattr(core, "_get_rust_ext", lambda: fake_ext_active)
        assert core.get_tree_magic_status() == ("active", "/usr/share/mime/magic")
        svg_hit = core.classify_file(
            svg_file,
            classifiers="tree_magic",
            custom_classifier=lambda _ctx: None,
        )
        assert svg_hit.mime_type == "image/svg+xml"
        assert {
            "mime:image/svg+xml",
            "mime:application/xml",
            "mime:text/plain",
            "text",
        } <= svg_hit.tags
        xhtml_hit = core.classify_file(
            xhtml_file,
            classifiers=("tree_magic", "identify"),
            custom_classifier=lambda _ctx: None,
        )
        assert xhtml_hit.mime_type == "application/xhtml+xml"
        assert "mime:application/xml" in xhtml_hit.tags
        found_xml = list(
            core.find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    include_tags=frozenset({"mime:application/xml"}),
                    classifiers=("tree_magic", "identify"),
                    custom_classifier=lambda _ctx: None,
                ),
            ),
        )
        assert sorted(f.relative_path.name for f in found_xml) == [
            "page.unknownext",
            "vector.unknownext",
        ]

    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "tm.pipe"
        os.mkfifo(fifo_path)
        fifo_info = findfmt.classify_file(
            fifo_path,
            classifiers=("tree_magic", "infer"),
        )
        assert fifo_info.mime_type is None
        assert "file" not in fifo_info.tags


def test_core_tree_magic_status_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing-hook, `PanicException`, and non-panic error branches in `core`."""
    py_file = tmp_path / "script.py"
    py_file.write_bytes(b"x = 1\n")
    fake_panic_cls = type(
        "PanicException",
        (BaseException,),
        {"__module__": "pyo3_runtime"},
    )

    def _panic_status() -> tuple[str, str | None]:
        msg = "status panic"
        raise fake_panic_cls(msg)

    def _boom_status() -> tuple[str, str | None]:
        msg = "bad status"
        raise RuntimeError(msg)

    with monkeypatch.context() as mp:
        mp.setattr(core, "_get_rust_ext", SimpleNamespace)
        assert core.get_tree_magic_status() == ("disabled", None)

    with monkeypatch.context() as mp:
        mp.setattr(
            core,
            "_get_rust_ext",
            lambda: SimpleNamespace(tree_magic_status_rs=lambda: ("active", "/db")),
        )
        fb = core.classify_file(
            py_file,
            classifiers="tree_magic",
            custom_classifier=lambda _ctx: None,
        )
        assert "python" in fb.tags

    with monkeypatch.context() as mp:
        mp.setattr(
            core,
            "_get_rust_ext",
            lambda: SimpleNamespace(tree_magic_status_rs=_panic_status),
        )
        assert core.get_tree_magic_status() == ("disabled", None)

    with monkeypatch.context() as mp:
        mp.setattr(
            core,
            "_get_rust_ext",
            lambda: SimpleNamespace(tree_magic_status_rs=_boom_status),
        )
        with pytest.raises(RuntimeError, match="bad status"):
            core.get_tree_magic_status()
