"""Unit tests for classifier relative paths, metadata inspection, and FIFO buffer safety."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from unittest.mock import MagicMock, patch

from findfmt import classifier
from findfmt.classifier import (
    _inspect_metadata,
    _resolve_relative,
    classify_file,
    compute_relative_prefix,
    extract_shebang_from_buffer,
)
from findfmt.classifiers._inspection import _read_initial_buffer
from findfmt.classifiers.identify_backend import identify_tags as _identify_tags


def test_compute_relative_prefix() -> None:
    # Non-absolute relative root
    assert compute_relative_prefix(Path("assets")) == Path("assets")
    assert compute_relative_prefix(Path("./assets")) == Path("assets")
    assert compute_relative_prefix(Path()) is None
    # Absolute root inside cwd
    cwd = Path.cwd()
    inside_dir = cwd / "src"
    assert compute_relative_prefix(inside_dir) == Path("src")
    assert compute_relative_prefix(cwd) is None
    # Absolute root outside cwd (unrelated)
    unrelated = Path("/some/unrelated/directory/outside/cwd").resolve()
    assert compute_relative_prefix(unrelated) == unrelated
    with patch.object(Path, "relative_to", side_effect=ValueError("outside cwd")):
        assert compute_relative_prefix(cwd) == cwd


def test_classify_file_with_prefix(tmp_path: Path) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    f = sub / "doc.txt"
    f.write_text("hello", encoding="utf-8")
    info = classify_file(f, root_path=sub, prefix=Path("my_prefix"))
    assert info.relative_path == Path("my_prefix/doc.txt")
    # Prefix "." or empty returns un-prefixed relative path
    info_dot = classify_file(f, root_path=sub, prefix=Path())
    assert info_dot.relative_path == Path("doc.txt")


def test_resolve_relative_relpath_error(tmp_path: Path) -> None:
    f = tmp_path / "a.txt"
    with patch("os.path.relpath", side_effect=ValueError("different drive")):
        assert _resolve_relative(f, Path("/other/root")) == f


def test_resolve_relative_sibling_unrelated(tmp_path: Path) -> None:
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_a.mkdir()
    dir_b.mkdir()
    f = dir_a / "a.txt"
    f.write_text("data", encoding="utf-8")
    assert _resolve_relative(f, dir_b) == f


def test_identify_tags_empty_shebang_and_errors(tmp_path: Path) -> None:
    # Buffer starting with #! but with invalid or unknown shebang that yields empty parts
    with patch("identify.identify.parse_shebang", return_value=()):
        tags = _identify_tags(
            tmp_path / "script",
            str(tmp_path / "script"),
            exists=True,
            is_regular_or_symlink=True,
            buffer=b"#!\n",
            is_executable=True,
        )
        assert "file" in tags
        assert "executable" in tags
    # tags_from_path raises OSError when buffer is None
    with patch("identify.identify.tags_from_path", side_effect=OSError("read error")):
        tags_err = _identify_tags(
            tmp_path / "err.py",
            str(tmp_path / "err.py"),
            exists=True,
            is_regular_or_symlink=True,
            buffer=None,
        )
        assert "python" in tags_err


def test_inspect_metadata_direntry_error_branches(tmp_path: Path) -> None:
    mock_entry = MagicMock(spec=os.DirEntry)
    mock_entry.is_symlink.side_effect = OSError("symlink check error")
    mock_entry.stat.side_effect = OSError("stat error")
    is_sym, exists, is_file, size, st = _inspect_metadata(
        tmp_path / "file",
        entry=mock_entry,
    )
    assert not is_sym
    assert not exists
    assert not is_file
    assert size == 0
    assert st is None
    mock_entry2 = MagicMock(spec=os.DirEntry)
    mock_entry2.is_symlink.return_value = True
    fake_stat = tmp_path.stat()
    mock_entry2.stat.return_value = fake_stat
    is_sym2, exists2, is_file2, size2, _ = _inspect_metadata(
        tmp_path / "sym",
        entry=mock_entry2,
    )
    assert is_sym2
    assert exists2
    assert not is_file2
    assert size2 == fake_stat.st_size


def test_extract_shebang_from_buffer() -> None:
    assert extract_shebang_from_buffer(b"#!/bin/bash\necho hi") == "#!/bin/bash"
    assert extract_shebang_from_buffer(b"no shebang here") is None


def test_classify_file_with_direntry(tmp_path: Path) -> None:
    f = tmp_path / "script.py"
    f.write_text("print('hello')", encoding="utf-8")
    entries = list(os.scandir(tmp_path))
    py_entry = next(e for e in entries if e.name == "script.py")
    info = classify_file(f, root_path=tmp_path, entry=py_entry)
    assert "python" in info.tags
    assert info.size_bytes > 0
    assert info.path == f


def test_fifo_swap_does_not_block(tmp_path: Path) -> None:
    """Verify swapped FIFO never blocks execution and is treated as non-regular."""
    # 1. Real POSIX FIFO test (when mkfifo is available)
    if hasattr(os, "mkfifo"):
        swap_path = tmp_path / "swap.pipe"
        swap_path.write_text("initial regular content\n", encoding="utf-8")
        orig_inspect = _inspect_metadata

        def swapped_inspect(
            path: Path,
            entry: os.DirEntry[str] | None = None,
            *,
            follow_symlinks: bool = False,
        ) -> tuple[bool, bool, bool, int, os.stat_result | None]:
            res = orig_inspect(path, entry=entry, follow_symlinks=follow_symlinks)
            path.unlink()
            os.mkfifo(path)
            return res

        with (
            patch.object(classifier, "_inspect_metadata", side_effect=swapped_inspect),
            patch("os.open", wraps=os.open) as spy_open,
            patch("os.read", wraps=os.read) as spy_read,
        ):
            info = classify_file(swap_path, root_path=tmp_path)

        assert spy_open.called
        assert (spy_open.call_args.args[1] & getattr(os, "O_NONBLOCK", 0)) != 0
        spy_read.assert_not_called()
        assert info.indicator == "|"
        assert info.shebang is None
        assert "file" not in info.tags
        assert info.permissions_str is not None
        assert info.permissions_str.startswith("p")
    # 2. Mocked FIFO swap test (ensures coverage across all platforms including Windows)
    mock_path = tmp_path / "mock_swap.pipe"
    mock_path.write_text("initial content\n", encoding="utf-8")
    mock_stat = MagicMock(spec=os.stat_result)
    mock_stat.st_mode = stat.S_IFIFO | 0o644
    mock_stat.st_size = 0
    mock_stat.st_mtime = 1000.0
    mock_stat.st_ctime = 1000.0
    mock_stat.st_uid = 1000
    mock_stat.st_gid = 1000
    mock_stat.st_ino = 12345
    mock_stat.st_dev = 67890
    with (
        patch("os.open", return_value=99),
        patch("os.fstat", return_value=mock_stat),
        patch("os.close") as mock_close,
    ):
        info_mock = classify_file(mock_path, root_path=tmp_path)

    mock_close.assert_called_once_with(99)
    assert info_mock.indicator == "|"
    assert info_mock.shebang is None
    assert "file" not in info_mock.tags
    assert info_mock.permissions_str is not None
    assert info_mock.permissions_str.startswith("p")


def test_read_initial_buffer_error_handling(tmp_path: Path) -> None:
    """Verify _read_initial_buffer handles open and fstat OSError conditions gracefully."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("data", encoding="utf-8")
    # os.open failure returns (b"", None)
    with patch("os.open", side_effect=OSError("Open denied")):
        assert _read_initial_buffer(test_file) == (b"", None)
    # os.fstat failure closes fd and returns (b"", None)
    with (
        patch("os.open", return_value=88),
        patch("os.fstat", side_effect=OSError("fstat error")),
        patch("os.close") as mock_close,
    ):
        assert _read_initial_buffer(test_file) == (b"", None)
        mock_close.assert_called_once_with(88)
