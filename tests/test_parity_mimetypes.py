"""Hybrid Rust (`_rust_ext`) vs. pure-Python (`_fallback`) parity suite for `mimetypes` (#112)."""

from __future__ import annotations

import mimetypes
import os
import stat
from pathlib import Path

import pytest

from findfmt import _fallback, core
from findfmt.models import FileInfo, TraversalConfig
from tests.test_parity_assertions import (
    activate_rust_backend,
    assert_file_info_parity,
    assert_traversal_parity,
)


def _build_mimetypes_parity_tree(tmp_path: Path) -> tuple[Path, list[Path]]:
    """Build a diverse directory tree exercising `mimetypes` and priority-chain edge cases."""
    root = tmp_path / "mime_parity_repo"
    (root / "pkg").mkdir(parents=True)
    (root / "empty_for_mime").mkdir(parents=True)
    py_mod = root / "pkg" / "service.py"
    py_mod.write_text("#!/usr/bin/env python3\nprint('service')\n", encoding="utf-8")
    upper_json = root / "pkg" / "DATA.JSON"
    upper_json.write_text('{"k": 1}\n', encoding="utf-8")
    tar_gz = root / "pkg" / "bundle.tar.gz"
    tar_gz.write_bytes(b"\x1f\x8b\x08\x00\x00\x00")
    spoofed_jpg = root / "pkg" / "spoofed.jpg"
    spoofed_jpg.write_text("#!/bin/sh\necho spoofed\n", encoding="utf-8")
    shebang_no_ext = root / "pkg" / "extensionless_py"
    shebang_no_ext.write_text(
        "#!/usr/bin/env python3\nprint('extless')\n",
        encoding="utf-8",
    )
    shebang_no_ext.chmod(shebang_no_ext.stat().st_mode | stat.S_IXUSR)
    makefile = root / "pkg" / "Makefile"
    makefile.write_text("all:\n\t@echo ok\n", encoding="utf-8")
    unknown = root / "empty_for_mime" / "mystery.unknownext112"
    unknown.write_bytes(b"\x00\xff\x10\x20")
    probes = [
        py_mod,
        upper_json,
        tar_gz,
        spoofed_jpg,
        shebang_no_ext,
        makefile,
        unknown,
    ]
    try:
        link_known = root / "pkg" / "alias.py"
        link_known.symlink_to(py_mod)
        link_no_ext = root / "pkg" / "alias_no_ext"
        link_no_ext.symlink_to(py_mod)
        dangling = root / "pkg" / "dangling.json"
        dangling.symlink_to(root / "pkg" / "missing.json")
        probes.extend([link_known, link_no_ext, dangling])
    except OSError:
        pass

    return root, probes


@pytest.mark.parametrize(
    "classifiers",
    [
        ("mimetypes",),
        ("mimetypes", "identify"),
        ("identify", "mimetypes"),
        ("identify",),
    ],
    ids=[
        "mimetypes_only",
        "mimetypes_then_identify",
        "identify_then_mimetypes",
        "identify_only",
    ],
)
@pytest.mark.parametrize("follow_symlinks", [False, True], ids=["nofollow", "follow"])
def test_parity_mimetypes_and_priority_chains_traversal_and_single_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    classifiers: tuple[str, ...],
    *,
    follow_symlinks: bool,
) -> None:
    """Assert 100% Rust vs. Python parity across `mimetypes` and priority chains."""
    root, probes = _build_mimetypes_parity_tree(tmp_path)
    rust_ext = activate_rust_backend(monkeypatch)
    # Full directory traversal parity
    cfg_all = TraversalConfig(
        root_paths=(root,),
        follow_symlinks=follow_symlinks,
        classifiers=classifiers,
    )
    items = assert_traversal_parity(cfg_all, monkeypatch)
    assert len(items) >= 7
    # Single-file root parity
    cfg_single_root = TraversalConfig(
        root_paths=(probes[0], probes[4]),
        follow_symlinks=follow_symlinks,
        classifiers=classifiers,
    )
    assert_traversal_parity(cfg_single_root, monkeypatch)
    # Tag filter & --prune parity when non-default classifiers bypass identify filename prefilter
    for tag_query in ("text", "python", "image"):
        cfg_tag = TraversalConfig(
            root_paths=(root,),
            follow_symlinks=follow_symlinks,
            include_tags=frozenset({tag_query}),
            classifiers=classifiers,
        )
        assert_traversal_parity(cfg_tag, monkeypatch)
        cfg_prune = TraversalConfig(
            root_paths=(root,),
            follow_symlinks=follow_symlinks,
            dirs_only=True,
            prune_empty=True,
            include_tags=frozenset({tag_query}),
            classifiers=classifiers,
        )
        assert_traversal_parity(cfg_prune, monkeypatch)
    # Per-file classify_file_rs and DirEntry classify_batch_rs parity
    for probe in [*probes, root / "pkg" / "nonexistent.py"]:
        py_info = _fallback.classify_file(
            probe,
            root_path=root,
            follow_symlinks=follow_symlinks,
            classifiers=classifiers,
        )
        rs_info = rust_ext.classify_file_rs(
            probe,
            root_path=root,
            follow_symlinks=follow_symlinks,
            classifiers=classifiers,
        )
        assert isinstance(rs_info, FileInfo)
        assert_file_info_parity(rs_info, py_info)

    with os.scandir(root / "pkg") as scan_it:
        candidates = [(Path(e.path), e, None) for e in scan_it if not e.is_dir(follow_symlinks=False)]

    batch_rs = rust_ext.classify_batch_rs(
        candidates,
        root_path=root,
        follow_symlinks=follow_symlinks,
        classifiers=classifiers,
    )
    batch_py = [
        _fallback.classify_file(
            p,
            root_path=root,
            entry=e,
            follow_symlinks=follow_symlinks,
            classifiers=classifiers,
        )
        for p, e, _ in candidates
    ]
    assert len(batch_rs) == len(batch_py)
    for r_item, p_item in zip(batch_rs, batch_py, strict=True):
        assert_file_info_parity(r_item, p_item)


def test_parity_runtime_add_type_and_no_extensions_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify runtime `mimetypes.add_type` and `FINDFMT_NO_EXTENSIONS=1` parity."""
    activate_rust_backend(monkeypatch)
    mimetypes.add_type("application/x-parity-112", ".parity112")
    custom = tmp_path / "record.parity112"
    custom.write_text("hello\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,), classifiers=("mimetypes",))
    rust_items = assert_traversal_parity(cfg, monkeypatch)
    assert len(rust_items) == 1
    assert rust_items[0].mime_type == "application/x-parity-112"
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    py_items = list(core.find_files(cfg))
    assert py_items == rust_items
