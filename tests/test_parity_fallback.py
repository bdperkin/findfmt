"""Cross-backend fallback dispatch, panic recovery, and CLI exit-code parity tests (#783)."""

from __future__ import annotations

import dataclasses
import errno
import gc
import importlib
import types
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from findfmt import _fallback, core
from findfmt._panic_replay import dedup_on_error, track_on_error
from findfmt.cli import app
from findfmt.models import FileInfo, SortKey, TraversalConfig
from findfmt.traversal._pruning import ACTIVE_RUST_BATCH_HOOKS
from tests.test_parity_assertions import activate_rust_backend, assert_file_info_parity

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


class _SimulatedPanicException(BaseException):
    """Fake PyO3 PanicException matching ``pyo3_runtime.PanicException``."""


_SimulatedPanicException.__module__ = "pyo3_runtime"
_SimulatedPanicException.__name__ = "PanicException"


def test_fallback_parity_no_extensions_import_error_and_panic(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FINDFMT_NO_EXTENSIONS=1, ImportError, and PanicException match native Rust output."""
    (tmp_path / "alpha.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "beta.sh").write_text("#!/usr/bin/env bash\necho hi\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,))

    activate_rust_backend(monkeypatch)
    rust_items = list(core.find_files(cfg))
    rust_single = core.classify_file(tmp_path / "alpha.py", root_path=tmp_path)

    # 1. FINDFMT_NO_EXTENSIONS=1
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    assert core.get_active_backend() == "python"
    env_items = list(core.find_files(cfg))
    env_single = core.classify_file(tmp_path / "alpha.py", root_path=tmp_path)
    assert len(env_items) == len(rust_items)
    for rs_item, py_item in zip(rust_items, env_items, strict=True):
        assert_file_info_parity(rs_item, py_item)

    assert_file_info_parity(rust_single, env_single)

    # 2. Missing compiled extension (ImportError)
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    monkeypatch.setattr(core, "_RUST_EXT", None)
    assert core.get_active_backend() == "python"
    import_items = list(core.find_files(cfg))
    for rs_item, py_item in zip(rust_items, import_items, strict=True):
        assert_file_info_parity(rs_item, py_item)

    # 3. Native PanicException in find_files, classify_file, and classify_batch_rs
    def _panicking_find(_cfg: TraversalConfig, *, on_error: object = None) -> Iterator[FileInfo]:
        del on_error
        yield rust_items[0]
        raise _SimulatedPanicException

    def _panicking_classify(*_args: object, **_kwargs: object) -> FileInfo:
        raise _SimulatedPanicException

    def _panicking_batch(*_args: object, **_kwargs: object) -> list[FileInfo]:
        raise _SimulatedPanicException

    fake_ext = types.SimpleNamespace(
        find_files=_panicking_find,
        classify_file=_panicking_classify,
        classify_batch_rs=_panicking_batch,
    )
    monkeypatch.setattr(core, "_RUST_EXT", fake_ext)

    panic_items = list(core.find_files(cfg))
    panic_single = core.classify_file(tmp_path / "alpha.py", root_path=tmp_path)
    assert len(panic_items) == len(rust_items)
    for rs_item, py_item in zip(rust_items, panic_items, strict=True):
        assert_file_info_parity(rs_item, py_item)

    assert_file_info_parity(rust_single, panic_single)


def test_panic_replay_resets_batch_hooks_and_prevents_rust_reentry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify _iter_fallback_with_hooks resets ACTIVE_RUST_BATCH_HOOKS before panic replay (#783 K4)."""
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b = 2\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("c = 3\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,))

    real_fallback = _fallback.find_files
    calls = 0
    seen_hooks_before_panic: list[object] = []
    seen_hooks_during_replay: list[object] = []

    def _hooked_fallback(
        run_cfg: TraversalConfig,
        *,
        on_error: Callable[[OSError], None] | None = None,
    ) -> Iterator[FileInfo]:
        nonlocal calls
        calls += 1
        if calls == 1:
            seen_hooks_before_panic.append(ACTIVE_RUST_BATCH_HOOKS.get())
            items = list(real_fallback(run_cfg, on_error=on_error))
            yield items[0]
            raise _SimulatedPanicException

        for item in real_fallback(run_cfg, on_error=on_error):
            seen_hooks_during_replay.append(ACTIVE_RUST_BATCH_HOOKS.get())
            yield item

    rust_ext = activate_rust_backend(monkeypatch)
    monkeypatch.setattr(_fallback, "find_files", _hooked_fallback)
    # Provide an extension stub with real classify hooks but no find_files so core.find_files
    # exercises _iter_fallback_with_hooks with active Rust batch hooks.
    monkeypatch.setattr(
        core,
        "_RUST_EXT",
        types.SimpleNamespace(
            classify_file=rust_ext.classify_file,
            classify_batch_rs=rust_ext.classify_batch_rs,
        ),
    )

    assert ACTIVE_RUST_BATCH_HOOKS.get() is None
    gen = core.find_files(cfg)
    first = next(gen)
    assert ACTIVE_RUST_BATCH_HOOKS.get() is None
    second = next(gen)
    # Closing mid-replay must not leave ACTIVE_RUST_BATCH_HOOKS leaked or raise ValueError
    assert ACTIVE_RUST_BATCH_HOOKS.get() is None
    assert isinstance(gen, types.GeneratorType)
    gen.close()
    assert ACTIVE_RUST_BATCH_HOOKS.get() is None
    assert first.relative_path.name == "a.py"
    assert second.relative_path.name == "b.py"
    assert seen_hooks_before_panic
    assert all(h is not None for h in seen_hooks_before_panic)
    assert seen_hooks_during_replay
    assert all(h is None for h in seen_hooks_during_replay)


def test_panic_replay_deduplicates_pre_panic_on_error_callbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify pre-panic OSErrors are not re-delivered during mid-stream panic replay (#783 N13)."""
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b = 2\n", encoding="utf-8")
    missing_a = tmp_path / "missing_a"
    missing_b = tmp_path / "missing_b"
    cfg = TraversalConfig(root_paths=(missing_a, tmp_path, missing_b))

    def _panicking_rust_find(
        run_cfg: TraversalConfig,
        *,
        on_error: Callable[[OSError], None] | None = None,
    ) -> Iterator[FileInfo]:
        if on_error is not None:
            on_error(FileNotFoundError(errno.ENOENT, "No such file", str(missing_a)))

        items = list(_fallback.find_files(TraversalConfig(root_paths=(tmp_path,))))
        yield items[0]
        del run_cfg
        raise _SimulatedPanicException

    monkeypatch.setattr(
        core,
        "_RUST_EXT",
        types.SimpleNamespace(find_files=_panicking_rust_find),
    )
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)

    delivered: list[OSError] = []
    items = list(core.find_files(cfg, on_error=delivered.append))
    assert [item.relative_path.name for item in items] == ["a.py", "b.py"]
    assert [err.filename for err in delivered] == [str(missing_a), str(missing_b)]

    # Direct coverage of filename=None error deduplication
    seen: Counter[tuple[int | None, str | None]] = Counter()
    recorded: list[OSError] = []
    tracker = track_on_error(recorded.append, seen)
    deduper = dedup_on_error(recorded.append, seen)
    assert tracker is not None
    assert deduper is not None
    tracker(OSError(errno.EACCES, "no filename"))
    deduper(OSError(errno.EACCES, "no filename"))
    deduper(OSError(errno.EPERM, "new error"))
    assert [err.errno for err in recorded] == [errno.EACCES, errno.EPERM]


@pytest.mark.parametrize(
    ("extra_args", "expected_exit"),
    [
        ([], 0),
        (["--tag", "rust", "--exit-status"], 1),
        (["--max-depth", "-1"], 2),
        (["--classifier", "nonexistent-backend"], 2),
    ],
)
def test_cli_exit_code_and_diagnostics_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    extra_args: list[str],
    expected_exit: int,
) -> None:
    """Verify CLI exit codes and --diagnostics output match across Rust and fallback modes."""
    (tmp_path / "sample.py").write_text("print(1)\n", encoding="utf-8")
    activate_rust_backend(monkeypatch)
    runner = CliRunner()

    rs_res = runner.invoke(app, [*extra_args, str(tmp_path)], env={"FINDFMT_NO_EXTENSIONS": "0"})
    py_res = runner.invoke(app, [*extra_args, str(tmp_path)], env={"FINDFMT_NO_EXTENSIONS": "1"})
    assert rs_res.exit_code == expected_exit
    assert py_res.exit_code == expected_exit

    rs_diag = runner.invoke(app, ["--diagnostics"], env={"FINDFMT_NO_EXTENSIONS": "0"})
    py_diag = runner.invoke(app, ["--diagnostics"], env={"FINDFMT_NO_EXTENSIONS": "1"})
    assert rs_diag.exit_code == 0
    assert py_diag.exit_code == 0
    assert "Backend: rust" in rs_diag.stdout
    assert "Backend: python" in py_diag.stdout


def test_panic_replay_unsorted_sort_key_none_uses_multiset_dedup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SortKey.NONE panic replay deduplicates yielded items by (path, relative_path) (#911)."""
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b = 2\n", encoding="utf-8")
    cfg = TraversalConfig(root_paths=(tmp_path,), sort_by=SortKey.NONE)

    def _panicking_unsorted_find(
        run_cfg: TraversalConfig,
        *,
        on_error: Callable[[OSError], None] | None = None,
    ) -> Iterator[FileInfo]:
        del on_error
        items = list(_fallback.find_files(run_cfg))
        yield items[0]
        raise _SimulatedPanicException

    monkeypatch.setattr(
        core,
        "_RUST_EXT",
        types.SimpleNamespace(find_files=_panicking_unsorted_find),
    )
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)

    replayed = list(core.find_files(cfg))
    assert sorted(item.relative_path.name for item in replayed) == ["a.py", "b.py"]


def test_file_info_positional_field_order_matches_rust_bridge() -> None:
    """Guard FileInfo dataclass field order against positional PyTuple construction in py_bridge.rs."""
    expected_fields = (
        "path",
        "relative_path",
        "tags",
        "shebang",
        "mime_type",
        "is_executable",
        "is_symlink",
        "symlink_target",
        "size_bytes",
        "permissions_str",
        "owner_user",
        "owner_group",
        "inode",
        "device",
        "accumulated_size",
        "mtime",
        "ctime",
        "indicator",
    )
    actual_fields = tuple(f.name for f in dataclasses.fields(FileInfo))
    assert actual_fields == expected_fields


def test_native_git_config_include_fallback_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify native git-config parser falls back on global [include] and ignores repo .git/config."""
    repo = tmp_path / "inc_repo"
    (repo / ".git" / "objects").mkdir(parents=True)
    (repo / ".git" / "refs").mkdir(parents=True)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    excl = tmp_path / "included_excludes.ign"
    excl.write_text("secret.log\n", encoding="utf-8")
    inc_cfg = tmp_path / "extra.gitconfig"
    inc_cfg.write_text(f'[core]\n\texcludesFile = "{excl.as_posix()}"\n', encoding="utf-8")
    global_cfg = tmp_path / "global.gitconfig"
    global_cfg.write_text(f'[include]\n\tpath = "{inc_cfg.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_cfg))
    (repo / ".git" / "config").write_text(
        '[core]\n\texcludesFile = "nonexistent_repo.ign"\n',
        encoding="utf-8",
    )
    (repo / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "secret.log").write_text("hidden\n", encoding="utf-8")

    activate_rust_backend(monkeypatch)
    cfg = TraversalConfig(root_paths=(repo,), respect_gitignore=True)
    rs_names = [f.relative_path.name for f in core.find_files(cfg)]
    py_names = [f.relative_path.name for f in _fallback.find_files(cfg)]
    assert rs_names == py_names
    assert "keep.py" in rs_names
    assert "secret.log" not in rs_names


def test_rust_iterator_gc_traverse_with_cached_root_and_prefix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise RustFileIterator.__traverse__ with cached root_path and prefix_path populated."""
    activate_rust_backend(monkeypatch)
    rust_ext = importlib.import_module("findfmt._rust_ext")
    sub_root = tmp_path / "gc_prefix_dir"
    sub_root.mkdir()
    (sub_root / "a.py").write_text("a = 1\n", encoding="utf-8")
    (sub_root / "b.py").write_text("b = 2\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    gc_it = rust_ext.find_files_rs(TraversalConfig(root_paths=(Path("gc_prefix_dir"),), relative_prefix=True))
    first_item = next(gc_it)
    assert first_item.path.name == "a.py"
    gc.collect()
    assert [f.path.name for f in gc_it] == ["b.py"]
