"""Unit tests for Tier 4 custom classifier hooks, header probes, and prune routing (#112)."""

from __future__ import annotations

import importlib
import mimetypes
import stat
import types
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest

import findfmt
from findfmt import (
    ClassificationOutcome,
    ClassifierContext,
    FileInfo,
    TraversalConfig,
    UnsupportedClassifierError,
    _fallback,
    classifier,
    clear_classifiers,
    core,
    register_classifier,
)

if TYPE_CHECKING:
    from collections.abc import Callable


class _BareBatchExt(types.ModuleType):
    """Synthetic `_rust_ext` module exposing only `classify_batch_rs`."""

    classify_batch_rs: Callable[..., list[FileInfo]]


@pytest.fixture(autouse=True)
def _clean_custom_registry(monkeypatch: pytest.MonkeyPatch) -> object:
    """Ensure Tier 4 custom registry and `.py` MIME mapping are deterministic per test."""
    clear_classifiers()
    mimetypes.guess_type("warmup.txt")
    db = getattr(mimetypes, "_db", None)
    strict_map = db.types_map[1] if db is not None else None
    if isinstance(strict_map, dict):
        monkeypatch.setitem(strict_map, ".py", "text/x-python")

    yield
    clear_classifiers()


def test_tier4_custom_hooks_fifo_header_and_gateway_routing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Tier 4 `register_classifier` and `custom_classifier` hooks across `core` and `_fallback`."""
    magic_file = tmp_path / "record. magic"
    magic_file.write_bytes(b"MAGIC112\nbody")
    plain_py = tmp_path / "plain.py"
    plain_py.write_text("x = 1\n", encoding="utf-8")

    def _magic_hook(ctx: ClassifierContext) -> ClassificationOutcome | None:
        hdr = ctx.read_header(16)
        assert ctx.read_header(16) == hdr
        if hdr.startswith(b"MAGIC112"):
            return ClassificationOutcome(
                matched=True,
                tags=frozenset({"magic-112"}),
                mime_type="application/x-magic112",
                shebang=None,
            )

        return ClassificationOutcome(matched=False, tags=frozenset({"inspected-miss"}))

    register_classifier("magic112", _magic_hook)
    res_magic = core.classify_file(magic_file, classifiers=("magic112", "mimetypes"))
    assert {
        "file",
        "non-executable",
        "magic-112",
        "mime:application/x-magic112",
        "application",
    } <= set(res_magic.tags)
    res_miss = core.classify_file(plain_py, classifiers=("magic112", "mimetypes"))
    assert "text" in res_miss.tags
    assert "magic-112" not in res_miss.tags
    res_unmatched_tags = core.classify_file(
        magic_file,
        classifiers=("mimetypes",),
        custom_classifier=lambda _c: ClassificationOutcome(
            matched=False,
            tags=frozenset({"fallback-hint"}),
        ),
    )
    assert "fallback-hint" in res_unmatched_tags.tags
    assert "python" in core.classify_file(plain_py, custom_classifier=lambda _c: None).tags
    register_classifier("none_hook", lambda _ctx: None)
    res_none = core.classify_file(tmp_path / "noext", classifiers=("none_hook",))
    assert res_none.mime_type is None
    cfg_cb = TraversalConfig(
        root_paths=(tmp_path,),
        include_tags=frozenset({"magic-112"}),
        custom_classifier=_magic_hook,
    )
    matched_paths = [f.path.name for f in core.find_files(cfg_cb)]
    assert matched_paths == ["record. magic"]
    bare_batch_ext = _BareBatchExt("findfmt._rust_ext")
    bare_batch_ext.classify_batch_rs = lambda *_a, **_kw: (_ for _ in ()).throw(
        AssertionError("Rust batch must not run for Python-only custom classifier"),
    )
    monkeypatch.setattr(core, "_RUST_EXT", bare_batch_ext)
    assert [f.path.name for f in core.find_files(cfg_cb)] == ["record. magic"]
    monkeypatch.undo()
    bad_cb = cast("Any", "bad")
    with pytest.raises(TypeError, match="callable"):
        classifier.classify_file(plain_py, custom_classifier=bad_cb)

    with pytest.raises(TypeError, match="callable"):
        core.classify_file(plain_py, custom_classifier=bad_cb)

    with pytest.raises(TypeError, match="callable"):
        TraversalConfig(custom_classifier=bad_cb)

    if findfmt.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        with pytest.raises(UnsupportedClassifierError):
            rust_ext.classify_file(plain_py, classifiers=("magic112",))


def test_tier4_short_header_probe_and_prune_traversal(tmp_path: Path) -> None:
    """Verify short `read_header` probes extend cleanly and `--prune` honors `custom_classifier`."""
    shebang_script = tmp_path / "tiny_probe_runner"
    shebang_script.write_text(
        "#!/usr/bin/env python3\nprint('full header')\n",
        encoding="utf-8",
    )
    shebang_script.chmod(shebang_script.stat().st_mode | stat.S_IXUSR)

    def _one_byte_probe(ctx: ClassifierContext) -> ClassificationOutcome | None:
        assert ctx.read_header(1) == b"#"
        assert ctx.read_header(1) == b"#"
        return None

    probed_info = _fallback.classify_file(
        shebang_script,
        classifiers=("identify",),
        custom_classifier=_one_byte_probe,
    )
    assert probed_info.shebang == "#!/usr/bin/env python3"
    assert "python" in probed_info.tags
    nested_dir = tmp_path / "nested_custom"
    nested_dir.mkdir()
    (nested_dir / "payload.unknown").write_text("review\n", encoding="utf-8")
    cfg_prune_custom = TraversalConfig(
        root_paths=(nested_dir,),
        include_tags=frozenset({"review-target"}),
        prune_empty=True,
        custom_classifier=lambda ctx: (
            ClassificationOutcome(matched=True, tags=frozenset({"review-target"}))
            if ctx.path.name == "payload.unknown"
            else None
        ),
    )
    assert [f.path.name for f in core.find_files(cfg_prune_custom)] == [
        "payload.unknown",
    ]
