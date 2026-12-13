"""Unit tests for gitignore precedence, whitespace syntax, and relative-root traversal."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pathspec
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.models import TraversalConfig
from findfmt.traversal import find_files, traverse_directory
from findfmt.traversal.ignore import is_path_ignored, load_spec_file

if TYPE_CHECKING:
    import pytest


def test_is_path_ignored_precedence_and_negation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    sub = repo / "sub"
    sub.mkdir(parents=True)

    repo_spec = pathspec.PathSpec.from_lines("gitignore", ["*.log", "__pycache__/"])
    sub_spec = pathspec.PathSpec.from_lines("gitignore", ["!important.log"])

    specs = ((repo, repo_spec), (sub, sub_spec))

    # Child negation overrides parent ignore
    assert not is_path_ignored(sub / "important.log", is_dir=False, specs=specs)

    # Parent rule matches non-negated file
    assert is_path_ignored(sub / "debug.log", is_dir=False, specs=specs)

    # Directory match with trailing slash
    assert is_path_ignored(sub / "__pycache__", is_dir=True, specs=specs)

    # Clean file not ignored
    assert not is_path_ignored(sub / "app.py", is_dir=False, specs=specs)

    # Path unrelated to base_dir
    unrelated = Path("/some/unrelated/file.log")
    assert not is_path_ignored(unrelated, is_dir=False, specs=specs)

    # Path exactly matching base_dir itself
    assert not is_path_ignored(sub, is_dir=True, specs=specs)


def test_cli_subdir_respects_ancestor_gitignore(
    sample_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = CliRunner()
    monkeypatch.chdir(sample_repo)

    res = runner.invoke(app, ["--no-summary", "src/nested/"])
    assert res.exit_code == 0
    stdout = res.stdout.replace("\\", "/")
    assert "nested.py" in stdout
    assert "ignored.nestedignore" not in stdout

    res_src = runner.invoke(app, ["--no-summary", "src/"])
    assert res_src.exit_code == 0
    stdout_src = res_src.stdout.replace("\\", "/")
    assert "app.py" in stdout_src
    assert "config.json" in stdout_src
    assert "ignored.nestedignore" not in stdout_src

    res_no_ign = runner.invoke(app, ["--no-summary", "--no-ignore", "src/nested/"])
    assert res_no_ign.exit_code == 0
    stdout_no_ign = res_no_ign.stdout.replace("\\", "/")
    assert "ignored.nestedignore" in stdout_no_ign


def test_traversal_nested_repo_and_submodule(tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    (outer / ".git").mkdir(parents=True)
    (outer / ".gitignore").write_text("*.outer_ignore\n", encoding="utf-8")

    sub = outer / "nested_repo"
    (sub / ".git" / "info").mkdir(parents=True)
    (sub / ".git" / "info" / "exclude").write_text("*.nested_exc\n", encoding="utf-8")
    (sub / ".gitignore").write_text("*.nested_ign\n", encoding="utf-8")

    (sub / "good.py").write_text("a = 1\n", encoding="utf-8")
    (sub / "bad.outer_ignore").write_text("x = 1\n", encoding="utf-8")
    (sub / "bad.nested_exc").write_text("y = 1\n", encoding="utf-8")
    (sub / "bad.nested_ign").write_text("z = 1\n", encoding="utf-8")

    config = TraversalConfig(root_paths=(outer,))
    results = list(find_files(config))
    names = [r.path.name for r in results]

    assert "good.py" in names
    assert "bad.outer_ignore" not in names
    assert "bad.nested_exc" not in names
    assert "bad.nested_ign" not in names


def test_gitignore_significant_whitespace(tmp_path: Path) -> None:
    """Verify gitignore parser preserves leading and escaped trailing whitespace."""
    spec_path = tmp_path / ".gitignore"
    spec_path.write_bytes(
        b" leading.txt\r\n"
        b"trailing\\ \r\n"
        b"trailing_multi\\   \r\n"
        b"unescaped   \r\n"
        b"# comment\r\n"
        b" # not a comment\r\n"
        b"\\#escaped_hash\r\n"
        b"   \r\n"
        b"crlf.txt\r\n"
        b"cr_only.txt\r",
    )
    spec = load_spec_file(spec_path)
    assert spec is not None

    # Leading space: matches ' leading.txt', but not 'leading.txt'
    assert spec.match_file(" leading.txt")
    assert not spec.match_file("leading.txt")

    # Escaped trailing space: matches 'trailing ', but not 'trailing'
    assert spec.match_file("trailing ")
    assert not spec.match_file("trailing")

    # Escaped space followed by unescaped spaces: matches 'trailing_multi '
    assert spec.match_file("trailing_multi ")
    assert not spec.match_file("trailing_multi")

    # Unescaped trailing space: matches 'unescaped', but not 'unescaped   '
    assert spec.match_file("unescaped")
    assert not spec.match_file("unescaped   ")

    # Indented line is not a comment, matches ' # not a comment'
    assert spec.match_file(" # not a comment")
    assert not spec.match_file("# not a comment")

    # Escaped hash matches '#escaped_hash'
    assert spec.match_file("#escaped_hash")

    # Carriage return variants match cleanly
    assert spec.match_file("crlf.txt")
    assert spec.match_file("cr_only.txt")

    # End-to-end traversal test with find_files
    (tmp_path / " leading.txt").write_text("1", encoding="utf-8")
    (tmp_path / "leading.txt").write_text("2", encoding="utf-8")
    (tmp_path / "trailing ").write_text("3", encoding="utf-8")
    (tmp_path / "trailing").write_text("4", encoding="utf-8")

    config = TraversalConfig(root_paths=(tmp_path,))
    results = [r.path.name for r in find_files(config)]
    assert "leading.txt" in results
    assert " leading.txt" not in results
    assert "trailing" in results
    assert "trailing " not in results


def test_relative_root_honours_gitignore(
    sample_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify traverse_directory(Path('.'), cfg) matches absolute root and excludes ignored."""
    monkeypatch.chdir(sample_repo)
    cfg = TraversalConfig()

    rel_paths = [f.relative_path for f in traverse_directory(Path(), cfg)]
    abs_paths = [f.relative_path for f in traverse_directory(sample_repo, cfg)]

    assert rel_paths == abs_paths
    assert len(rel_paths) > 0
    names = {p.name for p in rel_paths}
    assert "app.py" in names
    assert "debug.log" not in names
    assert "output.bin" not in names
    assert "ignored.nestedignore" not in names
    assert "test.gitexcluded" not in names


def test_relative_subdir_root_honours_ancestor_gitignore(
    sample_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify traverse_directory(Path('sub'), cfg) applies parent and nested .gitignore rules."""
    (sample_repo / "src" / "sub.log").write_text("ignored by root .gitignore\n", encoding="utf-8")
    monkeypatch.chdir(sample_repo)
    cfg = TraversalConfig()

    rel_paths = [f.relative_path for f in traverse_directory(Path("src"), cfg)]
    abs_paths = [f.relative_path for f in traverse_directory(sample_repo / "src", cfg)]

    assert rel_paths == abs_paths
    names = {p.name for p in rel_paths}
    assert names == {"app.py", "config.json", "nested.py"}
    assert "sub.log" not in names
    assert "ignored.nestedignore" not in names
