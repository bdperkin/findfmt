"""Cross-backend parity tests for shebangs, special files, sorting, ignores, and --from-file (#783)."""

from __future__ import annotations

import contextlib
import os
import socket
import stat
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from findfmt.models import SortKey, TraversalConfig
from tests.test_parity_assertions import assert_traversal_parity

if TYPE_CHECKING:
    from collections.abc import Generator


@contextlib.contextmanager
def _chmod_guard(target: Path, mode: int) -> Generator[None]:
    """Temporarily apply POSIX permissions and restore 0o755 on exit."""
    original = stat.S_IMODE(target.stat().st_mode)
    target.chmod(mode)
    try:
        yield
    finally:
        target.chmod(original)


def test_parity_shebang_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify shebang parity across CRLF, control whitespace, quotes, long lines, and nix-shell."""
    cases: dict[str, bytes] = {
        "crlf_script": b"#!/usr/bin/env python3\r\nprint(1)\r\n",
        "vtab_script": b"#!\x0b/usr/bin/env\x0cpython3\nprint(1)\n",
        "empty_quotes": b'#!/usr/bin/env -S "" python3\nprint(1)\n',
        "escaped_quote": b'#!/usr/bin/env -S "foo\\"bar" python3\nprint(1)\n',
        "long_520": b"#!/usr/bin/env -S " + (b"a" * 520) + b" python3\nprint(1)\n",
        "long_2100": b"#!/usr/bin/env -S " + (b"a" * 2100) + b" python3\nprint(1)\n",
        "nix_multi": b"#!/usr/bin/env nix-shell\n#!nix-shell -i bash -p git\necho hi\n",
        "nix_nonascii": b"#!/usr/bin/env nix-shell\n#!nix-shell -i python3 # \xc3\xa9\nprint(1)\n",
    }
    for name, payload in cases.items():
        (tmp_path / name).write_bytes(payload)

    all_items = assert_traversal_parity(
        TraversalConfig(root_paths=(tmp_path,)),
        monkeypatch,
    )
    assert len(all_items) == len(cases)
    sb_tag_items = assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"python", "bash"}),
            exclude_tags=frozenset({"shell"}),
            shebang_filter="python3",
        ),
        monkeypatch,
    )
    assert any(item.relative_path.name == "crlf_script" for item in sb_tag_items)


@pytest.mark.skipif(
    os.name != "posix",
    reason="POSIX symlinks, FIFOs, sockets, and chmod required",
)
def test_parity_special_roots_symlinks_and_unreadable_subdirs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify parity on broken/dir/FIFO/socket symlinks, special roots, and unreadable subdirs."""
    real_dir = tmp_path / "real_dir"
    real_dir.mkdir()
    (real_dir / "inside.py").write_text("x = 1\n", encoding="utf-8")
    dir_link = tmp_path / "dir_link"
    dir_link.symlink_to(real_dir, target_is_directory=True)
    broken_link = tmp_path / "broken_link"
    broken_link.symlink_to(tmp_path / "missing_target")
    fifo_path = tmp_path / "named_pipe"
    os.mkfifo(fifo_path)
    fifo_link = tmp_path / "fifo_link"
    fifo_link.symlink_to(fifo_path)
    # Special roots: broken symlink, symlink-to-directory, and FIFO
    for follow in (False, True):
        assert_traversal_parity(
            TraversalConfig(root_paths=(broken_link,), follow_symlinks=follow),
            monkeypatch,
        )
        assert_traversal_parity(
            TraversalConfig(root_paths=(dir_link,), follow_symlinks=follow),
            monkeypatch,
        )
        assert_traversal_parity(
            TraversalConfig(root_paths=(fifo_path,), follow_symlinks=follow),
            monkeypatch,
        )
    # Live socket + symlink to socket + symlink to FIFO inside scanned tree
    sock_dir = tmp_path / "sock_dir"
    sock_dir.mkdir()
    prev_cwd = Path.cwd()
    os.chdir(sock_dir)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
            srv.bind("live.sock")
            sock_link = tmp_path / "sock_link"
            sock_link.symlink_to(sock_dir / "live.sock")
            for follow in (False, True):
                assert_traversal_parity(
                    TraversalConfig(root_paths=(tmp_path,), follow_symlinks=follow),
                    monkeypatch,
                )
    finally:
        os.chdir(prev_cwd)
    # Unreadable subdirectory (normal + --dirs-only --prune) when running non-root
    if os.geteuid() != 0:
        locked = tmp_path / "locked_sub"
        locked.mkdir()
        (locked / "secret.py").write_text("s = 1\n", encoding="utf-8")
        with _chmod_guard(locked, 0o000):
            assert_traversal_parity(
                TraversalConfig(root_paths=(tmp_path,)),
                monkeypatch,
            )
            assert_traversal_parity(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    dirs_only=True,
                    prune_empty=True,
                ),
                monkeypatch,
            )


def test_parity_sorting_symlinks_xdev_and_accumulate_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sorting on followed symlinks, case ties, dirs_first+max_depth, -x+--prune, and --du."""
    sub_a = tmp_path / "alpha"
    sub_b = tmp_path / "beta"
    sub_a.mkdir()
    sub_b.mkdir()
    small = sub_a / "small.txt"
    large = sub_a / "large.txt"
    small.write_bytes(b"a" * 10)
    os.utime(small, (1_700_000_000, 1_700_000_000))
    large.write_bytes(b"b" * 500)
    os.utime(large, (1_700_000_500, 1_700_000_500))
    case_file = sub_b / "Case.txt"
    other_file = sub_b / "other.txt"
    case_file.write_text("upper\n", encoding="utf-8")
    os.utime(case_file, (1_700_000_300, 1_700_000_300))
    other_file.write_text("lower\n", encoding="utf-8")
    os.utime(other_file, (1_700_000_400, 1_700_000_400))
    (sub_b / ".hidden_note").write_text("secret\n", encoding="utf-8")
    symlinks_ok = True
    try:
        (sub_b / "link_to_large").symlink_to(large)
        (sub_b / "link_to_small").symlink_to(small)
        (sub_b / "broken_link").symlink_to(tmp_path / "does_not_exist")
        (sub_b / "cycle_link").symlink_to(sub_b, target_is_directory=True)
    except OSError:
        symlinks_ok = False
    # Sort inside sub_b so Windows NTFS non-resident directory size (#903) does not skew dir order
    for sort_by in (SortKey.SIZE, SortKey.TIME, SortKey.CTIME):
        assert_traversal_parity(
            TraversalConfig(
                root_paths=(sub_b,),
                sort_by=sort_by,
                follow_symlinks=symlinks_ok,
            ),
            monkeypatch,
        )

    assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            sort_by=SortKey.NAME,
            ignore_case=True,
            reverse_sort=True,
        ),
        monkeypatch,
    )
    assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            dirs_only=True,
            dirs_first=True,
            max_depth=1,
            one_file_system=True,
            prune_empty=True,
        ),
        monkeypatch,
    )
    for follow in (False, symlinks_ok):
        for hidden in (False, True):
            assert_traversal_parity(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    accumulate_size=True,
                    follow_symlinks=follow,
                    include_hidden=hidden,
                ),
                monkeypatch,
            )


def test_parity_surrogate_globs_multi_ignore_and_offline_from_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-UTF-8 globs/ignores, multi --ignore-file negation, and offline --from-file."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    (repo / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "drop.tmp").write_text("temp\n", encoding="utf-8")
    (repo / "extra.log").write_text("log\n", encoding="utf-8")
    ign_a = tmp_path / "ign_a"
    ign_b = tmp_path / "ign_b"
    ign_a.write_text("*.log\n", encoding="utf-8")
    ign_b.write_text("!extra.log\n*.bak\n", encoding="utf-8")
    (repo / "drop.bak").write_text("bak\n", encoding="utf-8")
    assert_traversal_parity(
        TraversalConfig(
            root_paths=(repo,),
            ignore_files=(ign_a, ign_b),
            ignore_types=("docker",),
            include_patterns=("*.py|*.log",),
        ),
        monkeypatch,
    )
    if os.name == "posix":
        raw_name = os.fsdecode(b"bad_\xff_file.py")
        surrogate_created = False
        with contextlib.suppress(OSError):
            (repo / raw_name).write_text("y = 2\n", encoding="utf-8")
            surrogate_created = True

        if surrogate_created:
            for icase in (False, True):
                assert_traversal_parity(
                    TraversalConfig(
                        root_paths=(repo,),
                        include_patterns=("*.py",),
                        ignore_case=icase,
                    ),
                    monkeypatch,
                )
    # Offline --from-file: NUL-delimited and outline format with allow_outside_root
    nul_list = tmp_path / "nul_paths.bin"
    nul_list.write_bytes(b"keep.py\x00sub/virtual.rs\x00../outside.sh\x00")
    assert_traversal_parity(
        TraversalConfig(
            root_paths=(repo,),
            from_file=str(nul_list),
            offline=True,
            allow_outside_root=True,
        ),
        monkeypatch,
    )
    outline_list = tmp_path / "outline.txt"
    outline_list.write_text("pkg\n\tmod.py\n\tlink.py -> mod.py\n", encoding="utf-8")
    assert_traversal_parity(
        TraversalConfig(
            root_paths=(repo,),
            from_file=str(outline_list),
            offline=True,
        ),
        monkeypatch,
    )
