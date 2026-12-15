"""Unit tests for the `mimetypes` backend, priority chains, and Tier 4 hooks (#112)."""

from __future__ import annotations

import mimetypes
import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import pytest

from findfmt import (
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    TraversalConfig,
    UnsupportedClassifierError,
    _fallback,
    clear_classifiers,
    core,
    get_registered_classifiers,
    normalize_classifier_chain,
    register_classifier,
    unregister_classifier,
)
from findfmt.classifiers import get_available_classifier_names

if TYPE_CHECKING:
    pass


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


def test_mimetypes_backend_zero_disk_reads_and_edge_cases(tmp_path: Path) -> None:
    """Verify `mimetypes` classifies by extension with zero `os.open` / `os.read` syscalls."""
    py_file = tmp_path / "module.py"
    py_file.write_text("#!/usr/bin/env python3\nprint('hi')\n", encoding="utf-8")
    upper_json = tmp_path / "CONFIG.JSON"
    upper_json.write_text('{"ok": true}\n', encoding="utf-8")
    compound = tmp_path / "archive.tar.gz"
    compound.write_bytes(b"\x1f\x8b\x08\x00")
    no_ext = tmp_path / "runner_script"
    no_ext.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    no_ext.chmod(no_ext.stat().st_mode | stat.S_IXUSR)
    unknown_ext = tmp_path / "blob.unknownext999"
    unknown_ext.write_bytes(b"\x00\x01\x02\x03")
    with (
        patch(
            "os.open",
            side_effect=AssertionError("os.open must not be called"),
        ) as spy_open,
        patch(
            "os.read",
            side_effect=AssertionError("os.read must not be called"),
        ) as spy_read,
    ):
        info_py = _fallback.classify_file(
            py_file,
            root_path=tmp_path,
            classifiers=("mimetypes",),
        )
        info_upper = _fallback.classify_file(
            upper_json,
            root_path=tmp_path,
            classifiers="mimetypes",
        )
        info_comp = _fallback.classify_file(
            compound,
            root_path=tmp_path,
            classifiers=("mimetypes",),
        )
        info_no_ext = _fallback.classify_file(
            no_ext,
            root_path=tmp_path,
            classifiers=("mimetypes",),
        )
        info_unk = _fallback.classify_file(
            unknown_ext,
            root_path=tmp_path,
            classifiers=("mimetypes",),
        )
        info_missing = _fallback.classify_file(
            tmp_path / "missing.py",
            root_path=tmp_path,
            classifiers=("mimetypes",),
        )

    spy_open.assert_not_called()
    spy_read.assert_not_called()
    assert info_py.mime_type is not None
    assert f"mime:{info_py.mime_type}" in info_py.tags
    assert "text" in info_py.tags
    assert "python" not in info_py.tags
    assert info_py.shebang is None
    assert {"file", "non-executable"}.issubset(info_py.tags)
    assert info_upper.mime_type == "application/json"
    assert {"file", "non-executable", "mime:application/json", "application"} == set(
        info_upper.tags,
    )
    assert info_comp.mime_type is not None
    assert f"mime:{info_comp.mime_type}" in info_comp.tags
    assert info_no_ext.mime_type is None
    assert info_no_ext.shebang is None
    if os.name != "nt":
        assert set(info_no_ext.tags) == {"file", "executable"}

    assert info_unk.mime_type is None
    assert set(info_unk.tags) == {"file", "non-executable"}
    assert info_missing.mime_type is not None
    assert "file" not in info_missing.tags


def test_mimetypes_runtime_add_type_and_windows_pathext(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify runtime `mimetypes.add_type()` overrides and Windows `PATHEXT` adjustment."""
    custom_ext = ".findfmttest112"
    mimetypes.add_type("application/x-findfmt-112", custom_ext)
    custom_file = tmp_path / f"artifact{custom_ext}"
    custom_file.write_text("payload\n", encoding="utf-8")
    info_custom_py = _fallback.classify_file(custom_file, classifiers=("mimetypes",))
    info_custom_core = core.classify_file(custom_file, classifiers=("mimetypes",))
    assert info_custom_py.mime_type == "application/x-findfmt-112"
    assert "mime:application/x-findfmt-112" in info_custom_py.tags
    assert info_custom_core == info_custom_py
    bat_file = tmp_path / "build.bat"
    bat_file.write_text("@echo off\n", encoding="utf-8")
    with monkeypatch.context() as mp:
        mp.setattr("os.name", "nt")
        mp.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
        info_bat = _fallback.classify_file(bat_file, classifiers=("mimetypes",))

    assert info_bat.is_executable is True
    assert "executable" in info_bat.tags
    assert "non-executable" not in info_bat.tags


def test_priority_chain_short_circuit_and_fallthrough(tmp_path: Path) -> None:
    """Verify `('mimetypes', 'identify')` short-circuits on extensions and falls through otherwise."""
    known = tmp_path / "app.py"
    known.write_text("#!/usr/bin/env python3\nprint(1)\n", encoding="utf-8")
    script_no_ext = tmp_path / "deploy_tool"
    script_no_ext.write_text("#!/usr/bin/env python3\nprint(2)\n", encoding="utf-8")
    script_no_ext.chmod(script_no_ext.stat().st_mode | stat.S_IXUSR)
    with patch(
        "os.open",
        side_effect=AssertionError("known extension must short-circuit"),
    ):
        short_info = _fallback.classify_file(
            known,
            classifiers=("mimetypes", "identify"),
        )

    assert short_info.mime_type is not None
    assert "python" not in short_info.tags
    assert short_info.shebang is None
    fallthrough_info = _fallback.classify_file(
        script_no_ext,
        classifiers=("mimetypes", "identify"),
    )
    assert "python" in fallthrough_info.tags
    assert fallthrough_info.shebang == "#!/usr/bin/env python3"
    # Early tag prefiltering in traversal must NOT skip `.py` when `-e python` is paired with mimetypes
    cfg_excl = TraversalConfig(
        root_paths=(tmp_path,),
        exclude_tags=frozenset({"python"}),
        classifiers=("mimetypes",),
    )
    found_names = {f.path.name for f in core.find_files(cfg_excl)}
    assert "app.py" in found_names


def test_registry_validation_and_normalization_errors() -> None:
    """Exercise classifier registry lifecycle, deduplication, and validation errors."""
    assert normalize_classifier_chain(None) == ("identify",)
    assert normalize_classifier_chain("MIMETYPES, identify, mimetypes") == (
        "mimetypes",
        "identify",
    )
    assert normalize_classifier_chain([ClassifierBackend.MIMETYPES]) == ("mimetypes",)
    for bad_chain in ("", " , ", [], ["unknown_engine"]):
        with pytest.raises(UnsupportedClassifierError):
            normalize_classifier_chain(bad_chain)

    with pytest.raises(TypeError, match="callable"):
        register_classifier("bad", cast("Any", 123))

    for bad_name in ("", "   ", "a,b"):
        with pytest.raises(ValueError, match="Invalid classifier name"):
            register_classifier(bad_name, lambda _ctx: None)

    for builtin in ("identify", "MIMETYPES"):
        with pytest.raises(ValueError, match="built-in"):
            register_classifier(builtin, lambda _ctx: None)

    def _custom_one(_ctx: ClassifierContext) -> ClassificationOutcome:
        return ClassificationOutcome(matched=True, tags=frozenset({"custom-one"}))

    def _custom_two(_ctx: ClassifierContext) -> ClassificationOutcome:
        return ClassificationOutcome(matched=True, tags=frozenset({"custom-two"}))

    assert register_classifier("  MyCustom ", _custom_one) == "mycustom"
    assert get_registered_classifiers() == {"mycustom": _custom_one}
    assert "mycustom" in get_available_classifier_names()
    with pytest.raises(ValueError, match="already registered"):
        register_classifier("mycustom", _custom_two)

    assert register_classifier("mycustom", _custom_two, replace=True) == "mycustom"
    assert get_registered_classifiers()["mycustom"] is _custom_two
    assert unregister_classifier("MYCUSTOM") is True
    assert unregister_classifier("mycustom") is False
