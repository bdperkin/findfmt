"""Docker .dockerignore parity and branch-coverage tests (#446)."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.core import find_files
from findfmt.ignore_registry import (
    BUILTIN_IGNORE_SOURCES,
    NATIVE_IGNORE_SOURCES,
    get_ignore_source,
    has_python_only_ignore_sources,
    register_ignore_source,
    unregister_ignore_source,
)
from findfmt.ignore_sources import DOCKERIGNORE_SOURCE, IgnoreDialect, IgnoreSource
from findfmt.models import TraversalConfig
from findfmt.traversal._dockerignore import (
    compile_dockerignore_lines,
    load_dockerignore_file,
)
from findfmt.traversal._glob_nfa import (
    _compile_segment_exact,
    _parse_char_class,
    _read_class_char,
)
from findfmt.traversal._ignore_loader import load_source_spec


def _rel_paths(root: Path, config: TraversalConfig) -> set[str]:
    """Run ``find_files`` and return POSIX paths relative to ``root``."""
    return {fi.path.relative_to(root).as_posix() for fi in find_files(config)}


def test_docker_preset_registration_and_metadata() -> None:
    """Built-in ``docker`` preset uses root-only ``dockerignore`` dialect and is protected."""
    source = get_ignore_source("docker")
    assert source is DOCKERIGNORE_SOURCE
    assert BUILTIN_IGNORE_SOURCES["docker"] is DOCKERIGNORE_SOURCE
    assert source.name == "docker"
    assert source.filename == ".dockerignore"
    assert source.dialect == IgnoreDialect.DOCKERIGNORE.value
    assert source.nested is False
    assert "docker" in NATIVE_IGNORE_SOURCES
    assert has_python_only_ignore_sources(("docker",)) is False
    assert unregister_ignore_source("docker") is False
    with pytest.raises(ValueError, match="Cannot override built-in ignore source"):
        register_ignore_source(IgnoreSource(name="docker", filename=".dockerignore"))


def test_dockerignore_go_filepath_match_syntax_and_edges() -> None:
    """Verify Go filepath.Match wildcards, char classes, escapes, BOM, comments, and invalid patterns."""
    matcher = compile_dockerignore_lines(
        [
            "\ufeff# Top-level comment with BOM\n",
            "   \n",
            "!\n",
            "/\n",
            ".\n",
            "./\n",
            "temp?\n",
            "file[0-9].txt\n",
            "not[^a-c].log\n",
            r"esc\[\]\-^\*.txt" + "\n",
            "class[a\\-z\\]].dat\n",
            "bad[unclosed\n",
            "bad[]empty\n",
            "bad[^]empty\n",
            "bad[z-a]range\n",
            "bad[a-]openrange\n",
            "bad[a-\\]dangling\n",
            "bad[a\\\n",
            "trailing\\\n",
            "  #indented-hash.txt  \n",
            "foo**bar\n",
        ],
    )
    assert matcher is not None
    assert matcher.check_path("", is_dir=False) is None
    assert matcher.check_path("/", is_dir=True) is None

    # ? matches single non-slash char at root only
    assert matcher.check_path("temp1", is_dir=False) is True
    assert matcher.check_path("temp12", is_dir=False) is None
    assert matcher.check_path("sub/temp1", is_dir=False) is None

    # Character ranges and negated classes (never matching '/')
    assert matcher.check_path("file5.txt", is_dir=False) is True
    assert matcher.check_path("filea.txt", is_dir=False) is None
    assert matcher.check_path("notd.log", is_dir=False) is True
    assert matcher.check_path("nota.log", is_dir=False) is None
    assert matcher.check_path("not/.log", is_dir=False) is None

    # Escaped regex/class metacharacters
    assert matcher.check_path("esc[]-^*.txt", is_dir=False) is True
    assert matcher.check_path("class-.dat", is_dir=False) is True
    assert matcher.check_path("class].dat", is_dir=False) is True

    # Leading whitespace before '#' is NOT a comment in Docker .dockerignore
    assert matcher.check_path("#indented-hash.txt", is_dir=False) is True

    # Embedded ** crosses path separators
    assert matcher.check_path("foo/mid/bar", is_dir=False) is True

    # Direct low-level edge guards
    assert _read_class_char("a", 1) is None
    assert _read_class_char("a]", 1) is None
    assert _read_class_char("a\\", 1) is None
    assert _parse_char_class("[a-\\]", 0) is None
    assert _compile_segment_exact("abc\\") is None

    # Leading ** inside segment and ** inside [...] char class
    edge_matcher = compile_dockerignore_lines(["*", "!**tail/keep.txt", "![a**b]/keep.txt"])
    assert edge_matcher is not None
    assert edge_matcher.check_path("anytail", is_dir=True) is False
    assert edge_matcher.check_path("a", is_dir=True) is False

    # Escaped-star followed by wildcard before / falls back cleanly when prefix fails to compile
    esc_star_matcher = compile_dockerignore_lines([r"a\**/file.txt"])
    assert esc_star_matcher is not None
    assert esc_star_matcher.check_path("a*x/file.txt", is_dir=False) is True
    assert esc_star_matcher.check_path("ax/file.txt", is_dir=False) is None

    # Comment-only / empty inputs return None
    assert compile_dockerignore_lines(["# comment only\n", "  \n"]) is None


def test_dockerignore_doublestar_and_root_anchoring_parity() -> None:
    """Verify Docker ** patterns, consecutive **, leading/trailing /, and no implicit subdir match."""
    matcher = compile_dockerignore_lines(
        [
            "*.log",
            "/root_only.txt",
            "dir_or_file/",
            "**/*.go",
            "a/**/b",
            "deep/**/**/target.txt",
            "inside/**",
        ],
    )
    assert matcher is not None

    # Root-anchored *.log does NOT match in subdirectories (unlike .gitignore)
    assert matcher.check_path("app.log", is_dir=False) is True
    assert matcher.check_path("sub/app.log", is_dir=False) is None

    # Leading '/' is stripped; still root-anchored
    assert matcher.check_path("root_only.txt", is_dir=False) is True
    assert matcher.check_path("sub/root_only.txt", is_dir=False) is None

    # Trailing '/' stripped: matches BOTH regular file and directory + its children
    assert matcher.check_path("dir_or_file", is_dir=False) is True
    assert matcher.check_path("dir_or_file", is_dir=True) is True
    assert matcher.check_path("dir_or_file/child.txt", is_dir=False) is True

    # Leading **/ matches 0, 1, or more directories
    assert matcher.check_path("main.go", is_dir=False) is True
    assert matcher.check_path("pkg/main.go", is_dir=False) is True
    assert matcher.check_path("a/b/c/main.go", is_dir=False) is True

    # Middle /**/ matches 0, 1, or more directories
    assert matcher.check_path("a/b", is_dir=False) is True
    assert matcher.check_path("a/x/b", is_dir=False) is True
    assert matcher.check_path("a/x/y/b", is_dir=False) is True
    assert matcher.check_path("ab", is_dir=False) is None

    # Consecutive /**/**/ collapses cleanly
    assert matcher.check_path("deep/target.txt", is_dir=False) is True
    assert matcher.check_path("deep/x/y/target.txt", is_dir=False) is True

    # Trailing /** matches contents inside 'inside/' but not 'inside' itself
    assert matcher.check_path("inside", is_dir=True) is None
    assert matcher.check_path("inside/file.txt", is_dir=False) is True
    assert matcher.check_path("inside/sub/file.txt", is_dir=False) is True
    assert matcher.check_path("inside/a\nb.txt", is_dir=False) is True

    # Embedded '**/': zero-directory matching after literal prefix (Moby parity)
    embedded = compile_dockerignore_lines(["a**/*.txt", "b***c", "a[x**]/file.txt", r"a\**/file.txt"])
    assert embedded is not None
    assert embedded.check_path("a_file.txt", is_dir=False) is True
    assert embedded.check_path("a/file.txt", is_dir=False) is True
    assert embedded.check_path("a/sub/file.txt", is_dir=False) is True
    assert embedded.check_path("ab/file.txt", is_dir=False) is True
    assert embedded.check_path("b/file.txt", is_dir=False) is None
    assert embedded.check_path("b/x/c", is_dir=False) is True
    assert embedded.check_path("ax/file.txt", is_dir=False) is True
    assert embedded.check_path("a*foo/file.txt", is_dir=False) is True
    assert embedded.check_path("a_file2.txt", is_dir=False) is True

    # Strict end-of-string anchor (\Z) rejects trailing newline; standalone ** matches embedded \n
    strict_literal = compile_dockerignore_lines(["foo"])
    assert strict_literal is not None
    assert strict_literal.check_path("foo", is_dir=False) is True
    assert strict_literal.check_path("foo\n", is_dir=False) is None

    match_all = compile_dockerignore_lines(["**"])
    assert match_all is not None
    assert match_all.check_path("a\nb", is_dir=False) is True
    assert match_all.check_path("dir/a\nb", is_dir=False) is True

    # Linear-time matching prevents combinatorial backtracking on adversarial wildcards
    adv_star = compile_dockerignore_lines(["*a" * 20 + "b", "a" + "/**/b" * 15 + "/c"])
    assert adv_star is not None
    t0 = time.monotonic()
    assert adv_star.check_path("a" * 200, is_dir=False) is None
    assert adv_star.check_path("a/" + "b/" * 100 + "d", is_dir=False) is None
    assert (time.monotonic() - t0) < 0.5
    assert adv_star.check_path("a" * 20 + "b", is_dir=False) is True
    assert adv_star.check_path("a" + "/b" * 15 + "/c", is_dir=False) is True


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


def test_dockerignore_traversal_reinclude_and_root_only_no_nesting(tmp_path: Path) -> None:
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

    with patch.object(Path, "open", side_effect=OSError("permission denied")):
        assert load_dockerignore_file(dockerignore) is None

    (tmp_path / "root.log").write_text("drop\n", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.log").write_text("keep because *.log is root-anchored\n", encoding="utf-8")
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
