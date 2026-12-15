"""Unit, MIME-subclass hierarchy, gateway hook, FIFO, and parity tests for `tree_magic` (#813)."""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from findfmt import (
    ClassifierBackend,
    ClassifierContext,
    clear_classifiers,
    core,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt.classifiers import (
    BUILTIN_CLASSIFIERS,
    NATIVE_CLASSIFIERS,
    TREE_MAGIC_HEADER_BYTES,
    classify_with_tree_magic,
    ensure_classifier_chain_available,
    has_python_only_classifiers,
)
from findfmt.classifiers.infer_backend import resolve_effective_chain
from findfmt.classifiers.tree_magic_backend import ACTIVE_RUST_TREE_MAGIC
from tests.unit.test_classifiers.test_filetype_backend import PNG_BYTES

if TYPE_CHECKING:
    from pathlib import Path

SVG_BYTES = (
    b'<?xml version="1.0"?>\n'
    b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
    b'"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
    b'<svg xmlns="http://www.w3.org/2000/svg"></svg>\n'
)
XHTML_BYTES = (
    b'<?xml version="1.0"?>\n'
    b'<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
    b'"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">\n'
    b'<html xmlns="http://www.w3.org/1999/xhtml"></html>\n'
)


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def _write_synthetic_mime_db(mime_dir: Path) -> None:
    """Create a hermetic FreeDesktop `magic` / `aliases` / `subclasses` directory for SVG/XML."""
    mime_dir.mkdir(parents=True, exist_ok=True)
    magic = bytearray(b"MIME-Magic\x00\n")
    magic.extend(b"[80:image/svg+xml]\n>0=\x00\x0d<!DOCTYPE svg+256\n")
    magic.extend(b"[40:application/xml]\n>0=\x00\x05<?xml\n")
    (mime_dir / "magic").write_bytes(bytes(magic))
    (mime_dir / "aliases").write_text("text/xml application/xml\n", encoding="utf-8")
    (mime_dir / "subclasses").write_text(
        "image/svg+xml application/xml\napplication/xml text/plain\n",
        encoding="utf-8",
    )


def test_tree_magic_normalization_aliases_and_rust_ext_symbols(tmp_path: Path) -> None:
    """Verify `tree_magic` aliases, registry flags, and hermetic `_rust_ext` status/buffer exports."""
    assert ClassifierBackend.TREE_MAGIC.value == "tree_magic"
    assert TREE_MAGIC_HEADER_BYTES == 8192
    assert "tree_magic" in BUILTIN_CLASSIFIERS
    assert "tree_magic" in NATIVE_CLASSIFIERS
    assert normalize_classifier_chain(
        "tree-magic, TREE_MAGIC_MINI, tree-magic-mini, tree_magic, identify",
    ) == ("tree_magic", "identify")
    assert has_python_only_classifiers(("tree_magic",)) is False
    assert has_python_only_classifiers(("mime_guess", "tree_magic", "infer", "identify")) is False
    ensure_classifier_chain_available(("tree_magic",))
    with pytest.raises(ValueError, match="built-in"):
        register_classifier("tree_magic", lambda _ctx: None)

    with pytest.raises(ValueError, match="built-in"):
        register_classifier("tree_magic_mini", lambda _ctx: None)

    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        code, db_path = rust_ext.tree_magic_status_rs()
        assert code in {"active", "missing_db", "not_compiled"}
        probe = rust_ext.tree_magic_buffer_rs(SVG_BYTES)
        if code == "active":
            assert isinstance(db_path, str)
            assert probe is None or (isinstance(probe[0], str) and isinstance(probe[1], list))
        else:
            assert db_path is None
            assert probe is None

        if code != "not_compiled":
            synth_dir = tmp_path / "synth_mime"
            _write_synthetic_mime_db(synth_dir)
            svg_sample = tmp_path / "hermetic.unknown"
            svg_sample.write_bytes(SVG_BYTES)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys, findfmt\n"
                        "info = findfmt.classify_file(sys.argv[1], classifiers='tree_magic')\n"
                        "assert info.mime_type == 'image/svg+xml', info\n"
                        "req = {'mime:image/svg+xml', 'mime:application/xml', 'mime:text/plain'}\n"
                        "assert req <= info.tags\n"
                    ),
                    str(svg_sample),
                ],
                env={**os.environ, "TREE_MAGIC_DIR": str(synth_dir)},
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, proc.stderr


def test_tree_magic_context_subclass_tags_and_effective_chain(tmp_path: Path) -> None:
    """Verify direct `classify_with_tree_magic` ancestor tags, text/binary flags, and chain resolution."""
    svg_path = tmp_path / "chart.unknown"
    svg_path.write_bytes(SVG_BYTES)
    missing_ctx = ClassifierContext(
        path=tmp_path / "gone.svg",
        str_path=str(tmp_path / "gone.svg"),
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
        path=svg_path,
        str_path=str(svg_path),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=None,
        read_header=lambda _n: SVG_BYTES,
    )
    # Inactive hook -> `matched=False` and standalone `('tree_magic',)` resolves to `('identify',)`
    assert classify_with_tree_magic(file_ctx).matched is False
    assert resolve_effective_chain(("tree_magic",)) == ("identify",)
    assert resolve_effective_chain(("tree_magic", "mime_guess")) == (
        "tree_magic",
        "mime_guess",
    )

    def _fake_tm_hook(buf: bytes) -> tuple[str, list[str]] | None:
        if b"<!DOCTYPE svg" in buf:
            return ("image/svg+xml", ["application/xml", "text/plain"])

        if b"W3C//DTD XHTML" in buf:
            return ("application/xhtml+xml", ["application/xml", "text/plain"])

        if buf.startswith(b"\x89PNG"):
            return ("image/png", [])

        if buf.startswith(b"TEXT_DIRECT"):
            return ("text/x-python", [])

        return None

    tok = ACTIVE_RUST_TREE_MAGIC.set(_fake_tm_hook)
    try:
        assert resolve_effective_chain(("tree_magic",)) == ("tree_magic",)
        assert classify_with_tree_magic(missing_ctx).matched is False
        svg_out = classify_with_tree_magic(file_ctx)
        assert svg_out.matched is True
        assert svg_out.mime_type == "image/svg+xml"
        assert svg_out.shebang is None
        assert svg_out.tags == frozenset(
            {
                "file",
                "non-executable",
                "text",
                "image",
                "application",
                "mime:image/svg+xml",
                "mime:application/xml",
                "mime:text/plain",
            },
        )
        png_ctx = ClassifierContext(
            path=svg_path,
            str_path=str(svg_path),
            exists=True,
            is_file=True,
            is_dir=False,
            is_symlink=False,
            is_executable=False,
            follow_symlinks=False,
            symlink_target=None,
            stat_result=None,
            read_header=lambda _n: PNG_BYTES,
        )
        png_out = classify_with_tree_magic(png_ctx)
        assert png_out.matched is True
        assert png_out.mime_type == "image/png"
        assert png_out.tags == frozenset(
            {"file", "non-executable", "binary", "image", "mime:image/png"},
        )
        direct_txt_ctx = ClassifierContext(
            path=svg_path,
            str_path=str(svg_path),
            exists=True,
            is_file=True,
            is_dir=False,
            is_symlink=False,
            is_executable=False,
            follow_symlinks=False,
            symlink_target=None,
            stat_result=None,
            read_header=lambda _n: b"TEXT_DIRECT",
        )
        txt_out = classify_with_tree_magic(direct_txt_ctx)
        assert txt_out.matched is True
        assert "text" in txt_out.tags
        assert "binary" not in txt_out.tags
        miss_ctx = ClassifierContext(
            path=svg_path,
            str_path=str(svg_path),
            exists=True,
            is_file=True,
            is_dir=False,
            is_symlink=False,
            is_executable=False,
            follow_symlinks=False,
            symlink_target=None,
            stat_result=None,
            read_header=lambda _n: b"plain notes\n",
        )
        assert classify_with_tree_magic(miss_ctx).matched is False
    finally:
        ACTIVE_RUST_TREE_MAGIC.reset(tok)
