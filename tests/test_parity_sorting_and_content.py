"""Parameterized Rust vs. pure-Python parity tests for sorting and content classification (#584)."""

from __future__ import annotations

import contextlib
import os
import socket
from pathlib import Path

import pytest

from findfmt import _fallback
from findfmt.models import FileInfo, SortKey, TraversalConfig
from tests.test_parity_assertions import (
    ConfigOverrides,
    activate_rust_backend,
    assert_classify_path_parity,
    assert_file_info_parity,
    assert_traversal_parity,
)
from tests.test_parity_fixtures import (
    build_classification_and_encoding_tree,
    build_sorting_tree,
)


@pytest.mark.parametrize(
    "sort_by",
    [
        SortKey.NAME,
        SortKey.SIZE,
        SortKey.MTIME,
        SortKey.TIME,
        SortKey.CTIME,
        SortKey.VERSION,
        SortKey.NONE,
    ],
)
@pytest.mark.parametrize("reverse_sort", [False, True], ids=["asc", "rev"])
@pytest.mark.parametrize(
    "order_flags",
    [
        (False, False, False),
        (True, False, False),
        (False, True, True),
    ],
    ids=["interleaved", "dirs_first", "files_first_icase"],
)
def test_parity_all_sorting_modes_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sort_by: SortKey,
    *,
    reverse_sort: bool,
    order_flags: tuple[bool, bool, bool],
) -> None:
    """Verify 100% sequence parity across all SortKey modes, Unicode digits, dirs_first, and reverse."""
    dirs_first, files_first, ignore_case = order_flags
    root = build_sorting_tree(tmp_path)
    cfg = TraversalConfig(
        root_paths=(root,),
        sort_by=sort_by,
        reverse_sort=reverse_sort,
        dirs_first=dirs_first,
        files_first=files_first,
        ignore_case=ignore_case,
    )
    items = assert_traversal_parity(cfg, monkeypatch)
    assert len(items) >= 16


@pytest.mark.parametrize(
    ("scenario", "cfg_kwargs"),
    [
        ("all_visible", {}),
        ("all_with_hidden", {"include_hidden": True}),
        ("python_tag", {"include_tags": frozenset({"python"})}),
        ("binary_tag", {"include_tags": frozenset({"binary"})}),
        (
            "text_exclude_python",
            {
                "include_tags": frozenset({"text"}),
                "exclude_tags": frozenset({"python"}),
            },
        ),
        (
            "all_tags_exec_python",
            {"include_tags": frozenset({"python", "executable"}), "all_tags": True},
        ),
        ("shebang_python3", {"shebang_filter": "python3"}),
        ("shebang_env_s", {"shebang_filter": "env -S"}),
        ("shebang_ruby", {"shebang_filter": "ruby"}),
        ("plist_tag", {"include_tags": frozenset({"plist"})}),
        (
            "dockerfile_or_makefile",
            {"include_tags": frozenset({"dockerfile", "makefile"})},
        ),
        ("followed_links_hidden", {"include_hidden": True, "follow_symlinks": True}),
    ],
    ids=lambda val: val if isinstance(val, str) else None,
)
def test_parity_non_utf8_bidi_magic_shebang_and_filters(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    cfg_kwargs: ConfigOverrides,
) -> None:
    """Verify 100% parity on non-UTF-8 surrogateescape, bidi/control names, magic bytes, and shebangs."""
    root, probe_paths = build_classification_and_encoding_tree(tmp_path)
    rust_ext = activate_rust_backend(monkeypatch)
    with contextlib.ExitStack() as exit_stack:
        if os.name == "posix" and hasattr(os, "mkfifo"):
            live_sock_dir = root / "live_sk"
            live_sock_dir.mkdir()
            prev_cwd = Path.cwd()
            os.chdir(live_sock_dir)
            try:
                srv = exit_stack.enter_context(
                    socket.socket(socket.AF_UNIX, socket.SOCK_STREAM),
                )
                srv.bind("s.sock")
                probe_paths.append(live_sock_dir / "s.sock")
            finally:
                os.chdir(prev_cwd)

        cfg = TraversalConfig(root_paths=(root,), **cfg_kwargs)
        _ = assert_traversal_parity(cfg, monkeypatch)
        if scenario == "all_with_hidden":
            for probe in probe_paths:
                assert_classify_path_parity(
                    rust_ext,
                    probe,
                    root,
                    follow_symlinks=False,
                )
                assert_classify_path_parity(rust_ext, probe, root, follow_symlinks=True)

            with os.scandir(root) as scan_it:
                for entry in scan_it:
                    ep = Path(entry.path)
                    py_entry_info = _fallback.classify_file(
                        ep,
                        root_path=root,
                        entry=entry,
                    )
                    rs_entry_info = rust_ext.classify_file_rs(
                        ep,
                        root_path=root,
                        entry=entry,
                    )
                    assert isinstance(rs_entry_info, FileInfo)
                    assert_file_info_parity(rs_entry_info, py_entry_info)
