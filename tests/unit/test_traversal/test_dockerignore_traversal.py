"""Docker .dockerignore negation, directory pruning, traversal, and CLI integration tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.core import find_files
from findfmt.ignore_sources import DOCKERIGNORE_SOURCE
from findfmt.models import TraversalConfig
from findfmt.traversal._dockerignore import (
    compile_dockerignore_lines,
    load_dockerignore_file,
)
from findfmt.traversal._ignore_loader import load_source_spec


def _rel_paths(root: Path, config: TraversalConfig) -> set[str]:
    """Run ``find_files`` and return POSIX paths relative to ``root``."""
    return {fi.path.relative_to(root).as_posix() for fi in find_files(config)}


def test_dockerignore_negation_order_and_directory_pruning_rules() -> None:
    """Verify Docker last-match-wins ordering and descendant-negation directory pruning."""
    # Example from Docker documentation: *.md, !README*.md, README-secret.md
    doc_matcher = compile_dockerignore_lines(
        [
            "*.md",
            "!README*.md",
            "README-secret.md",
        ],
    )
    assert doc_matcher is not None
    assert doc_matcher.check_path("NOTES.md", is_dir=False) is True
    assert doc_matcher.check_path("README.md", is_dir=False) is False
    assert doc_matcher.check_path("README-ok.md", is_dir=False) is False
    assert doc_matcher.check_path("README-secret.md", is_dir=False) is True
    assert doc_matcher.check_path("docs/NOTES.md", is_dir=False) is None
    # Standalone '**' with scoped descendant negation + re-exclusion
    scoped = compile_dockerignore_lines(
        [
            "**",
            "!src/app.py",
            "!pkg/**/keep.txt",
            "!foo**bar/baz.txt",
            "re_excluded",
            "!re_excluded/sub/file.txt",
            "re_excluded",
        ],
    )
    assert scoped is not None
    # 'src' has later negation '!src/app.py' -> do NOT prune 'src'
    assert scoped.check_path("src", is_dir=True) is False
    # 'src/nested' is deeper than '!src/app.py' (len 2 == len 2) -> prune 'src/nested'
    assert scoped.check_path("src/nested", is_dir=True) is True
    # 'other' has no later matching negation -> prune 'other'
    assert scoped.check_path("other", is_dir=True) is True
    # 'pkg' and 'pkg/deep/dir' match '!pkg/**/keep.txt' -> do NOT prune
    assert scoped.check_path("pkg", is_dir=True) is False
    assert scoped.check_path("pkg/deep/dir", is_dir=True) is False
    # Embedded ** in negation prefix '!foo**bar/baz.txt' keeps matching dirs open
    assert scoped.check_path("foo123bar", is_dir=True) is False
    # 're_excluded' was re-excluded AFTER '!re_excluded/sub/file.txt' -> PRUNE!
    assert scoped.check_path("re_excluded", is_dir=True) is True


def test_dockerignore_traversal_reinclude_and_root_only_no_nesting(
    tmp_path: Path,
) -> None:
    """End-to-end traversal: * + !src/app.py works, and child .dockerignore files are ignored."""
    (tmp_path / ".dockerignore").write_text(
        "# Deny everything except README.md, src/app.py, and nested keep.txt\n"
        "*\n"
        "!README.md\n"
        "!src/app.py\n"
        "!a/**/keep.txt\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# readme\n", encoding="utf-8")
    (tmp_path / "drop.txt").write_text("drop\n", encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    (src / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (src / "secret.py").write_text("SECRET=1\n", encoding="utf-8")
    # Nested .dockerignore MUST NOT be loaded (root-only semantics)
    (src / ".dockerignore").write_text("app.py\n", encoding="utf-8")
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "keep.txt").write_text("keep\n", encoding="utf-8")
    (deep / "drop.txt").write_text("drop\n", encoding="utf-8")
    ignored_dir = tmp_path / "node_modules"
    ignored_dir.mkdir()
    (ignored_dir / "pkg.js").write_text("module.exports = {};\n", encoding="utf-8")
    found = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("docker",),
        ),
    )
    assert found == {"README.md", "src/app.py", "a/b/c/keep.txt"}


def test_dockerignore_child_not_applied_below_root(tmp_path: Path) -> None:
    """A .dockerignore placed only in a subdirectory is never loaded during root traversal."""
    sub = tmp_path / "service"
    sub.mkdir()
    (sub / ".dockerignore").write_text("*.secret\n", encoding="utf-8")
    (sub / "app.py").write_text("x = 1\n", encoding="utf-8")
    (sub / "creds.secret").write_text("token\n", encoding="utf-8")
    found = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("docker",),
        ),
    )
    assert found == {"service/app.py", "service/creds.secret"}


def test_load_dockerignore_file_edge_cases_and_cli_integration(tmp_path: Path) -> None:
    """Verify load_dockerignore_file missing/OSError handling and CLI --ignore-type docker."""
    assert load_dockerignore_file(tmp_path / "missing") is None
    dockerignore = tmp_path / ".dockerignore"
    dockerignore.write_text("*.log\n/build/\n!build/keep.txt\n", encoding="utf-8")
    # Verify load_source_spec dispatches dialect="dockerignore" when loader=None
    via_source = load_source_spec(DOCKERIGNORE_SOURCE, tmp_path)
    assert via_source is not None
    assert via_source.check_path("build.log", is_dir=False) is True
    assert via_source.check_path("sub/build.log", is_dir=False) is None
    with patch("os.open", side_effect=OSError("permission denied")):
        assert load_dockerignore_file(dockerignore) is None

    (tmp_path / "root.log").write_text("drop\n", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.log").write_text(
        "keep because *.log is root-anchored\n",
        encoding="utf-8",
    )
    build = tmp_path / "build"
    build.mkdir()
    (build / "drop.o").write_text("drop\n", encoding="utf-8")
    (build / "keep.txt").write_text("keep\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["--no-config", "--no-ignore", "--ignore-type", "docker", str(tmp_path)],
        env={},
    )
    assert res.exit_code == 0, res.stderr
    assert "root.log" not in res.stdout
    assert "drop.o" not in res.stdout
    assert "nested.log" in res.stdout
    assert "keep.txt" in res.stdout
