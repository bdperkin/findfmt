"""Unit and traversal tests for npm ``package.json`` ``files`` allowlist semantics (#111)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from findfmt.core import find_files
from findfmt.models import TraversalConfig
from findfmt.traversal._npm_files import (
    compile_package_json_files,
    load_package_json_files_spec,
)

if TYPE_CHECKING:
    from pathlib import Path


def _rel_paths(root: Path, config: TraversalConfig) -> set[str]:
    """Run ``find_files`` and return POSIX paths relative to ``root``."""
    return {fi.path.relative_to(root).as_posix() for fi in find_files(config)}


def test_compile_package_json_files_mandatory_main_negation_and_descendants() -> None:
    """Verify mandatory root files, main/bin + ancestors, braces, root '.', and ! exclusions."""
    matcher = compile_package_json_files(
        [
            "{dist,extra}/",
            "!dist/*.map",
            "src/{index,{alt,aux}}.js",
            "{single}.js",
            "unclosed{.js",
            r"\{lit,ok\}.txt",
            r"{a\,b,c}.txt",
            "{1,2}{3,4}{5,6}{7,8}{9,0}{a,b}{c,d}",
            "   ",
            "!",
            "[z-a]",
            42,
            None,
            "./lib/sub/mod.js",
            "priv/",
            "!priv/secret/",
            "priv/secret/ok.js",
        ],
        main="./entry/sub/start.js",
        bin_field={"cli": "./bin/sub/run.js", "bad": 99},
    )
    assert matcher.check_path("", is_dir=True) is None
    assert matcher.check_path("/", is_dir=True) is None
    for mandatory in (
        "package.json",
        "README",
        "readme.md",
        "LICENSE",
        "LICENCE",
        "license.txt",
        "Licence.MIT",
    ):
        assert matcher.check_path(mandatory, is_dir=False) is False
    # Nested README is not auto-included; directory named README is not auto-included
    assert matcher.check_path("other/README.md", is_dir=False) is True
    assert matcher.check_path("README", is_dir=True) is True
    # Main and bin entries plus their ancestor directories are always included
    assert matcher.check_path("entry", is_dir=True) is False
    assert matcher.check_path("entry/sub", is_dir=True) is False
    assert matcher.check_path("entry/sub/start.js", is_dir=False) is False
    assert matcher.check_path("entry/sub/other.js", is_dir=False) is True
    assert matcher.check_path("bin", is_dir=True) is False
    assert matcher.check_path("bin/sub", is_dir=True) is False
    assert matcher.check_path("bin/sub/run.js", is_dir=False) is False
    assert matcher.check_path("bin/sub/other.js", is_dir=False) is True
    # Allowlist, brace expansion, negations, and descendant-aware directory pruning
    assert matcher.check_path("dist", is_dir=True) is False
    assert matcher.check_path("dist/bundle.js", is_dir=False) is False
    assert matcher.check_path("dist/bundle.js.map", is_dir=False) is True
    assert matcher.check_path("extra/mod.js", is_dir=False) is False
    assert matcher.check_path("src", is_dir=True) is False
    assert matcher.check_path("src/index.js", is_dir=False) is False
    assert matcher.check_path("src/aux.js", is_dir=False) is False
    assert matcher.check_path("src/other.js", is_dir=False) is True
    assert matcher.check_path("{single}.js", is_dir=False) is False
    assert matcher.check_path("unclosed{.js", is_dir=False) is False
    assert matcher.check_path("{lit,ok}.txt", is_dir=False) is False
    assert matcher.check_path("a,b.txt", is_dir=False) is False
    assert matcher.check_path("c.txt", is_dir=False) is False
    assert matcher.check_path("lib", is_dir=True) is False
    assert matcher.check_path("lib/sub", is_dir=True) is False
    assert matcher.check_path("priv/secret", is_dir=True) is False
    assert matcher.check_path("priv/secret/ok.js", is_dir=False) is False
    assert matcher.check_path("priv/secret/drop.js", is_dir=False) is True
    assert matcher.check_path("docs", is_dir=True) is True


def test_compile_package_json_files_empty_root_dot_and_invalid_main() -> None:
    """Empty files keeps only mandatory files; '.' includes all; string bin works."""
    empty_matcher = compile_package_json_files(
        [],
        main="../escape.js",
        bin_field="./cli/app.js",
    )
    assert empty_matcher.always_paths == frozenset({"cli/app.js"})
    assert empty_matcher.check_path("package.json", is_dir=False) is False
    assert empty_matcher.check_path("cli/app.js", is_dir=False) is False
    assert empty_matcher.check_path("index.js", is_dir=False) is True
    root_dot = compile_package_json_files([".", "!secret.txt"])
    assert root_dot.check_path("any/nested/file.js", is_dir=False) is False
    assert root_dot.check_path("secret.txt", is_dir=False) is True
    dotdot_matcher = compile_package_json_files(["dist/"], main="..")
    assert dotdot_matcher.always_paths == frozenset()
    non_str_main = compile_package_json_files(["dist/"], main=123, bin_field=456)
    assert non_str_main.always_paths == frozenset()


def test_load_package_json_files_spec_edge_cases(tmp_path: Path) -> None:
    """Missing, directory, non-UTF-8, malformed, non-dict, or missing-files package.json returns None."""
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path = tmp_path / "package.json"
    pkg_path.mkdir()
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.rmdir()
    pkg_path.write_bytes(b"\xff\xfe")
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.write_text("{bad json", encoding="utf-8")
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.write_text("[]", encoding="utf-8")
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.write_text('{"name": "no-files"}', encoding="utf-8")
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.write_text('{"files": "not-a-list"}', encoding="utf-8")
    assert load_package_json_files_spec(tmp_path) is None
    pkg_path.write_text(
        json.dumps({"files": ["dist/"], "main": "index.js"}),
        encoding="utf-8",
    )
    loaded = load_package_json_files_spec(tmp_path)
    assert loaded is not None
    assert loaded.check_path("dist/a.js", is_dir=False) is False
    assert loaded.check_path("index.js", is_dir=False) is False
    assert loaded.check_path("src/a.js", is_dir=False) is True


def test_npm_preset_root_files_precedence_nested_npmignore_and_child_package_json(
    tmp_path: Path,
) -> None:
    """Root package.json files supersedes root .npmignore, keeps nested .npmignore, ignores child pkg."""
    (tmp_path / "dist").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "lib").mkdir()
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "root",
                "files": ["{dist,lib}/"],
                "main": "src/entry.js",
                "bin": {"tool": "bin/cli.js"},
            },
        ),
        encoding="utf-8",
    )
    # Root .npmignore must NOT override root package.json "files" (per npm-packlist)
    (tmp_path / ".npmignore").write_text("dist/\nlib/\n", encoding="utf-8")
    # Nested .npmignore inside dist/ STILL excludes files inside dist/
    (tmp_path / "dist" / ".npmignore").write_text("*.map\n", encoding="utf-8")
    # Ordinary nested lib/package.json must NOT act as a second files allowlist
    (tmp_path / "lib" / "package.json").write_text(
        json.dumps({"files": []}),
        encoding="utf-8",
    )
    for rel in (
        "README.md",
        "LICENSE",
        "dist/app.js",
        "dist/app.js.map",
        "lib/index.js",
        "src/entry.js",
        "src/private.js",
        "bin/cli.js",
        "notes.txt",
    ):
        (tmp_path / rel).write_text("content\n", encoding="utf-8")

    found = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("npm",),
        ),
    )
    assert found == {
        "package.json",
        "README.md",
        "LICENSE",
        "dist/app.js",
        "lib/package.json",
        "lib/index.js",
        "src/entry.js",
        "bin/cli.js",
    }
