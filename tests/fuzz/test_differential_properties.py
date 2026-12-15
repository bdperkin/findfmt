"""Deterministic Python-Rust differential property tests for classification and traversal (#789)."""

from __future__ import annotations

import io
import os
import random
import struct
import zipfile
from typing import TYPE_CHECKING

from findfmt import _fallback, core
from findfmt._native_hooks import resolve_native_hooks, scoped_rust_hooks
from findfmt.models import FileInfo, SortKey, TraversalConfig

if TYPE_CHECKING:
    from pathlib import Path

try:
    from findfmt import _rust_ext
except ImportError:
    _rust_ext = None

_SORT_KEYS: tuple[SortKey, ...] = (
    SortKey.NAME,
    SortKey.VERSION,
    SortKey.SIZE,
    SortKey.MTIME,
    SortKey.CTIME,
    SortKey.NONE,
)
_CLASSIFIER_CHAINS: tuple[tuple[str, ...], ...] = (
    ("identify",),
    ("mime_guess",),
    ("mimetypes",),
    ("infer",),
    ("file_format",),
    ("mimetype_detector",),
    ("file_format", "identify"),
)
_EXT_POOL: tuple[str, ...] = (
    "",
    ".py",
    ".sh",
    ".json",
    ".txt",
    ".bin",
    ".zip",
    ".png",
    ".pdf",
)


def _crafted_zip_bytes(declared_len: int) -> bytes:
    """Synthesize a compact ZIP with a stored `mimetype` entry declaring `declared_len` bytes."""
    local = b"PK\x03\x04" + (b"\x00" * 22) + struct.pack("<HH", 8, 0) + b"mimetype"
    cd_offset = len(local)
    cd = (
        b"PK\x01\x02"
        + (b"\x00" * 6)
        + struct.pack("<H", 0)
        + (b"\x00" * 8)
        + struct.pack("<II", declared_len, declared_len)
        + struct.pack("<H", 8)
        + (b"\x00" * 12)
        + struct.pack("<I", 0)
        + b"mimetype"
    )
    eocd = b"PK\x05\x06" + (b"\x00" * 4) + struct.pack("<HHIIH", 1, 1, len(cd), cd_offset, 0)
    archive = local + cd + eocd
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        assert zf.getinfo("mimetype").file_size == declared_len

    return archive


def _generate_adversarial_payloads(rng: random.Random) -> list[bytes]:
    """Return a deterministic corpus of adversarial shebang, magic, boundary, and random byte buffers."""
    fixed: list[bytes] = [
        b"",
        b"#!/usr/bin/env -S python3 -u\nprint(1)\n",
        b"#!/bin/bash\r\necho crlf\r\n",
        b"#!/usr/bin/env sh\recho cr-only\r",
        b"#!/usr/bin/env python3\x00embedded-nul\nprint(2)\n",
        b"#!/usr/bin/env \xff\xfeinvalid-utf8\nbody\n",
        b"#!/usr/bin/env python3 " + (b"x" * 9000) + b"\n",
        b"#! /usr/bin/env nix-shell\n#! nix-shell -i bash -p bash\necho ok\n",
        b"\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00",
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
        b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n",
        b"PK\x03\x04\x14\x00\x00\x00\x08\x00",
        _crafted_zip_bytes(0xFFFF_FFFF),
        _crafted_zip_bytes(8192),
        (b"a" * 1023) + b"\x00" + b"tail",
        (b"a" * 1024) + b"\x00" + b"tail",
    ]
    random_samples = [rng.randbytes(rng.randint(0, 1200)) for _ in range(20)]
    return fixed + random_samples


def _assert_fileinfo_invariants(info: FileInfo, *, has_identify: bool) -> None:
    """Verify structural invariants on a classified regular-file `FileInfo` record."""
    assert isinstance(info.tags, frozenset)
    assert isinstance(info.size_bytes, int)
    assert info.size_bytes >= 0
    if "file" in info.tags:
        assert not ("text" in info.tags and "binary" in info.tags)
        if has_identify:
            assert ("text" in info.tags) ^ ("binary" in info.tags)

        assert ("executable" in info.tags) ^ ("non-executable" in info.tags)


def test_differential_classifier_adversarial_buffers(tmp_path: Path) -> None:
    """Assert Rust and pure-Python classifiers match across adversarial byte buffers and chains."""
    rng = random.Random(789_001)
    payloads = _generate_adversarial_payloads(rng)
    created_paths: list[Path] = []
    for idx, payload in enumerate(payloads):
        ext = _EXT_POOL[idx % len(_EXT_POOL)]
        fpath = tmp_path / f"sample_{idx:02d}{ext}"
        fpath.write_bytes(payload)
        if os.name == "posix":
            fpath.chmod(0o755 if idx % 2 == 0 else 0o644)

        created_paths.append(fpath)

    active_rust = _rust_ext if core.is_rust_backend_active() else None
    hooks = resolve_native_hooks(active_rust) if active_rust is not None else None
    for chain in _CLASSIFIER_CHAINS:
        expected_batch: list[FileInfo] = []
        has_identify = "identify" in chain
        with scoped_rust_hooks(hooks):
            for fpath in created_paths:
                py_info = _fallback.classify_file(
                    fpath,
                    root_path=tmp_path,
                    classifiers=chain,
                )
                core_info = core.classify_file(
                    fpath,
                    root_path=tmp_path,
                    classifiers=chain,
                )
                assert core_info == py_info, f"core/fallback mismatch for {fpath.name} chain={chain}"
                _assert_fileinfo_invariants(py_info, has_identify=has_identify)
                expected_batch.append(py_info)
                if active_rust is not None:
                    rs_info = active_rust.classify_file_rs(
                        fpath,
                        root_path=tmp_path,
                        classifiers=chain,
                    )
                    assert rs_info == py_info, f"rust/fallback mismatch for {fpath.name} chain={chain}"

        if active_rust is not None:
            rs_batch = active_rust.classify_batch_rs(
                [(p, None, None) for p in created_paths],
                root_path=tmp_path,
                classifiers=chain,
            )
            assert rs_batch == expected_batch, f"batch mismatch for chain={chain}"


def _build_generated_topology(root: Path, rng: random.Random, seed_idx: int) -> None:
    """Populate a deterministic multi-level directory tree with ignore files, scripts, and symlinks."""
    base_ts = 1_700_000_000 + seed_idx * 1_000
    (root / ".gitignore").write_text(
        "*.tmp\n!keep.tmp\n/anchored.log\nbuild/\n!build/ok.py\n",
        encoding="utf-8",
    )
    (root / ".dockerignore").write_text(
        "*.bak\n**/drop/**\n!sub/keep.py\n",
        encoding="utf-8",
    )
    if seed_idx % 2 == 0:
        (root / "package.json").write_text(
            '{"files":["sub/**/*.py","v*.txt","keep.tmp"],"main":"index.js"}',
            encoding="utf-8",
        )

    sub = root / "sub"
    nested = sub / "nested"
    build = root / "build"
    hidden_dir = root / ".hidden_dir"
    empty_dir = root / "empty_dir"
    for directory in (sub, nested, build, hidden_dir, empty_dir):
        directory.mkdir(parents=True, exist_ok=True)

    (sub / ".gitignore").write_text("*.skip\n!keep.skip\n", encoding="utf-8")
    files: list[tuple[Path, bytes, bool]] = [
        (root / "anchored.log", b"log\n", False),
        (root / "keep.tmp", b"kept\n", False),
        (root / "drop.tmp", b"dropped\n", False),
        (root / "index.js", b"export default 1;\n", False),
        (root / "v2.txt", b"two\n", False),
        (root / "v10.txt", b"ten\n", False),
        (root / "v02.txt", b"zero-two\n", False),
        (root / ".secret.py", b"x = 1\n", False),
        (sub / "keep.py", b"#!/usr/bin/env python3\nprint(1)\n", False),
        (sub / "exec_script", b"#!/usr/bin/env bash\necho hi\n", True),
        (sub / "nonexec_script", b"#!/usr/bin/env python3\nprint(2)\n", False),
        (sub / "bad.skip", b"skip\n", False),
        (sub / "keep.skip", b"keep\n", False),
        (nested / "deep.py", rng.randbytes(64), False),
        (nested / "drop.bak", b"bak\n", False),
        (build / "ok.py", b"print('ok')\n", False),
        (hidden_dir / "inside.py", b"print('hidden')\n", False),
    ]
    for offset, (fpath, content, make_exec) in enumerate(files):
        fpath.write_bytes(content)
        if make_exec and os.name == "posix":
            fpath.chmod(0o755)

        ts = base_ts + offset * 10
        os.utime(fpath, (ts, ts))

    if os.name == "posix":
        link_file = root / "link_to_keep.py"
        if not link_file.exists():
            link_file.symlink_to(sub / "keep.py")

    for offset, directory in enumerate(
        (nested, sub, build, hidden_dir, empty_dir, root),
    ):
        ts = base_ts + 500 + offset * 10
        os.utime(directory, (ts, ts))


def _canonical_key(item: FileInfo) -> tuple[str, str]:
    """Return a stable ordering key for comparing unordered `SortKey.NONE` results."""
    return (str(item.relative_path), str(item.path))


def _random_traversal_config(
    root: Path,
    rng: random.Random,
    case_idx: int,
) -> TraversalConfig:
    """Build a deterministic randomized `TraversalConfig` exercising ignore, pattern, and sort flags."""
    ignore_choices: tuple[tuple[str, ...], ...] = (
        ("gitignore",),
        ("gitignore", "docker"),
        ("gitignore", "npm"),
        ("gitignore", "docker", "npm"),
    )
    pattern_choices: tuple[tuple[str, ...], ...] = (
        (),
        ("*.py",),
        ("*.py|*.txt",),
        ("sub/*",),
    )
    exclude_choices: tuple[tuple[str, ...], ...] = ((), ("*.bak",), ("*drop*",))
    tag_choices: tuple[frozenset[str], ...] = (
        frozenset(),
        frozenset({"python"}),
        frozenset({"text"}),
    )
    sort_by = _SORT_KEYS[case_idx % len(_SORT_KEYS)]
    dirs_first = rng.choice((False, True))
    files_first = False if dirs_first else rng.choice((False, True))
    return TraversalConfig(
        root_paths=(root,),
        respect_gitignore=True,
        ignore_types=ignore_choices[case_idx % len(ignore_choices)],
        include_hidden=rng.choice((False, True)),
        follow_symlinks=rng.choice((False, True)) if os.name == "posix" else False,
        dirs_only=rng.choice((False, True)),
        dirs_first=dirs_first,
        files_first=files_first,
        reverse_sort=rng.choice((False, True)),
        ignore_case=rng.choice((False, True)),
        sort_by=sort_by,
        include_patterns=pattern_choices[case_idx % len(pattern_choices)],
        exclude_patterns=exclude_choices[case_idx % len(exclude_choices)],
        match_dirs=rng.choice((False, True)),
        prune_empty=rng.choice((False, True)),
        accumulate_size=rng.choice((False, True)),
        max_depth=rng.choice((None, 1, 2, 3)),
        file_limit=rng.choice((None, 3, 25)),
        include_tags=tag_choices[case_idx % len(tag_choices)],
        shebang_filter=rng.choice((None, "python")),
    )


def test_differential_traversal_generated_topologies(tmp_path: Path) -> None:
    """Assert Rust and pure-Python traversal match across generated directory trees and configs."""
    rng = random.Random(789_002)
    for case_idx in range(18):
        tree_root = tmp_path / f"topo_{case_idx:02d}"
        tree_root.mkdir()
        _build_generated_topology(tree_root, rng, case_idx)
        cfg = _random_traversal_config(tree_root, rng, case_idx)
        py_items = list(_fallback.find_files(cfg))
        core_items = list(core.find_files(cfg))
        if cfg.sort_by == SortKey.NONE:
            assert sorted(core_items, key=_canonical_key) == sorted(
                py_items,
                key=_canonical_key,
            )
        else:
            assert core_items == py_items, f"core/fallback mismatch on case={case_idx} cfg={cfg}"

        if _rust_ext is not None:
            rs_items = list(_rust_ext.find_files_rs(cfg))
            if cfg.sort_by == SortKey.NONE:
                assert sorted(rs_items, key=_canonical_key) == sorted(
                    py_items,
                    key=_canonical_key,
                )
            else:
                assert rs_items == py_items, f"rust/fallback mismatch on case={case_idx} cfg={cfg}"
