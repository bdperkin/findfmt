"""Docker .dockerignore parity and branch-coverage tests (#446)."""

from __future__ import annotations

import time

import pytest

from findfmt.ignore_registry import (
    BUILTIN_IGNORE_SOURCES,
    NATIVE_IGNORE_SOURCES,
    get_ignore_source,
    has_python_only_ignore_sources,
    register_ignore_source,
    unregister_ignore_source,
)
from findfmt.ignore_sources import DOCKERIGNORE_SOURCE, IgnoreDialect, IgnoreSource
from findfmt.traversal._dockerignore import compile_dockerignore_lines
from findfmt.traversal._glob_nfa import (
    _compile_segment_exact,
    _parse_char_class,
    _read_class_char,
)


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
    edge_matcher = compile_dockerignore_lines(
        ["*", "!**tail/keep.txt", "![a**b]/keep.txt"],
    )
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
    embedded = compile_dockerignore_lines(
        ["a**/*.txt", "b***c", "a[x**]/file.txt", r"a\**/file.txt"],
    )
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
