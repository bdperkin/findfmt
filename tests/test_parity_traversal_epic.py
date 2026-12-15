"""Combined end-to-end Rust vs. Python parity test for Epic #383 guarantees.

Exercises relative traversal roots (#322/#323), symlink emission and cycle guards
under ``-l`` and ``--prune`` (#318/#321/#337), missing-path diagnostics (#320),
and multi-source ignore rules (``.gitignore``, ``.dockerignore``, ``.eslintignore``,
#111/#444-#447/#843) together in a single workspace.
"""

from __future__ import annotations

import errno
from pathlib import Path
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from findfmt import core
from findfmt.cli import app
from findfmt.models import TraversalConfig
from tests.test_parity_assertions import assert_traversal_parity

if TYPE_CHECKING:
    import pytest


def _build_epic_383_workspace(tmp_path: Path) -> tuple[Path, bool]:
    """Create a repository workspace combining relative root, ignore presets, and symlink cycles."""
    workspace = tmp_path / "workspace"
    (workspace / ".git").mkdir(parents=True)
    for rel_dir in (
        "src",
        "build",
        "ignored_dir",
        "only_ignored",
        "cycle_dir",
        "empty_cycle",
        "links",
    ):
        (workspace / rel_dir).mkdir()

    (workspace / ".gitignore").write_text("*.log\nignored_dir/\n", encoding="utf-8")
    (workspace / ".dockerignore").write_text(
        "**/*.secret\nbuild/\n!build/keep.py\n",
        encoding="utf-8",
    )
    (workspace / ".eslintignore").write_text("*.lint_drop\n", encoding="utf-8")
    for rel_file in (
        "src/app.py",
        "src/drop.log",
        "src/drop.secret",
        "src/drop.lint_drop",
        "build/drop.py",
        "build/keep.py",
        "ignored_dir/hidden.py",
        "only_ignored/temp.log",
        "cycle_dir/keep.py",
    ):
        (workspace / rel_file).write_text("x = 1\n", encoding="utf-8")

    symlinks_ok = True
    try:
        (workspace / "cycle_dir" / "loop_back").symlink_to(
            workspace,
            target_is_directory=True,
        )
        (workspace / "empty_cycle" / "self_loop").symlink_to(
            workspace / "empty_cycle",
            target_is_directory=True,
        )
        (workspace / "links" / "broken.py").symlink_to(workspace / "missing_target.py")
    except OSError:
        symlinks_ok = False

    return workspace, symlinks_ok


def test_epic_383_combined_relative_root_symlinks_prune_and_ignores_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Rust/Python parity across relative roots, symlink cycles, --prune, and multi-ignore rules."""
    _workspace, symlinks_ok = _build_epic_383_workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    rel_root = Path("workspace")
    # 1. Default traversal (symlinks not followed): relative-root ignores + broken symlink emission
    file_cfg = TraversalConfig(
        root_paths=(rel_root,),
        respect_gitignore=True,
        ignore_types=("docker", "eslint"),
        follow_symlinks=False,
        prune_empty=True,
    )
    items = assert_traversal_parity(file_cfg, monkeypatch)
    rel_paths = {item.relative_path.as_posix() for item in items}
    expected_files = {"src/app.py", "build/keep.py", "cycle_dir/keep.py"}
    if symlinks_ok:
        expected_files.update(
            {"links/broken.py", "cycle_dir/loop_back", "empty_cycle/self_loop"},
        )
        broken_item = next(item for item in items if item.relative_path.as_posix() == "links/broken.py")
        assert broken_item.is_symlink is True
        assert broken_item.symlink_target is not None
        assert broken_item.symlink_target.endswith("missing_target.py")
        loop_item = next(item for item in items if item.relative_path.as_posix() == "cycle_dir/loop_back")
        assert loop_item.is_symlink is True

    assert rel_paths == expected_files
    # 2. Follow symlinks + dirs_only + --prune: symlink cycles terminate and empty/ignored dirs prune
    prune_cfg = TraversalConfig(
        root_paths=(rel_root,),
        respect_gitignore=True,
        ignore_types=("docker", "eslint"),
        follow_symlinks=True,
        dirs_only=True,
        prune_empty=True,
    )
    pruned_dirs = assert_traversal_parity(prune_cfg, monkeypatch)
    pruned_rel = {item.relative_path.as_posix() for item in pruned_dirs}
    assert {"src", "build", "cycle_dir"}.issubset(pruned_rel)
    assert "ignored_dir" not in pruned_rel
    assert "only_ignored" not in pruned_rel
    assert "empty_cycle" not in pruned_rel
    # 3. Missing path alongside valid relative root: identical on_error callbacks and CLI exit code 1
    missing_cfg = TraversalConfig(
        root_paths=(rel_root, Path("does_not_exist")),
        respect_gitignore=True,
        ignore_types=("docker", "eslint"),
    )
    mixed_items = assert_traversal_parity(missing_cfg, monkeypatch)
    assert any(item.relative_path.as_posix() == "src/app.py" for item in mixed_items)
    captured_errors: list[OSError] = []
    list(core.find_files(missing_cfg, on_error=captured_errors.append))
    assert len(captured_errors) == 1
    assert captured_errors[0].errno == errno.ENOENT
    runner = CliRunner()
    cli_result = runner.invoke(
        app,
        ["--ignore-type", "docker,eslint", "workspace", "does_not_exist"],
        env={},
    )
    assert cli_result.exit_code == 1
    assert "does_not_exist" in cli_result.stderr
