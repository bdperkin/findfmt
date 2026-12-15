"""Fixture tests for built-in gitignore-dialect ignore presets (#447)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.core import find_files
from findfmt.ignore_registry import (
    BUILTIN_IGNORE_SOURCES,
    NATIVE_IGNORE_SOURCES,
    clear_ignore_sources,
    get_ignore_source,
    has_python_only_ignore_sources,
    register_ignore_source,
    unregister_ignore_source,
)
from findfmt.ignore_sources import (
    CFIGNORE_SOURCE,
    ESLINTIGNORE_SOURCE,
    HELMIGNORE_SOURCE,
    NPMIGNORE_SOURCE,
    PRETTIERIGNORE_SOURCE,
    STYLELINTIGNORE_SOURCE,
    TERRAFORMIGNORE_SOURCE,
    IgnoreDialect,
    IgnoreSource,
)
from findfmt.models import TraversalConfig

if TYPE_CHECKING:
    from pathlib import Path

_ROOT_ONLY_PRESETS: tuple[tuple[str, str, IgnoreSource], ...] = (
    ("eslint", ".eslintignore", ESLINTIGNORE_SOURCE),
    ("prettier", ".prettierignore", PRETTIERIGNORE_SOURCE),
    ("stylelint", ".stylelintignore", STYLELINTIGNORE_SOURCE),
    ("helm", ".helmignore", HELMIGNORE_SOURCE),
    ("terraform", ".terraformignore", TERRAFORMIGNORE_SOURCE),
    ("cf", ".cfignore", CFIGNORE_SOURCE),
)


@pytest.fixture(autouse=True)
def _isolated_ignore_registry() -> object:
    """Keep custom ignore source registry clean between tests."""
    clear_ignore_sources()
    yield
    clear_ignore_sources()


def _rel_paths(root: Path, config: TraversalConfig) -> set[str]:
    """Run ``find_files`` and return POSIX paths relative to ``root``."""
    return {fi.path.relative_to(root).as_posix() for fi in find_files(config)}


def test_builtin_gitignore_dialect_preset_metadata_and_protection() -> None:
    """Built-in presets declare expected filenames, dialects, nesting, and immutability."""
    expected = {
        "eslint": (".eslintignore", False, ESLINTIGNORE_SOURCE),
        "prettier": (".prettierignore", False, PRETTIERIGNORE_SOURCE),
        "npm": (".npmignore", True, NPMIGNORE_SOURCE),
        "stylelint": (".stylelintignore", False, STYLELINTIGNORE_SOURCE),
        "helm": (".helmignore", False, HELMIGNORE_SOURCE),
        "terraform": (".terraformignore", False, TERRAFORMIGNORE_SOURCE),
        "cf": (".cfignore", False, CFIGNORE_SOURCE),
    }
    for name, (filename, nested, constant) in expected.items():
        source = get_ignore_source(name)
        assert source is constant
        assert BUILTIN_IGNORE_SOURCES[name] is constant
        assert source.name == name
        assert source.filename == filename
        assert source.dialect == IgnoreDialect.GITIGNORE.value
        assert source.nested is nested
        assert name in NATIVE_IGNORE_SOURCES
        assert has_python_only_ignore_sources((name,)) is False
        assert unregister_ignore_source(name) is False
        with pytest.raises(ValueError, match="Cannot override built-in ignore source"):
            register_ignore_source(IgnoreSource(name=name, filename=filename))


@pytest.mark.parametrize(("preset_name", "filename", "source"), _ROOT_ONLY_PRESETS)
def test_root_only_presets_fixture_rules_and_no_nesting(
    tmp_path: Path,
    preset_name: str,
    filename: str,
    source: IgnoreSource,
) -> None:
    """Root-only presets apply root rules and negations but ignore child ignore files."""
    assert source.nested is False
    (tmp_path / filename).write_text(
        "# Ignore build output and generated files\ndist/\n*.gen.js\n!keep.gen.js\n",
        encoding="utf-8",
    )
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "bundle.js").write_text("bundle\n", encoding="utf-8")
    (tmp_path / "app.js").write_text("console.log('ok');\n", encoding="utf-8")
    (tmp_path / "drop.gen.js").write_text("generated\n", encoding="utf-8")
    (tmp_path / "keep.gen.js").write_text("kept\n", encoding="utf-8")
    # Nested child ignore file must NOT be loaded for root-only tools.
    sub = tmp_path / "packages" / "web"
    sub.mkdir(parents=True)
    (sub / filename).write_text(
        "nested_only.js\n!drop_nested.gen.js\n",
        encoding="utf-8",
    )
    (sub / "nested_only.js").write_text("should remain visible\n", encoding="utf-8")
    (sub / "drop_nested.gen.js").write_text(
        "dropped by root *.gen.js\n",
        encoding="utf-8",
    )
    config = TraversalConfig(
        root_paths=(tmp_path,),
        respect_gitignore=False,
        ignore_types=(preset_name,),
    )
    found = _rel_paths(tmp_path, config)
    assert "app.js" in found
    assert "keep.gen.js" in found
    assert "packages/web/nested_only.js" in found
    assert "dist/bundle.js" not in found
    assert "drop.gen.js" not in found
    assert "packages/web/drop_nested.gen.js" not in found


def test_npm_preset_fixture_supports_nested_and_ancestor_npmignore(
    tmp_path: Path,
) -> None:
    """``npm`` preset cascades nested .npmignore files and discovers ancestor .npmignore up to .git."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".npmignore").write_text(
        "*.test.js\ncoverage/\n",
        encoding="utf-8",
    )
    (tmp_path / "index.js").write_text("export default 1;\n", encoding="utf-8")
    (tmp_path / "root.test.js").write_text("test\n", encoding="utf-8")
    (tmp_path / "coverage").mkdir()
    (tmp_path / "coverage" / "lcov.info").write_text("SF:a\n", encoding="utf-8")
    # Nested .npmignore adds a local exclusion AND negates a root .npmignore rule.
    pkg = tmp_path / "packages" / "core"
    pkg.mkdir(parents=True)
    (pkg / ".npmignore").write_text(
        "*.fixture.json\n!public.test.js\n",
        encoding="utf-8",
    )
    (pkg / "main.js").write_text("export const x = 1;\n", encoding="utf-8")
    (pkg / "sample.fixture.json").write_text("{}\n", encoding="utf-8")
    (pkg / "hidden.test.js").write_text("ignored by root\n", encoding="utf-8")
    (pkg / "public.test.js").write_text(
        "re-included by nested .npmignore\n",
        encoding="utf-8",
    )
    # Full repo traversal
    repo_found = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("npm",),
        ),
    )
    assert "index.js" in repo_found
    assert "packages/core/main.js" in repo_found
    assert "packages/core/public.test.js" in repo_found
    assert "root.test.js" not in repo_found
    assert "coverage/lcov.info" not in repo_found
    assert "packages/core/sample.fixture.json" not in repo_found
    assert "packages/core/hidden.test.js" not in repo_found
    # Subdirectory traversal inherits ancestor .npmignore up to .git root
    sub_found = _rel_paths(
        pkg,
        TraversalConfig(
            root_paths=(pkg,),
            respect_gitignore=False,
            ignore_types=("npm",),
        ),
    )
    assert "main.js" in sub_found
    assert "public.test.js" in sub_found
    assert "sample.fixture.json" not in sub_found
    assert "hidden.test.js" not in sub_found


def test_npmignore_and_gitignore_precedence_logical_or_vs_standalone(
    tmp_path: Path,
) -> None:
    """Default .gitignore + npm evaluates both (OR); --no-ignore --ignore-type npm runs standalone."""
    (tmp_path / ".gitignore").write_text("dist/\n*.gitonly\n", encoding="utf-8")
    # Negating dist/ in .npmignore does NOT override .gitignore when respect_gitignore=True.
    (tmp_path / ".npmignore").write_text("!dist/\n*.npmonly\n", encoding="utf-8")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "out.js").write_text("built\n", encoding="utf-8")
    (tmp_path / "src.js").write_text("source\n", encoding="utf-8")
    (tmp_path / "drop.gitonly").write_text("git\n", encoding="utf-8")
    (tmp_path / "drop.npmonly").write_text("npm\n", encoding="utf-8")
    combined = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=True,
            ignore_types=("npm",),
        ),
    )
    assert combined == {"src.js"}
    standalone = _rel_paths(
        tmp_path,
        TraversalConfig(
            root_paths=(tmp_path,),
            respect_gitignore=False,
            ignore_types=("npm",),
        ),
    )
    assert standalone == {"src.js", "dist/out.js", "drop.gitonly"}


def test_cli_ignore_type_combines_all_four_presets(tmp_path: Path) -> None:
    """CLI --ignore-type accepts all gitignore-dialect presets end-to-end."""
    (tmp_path / ".eslintignore").write_text("lint_drop.js\n", encoding="utf-8")
    (tmp_path / ".prettierignore").write_text("fmt_drop.md\n", encoding="utf-8")
    (tmp_path / ".npmignore").write_text("pkg_drop.tgz\n", encoding="utf-8")
    (tmp_path / ".stylelintignore").write_text("css_drop.css\n", encoding="utf-8")
    (tmp_path / ".helmignore").write_text("chart_drop.tgz\n", encoding="utf-8")
    (tmp_path / ".terraformignore").write_text("state_drop.tfstate\n", encoding="utf-8")
    (tmp_path / ".cfignore").write_text("cf_drop.tmp\n", encoding="utf-8")
    excluded_names = (
        "lint_drop.js",
        "fmt_drop.md",
        "pkg_drop.tgz",
        "css_drop.css",
        "chart_drop.tgz",
        "state_drop.tfstate",
        "cf_drop.tmp",
    )
    for name in ("keep.py", *excluded_names):
        (tmp_path / name).write_text("content\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "--no-config",
            "--no-ignore",
            "--ignore-type",
            "eslint,prettier",
            "--ignore-type",
            "npm,stylelint,helm,terraform,cf",
            str(tmp_path),
        ],
        env={},
    )
    assert result.exit_code == 0, result.stderr
    assert "keep.py" in result.stdout
    for excluded in excluded_names:
        assert excluded not in result.stdout
