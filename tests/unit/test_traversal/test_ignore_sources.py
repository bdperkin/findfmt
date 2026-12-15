"""Unit tests for IgnoreSource contract, matcher adapters, and registry (#444)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pathspec
import pytest

import findfmt
from findfmt.exceptions import FindFmtError, UnsupportedIgnoreSourceError
from findfmt.ignore_registry import (
    BUILTIN_IGNORE_SOURCES,
    NATIVE_IGNORE_SOURCES,
    clear_ignore_sources,
    get_available_ignore_source_names,
    get_ignore_source,
    get_registered_ignore_sources,
    has_python_only_ignore_sources,
    normalize_ignore_files,
    normalize_ignore_types,
    register_ignore_source,
    resolve_configured_ignore_sources,
    unregister_ignore_source,
)
from findfmt.ignore_sources import (
    GITIGNORE_SOURCE,
    IgnoreDialect,
    IgnoreMatcher,
    IgnoreSource,
    PathSpecMatcher,
    _ScopedIgnoreMatcher,
    evaluate_ignore_spec,
    get_spec_source_name,
    wrap_source_matcher,
)


@pytest.fixture(autouse=True)
def _isolated_ignore_registry() -> object:
    """Keep custom ignore source registry isolated across tests."""
    clear_ignore_sources()
    yield
    clear_ignore_sources()


class _SuffixMatcher:
    """Simple custom IgnoreMatcher ignoring a suffix with an optional negation prefix."""

    def __init__(self, suffix: str, *, keep_prefix: str | None = None) -> None:
        self._suffix = suffix
        self._keep_prefix = keep_prefix

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        if is_dir:
            return None

        name = rel_path.rsplit("/", 1)[-1]
        if self._keep_prefix is not None and name.startswith(self._keep_prefix):
            return False

        if name.endswith(self._suffix):
            return True

        return None


def test_ignore_source_validation_and_normalization() -> None:
    """Verify IgnoreSource normalizes valid fields and rejects invalid values."""
    src = IgnoreSource(
        name=" Custom ",
        filename=" .customignore ",
        dialect=" GITIGNORE ",
        nested=False,
    )
    assert src.name == "custom"
    assert src.filename == ".customignore"
    assert src.dialect == IgnoreDialect.GITIGNORE.value
    assert src.nested is False
    assert src.loader is None
    for bad_name in ("", "   ", "a,b"):
        with pytest.raises(ValueError, match="Invalid ignore source name"):
            IgnoreSource(name=bad_name, filename=".customignore")

    for bad_filename in ("", "   ", "sub/.ignore", "sub\\.ignore", ".", ".."):
        with pytest.raises(ValueError, match="Invalid ignore source filename"):
            IgnoreSource(name="custom", filename=bad_filename)

    for bad_dialect in ("", "   "):
        with pytest.raises(ValueError, match="Invalid ignore source dialect"):
            IgnoreSource(name="custom", filename=".customignore", dialect=bad_dialect)

    bad_loader: Any = "not-callable"
    with pytest.raises(TypeError, match="callable or None"):
        IgnoreSource(name="custom", filename=".customignore", loader=bad_loader)


def test_pathspec_matcher_and_spec_evaluation() -> None:
    """Verify PathSpecMatcher, _ScopedIgnoreMatcher, wrapping, and evaluation helpers."""
    raw_spec = pathspec.PathSpec.from_lines(
        "gitignore",
        ["*.log", "!keep.log", "build/"],
    )
    matcher = PathSpecMatcher(spec=raw_spec, source_name="gitignore")
    assert isinstance(matcher, IgnoreMatcher)
    assert matcher.check_path("app.log", is_dir=False) is True
    assert matcher.check_path("keep.log", is_dir=False) is False
    assert matcher.check_path("app.py", is_dir=False) is None
    assert matcher.check_path("build", is_dir=True) is True
    assert matcher.match_file("app.log") is True
    assert matcher.check_file("keep.log").include is False
    # wrap_source_matcher preserves matching tags and re-tags mismatched ones
    assert wrap_source_matcher(matcher, "gitignore") is matcher
    retagged = wrap_source_matcher(matcher, "eslint")
    assert isinstance(retagged, PathSpecMatcher)
    assert retagged.source_name == "eslint"
    custom = _SuffixMatcher(".tmp", keep_prefix="keep_")
    scoped = wrap_source_matcher(custom, "custom")
    assert isinstance(scoped, _ScopedIgnoreMatcher)
    assert scoped.source_name == "custom"
    assert wrap_source_matcher(scoped, "custom") is scoped
    re_scoped = wrap_source_matcher(scoped, "other")
    assert isinstance(re_scoped, _ScopedIgnoreMatcher)
    assert re_scoped.source_name == "other"
    assert get_spec_source_name(retagged) == "eslint"
    assert get_spec_source_name(scoped) == "custom"
    assert get_spec_source_name(raw_spec) == "gitignore"
    # evaluate_ignore_spec works for PathSpecMatcher, _ScopedIgnoreMatcher, raw custom, and raw PathSpec
    assert evaluate_ignore_spec(matcher, "app.log", is_dir=False) is True
    assert evaluate_ignore_spec(scoped, "a.tmp", is_dir=False) is True
    assert evaluate_ignore_spec(scoped, "keep_a.tmp", is_dir=False) is False
    assert evaluate_ignore_spec(scoped, "dir", is_dir=True) is None
    assert evaluate_ignore_spec(custom, "a.tmp", is_dir=False) is True
    assert evaluate_ignore_spec(raw_spec, "app.log", is_dir=False) is True
    assert evaluate_ignore_spec(raw_spec, "keep.log", is_dir=False) is False
    assert evaluate_ignore_spec(raw_spec, "app.py", is_dir=False) is None
    assert evaluate_ignore_spec(raw_spec, "build", is_dir=True) is True


def test_registry_lifecycle_and_root_exports() -> None:
    """Verify registration, overwrite, unregistration, lookup, clear, and root re-exports."""
    assert findfmt.IgnoreSource is IgnoreSource
    assert findfmt.IgnoreDialect is IgnoreDialect
    assert findfmt.IgnoreMatcher is IgnoreMatcher
    assert findfmt.register_ignore_source is register_ignore_source
    assert findfmt.unregister_ignore_source is unregister_ignore_source
    assert findfmt.clear_ignore_sources is clear_ignore_sources
    assert findfmt.get_ignore_source is get_ignore_source
    assert findfmt.get_registered_ignore_sources is get_registered_ignore_sources
    assert findfmt.normalize_ignore_types is normalize_ignore_types
    assert "gitignore" in BUILTIN_IGNORE_SOURCES
    assert "gitignore" in NATIVE_IGNORE_SOURCES
    assert get_ignore_source("GITIGNORE") is GITIGNORE_SOURCE
    assert get_ignore_source("missing") is None
    assert get_available_ignore_source_names() == (
        "cf",
        "docker",
        "eslint",
        "gitignore",
        "helm",
        "npm",
        "prettier",
        "stylelint",
        "terraform",
    )
    assert get_registered_ignore_sources() == dict(BUILTIN_IGNORE_SOURCES)
    # Non-IgnoreSource rejected
    bad_source: Any = "not-a-source"
    with pytest.raises(TypeError, match="IgnoreSource instance"):
        register_ignore_source(bad_source)
    # Built-in cannot be overridden or unregistered
    with pytest.raises(ValueError, match="Cannot override built-in ignore source"):
        register_ignore_source(IgnoreSource(name="gitignore", filename=".gitignore"))

    assert unregister_ignore_source("gitignore") is False
    # Custom registration, duplicate rejection, replace=True, lookup, unregister, clear
    first = IgnoreSource(name="lint", filename=".lintignore", nested=True)
    assert register_ignore_source(first) == "lint"
    assert get_ignore_source(" LINT ") is first
    assert get_available_ignore_source_names() == (
        "cf",
        "docker",
        "eslint",
        "gitignore",
        "helm",
        "lint",
        "npm",
        "prettier",
        "stylelint",
        "terraform",
    )
    assert get_registered_ignore_sources() == {**BUILTIN_IGNORE_SOURCES, "lint": first}
    with pytest.raises(ValueError, match="already registered"):
        register_ignore_source(IgnoreSource(name="lint", filename=".lintignore2"))

    replacement = IgnoreSource(name="lint", filename=".lintignore2", nested=False)
    assert register_ignore_source(replacement, replace=True) == "lint"
    assert get_ignore_source("lint") is replacement
    assert unregister_ignore_source("LINT") is True
    assert unregister_ignore_source("lint") is False
    assert get_ignore_source("lint") is None
    register_ignore_source(first)
    clear_ignore_sources()
    assert get_ignore_source("lint") is None
    assert get_ignore_source("gitignore") is GITIGNORE_SOURCE


def test_normalization_resolution_and_python_fallback_predicate() -> None:
    """Verify normalize_ignore_types, normalize_ignore_files, resolution, and native check."""
    custom = IgnoreSource(name="custom", filename=".customignore", nested=False)
    register_ignore_source(custom)
    assert normalize_ignore_types(None) == ()
    assert normalize_ignore_types(()) == ()
    assert normalize_ignore_types(" custom , GITIGNORE , custom ") == (
        "custom",
        "gitignore",
    )
    assert normalize_ignore_types(["GITIGNORE", "custom,gitignore"]) == (
        "gitignore",
        "custom",
    )
    for bad_input in ("", "  ,  ", ("", "  "), "unknown", ("gitignore", "unknown")):
        with pytest.raises(UnsupportedIgnoreSourceError) as exc_info:
            normalize_ignore_types(bad_input)

        assert isinstance(exc_info.value, FindFmtError)
        assert isinstance(exc_info.value, ValueError)

    assert normalize_ignore_files(None) == ()
    assert normalize_ignore_files("a.ignore") == (Path("a.ignore"),)
    assert normalize_ignore_files(Path("b.ignore")) == (Path("b.ignore"),)
    assert normalize_ignore_files(["a.ignore", Path("b.ignore")]) == (
        Path("a.ignore"),
        Path("b.ignore"),
    )
    # resolve_configured_ignore_sources deduplicates gitignore and preserves order
    assert resolve_configured_ignore_sources(respect_gitignore=True) == (GITIGNORE_SOURCE,)
    assert resolve_configured_ignore_sources(respect_gitignore=False) == ()
    assert resolve_configured_ignore_sources(
        respect_gitignore=True,
        ignore_types=("gitignore", "custom"),
    ) == (GITIGNORE_SOURCE, custom)
    assert resolve_configured_ignore_sources(
        respect_gitignore=False,
        ignore_types=("custom", "gitignore"),
    ) == (custom, GITIGNORE_SOURCE)
    # Unregistered source detected at resolution time
    unregister_ignore_source("custom")
    with pytest.raises(UnsupportedIgnoreSourceError, match="custom"):
        resolve_configured_ignore_sources(
            respect_gitignore=False,
            ignore_types=("custom",),
        )
    # has_python_only_ignore_sources predicate (built-ins and ignore_files run natively in Rust #843)
    assert has_python_only_ignore_sources((), (), respect_gitignore=True) is False
    assert has_python_only_ignore_sources(("gitignore",), (), respect_gitignore=True) is False
    assert has_python_only_ignore_sources(("gitignore",), (), respect_gitignore=False) is False
    assert has_python_only_ignore_sources(("docker", "npm"), (), respect_gitignore=False) is False
    assert has_python_only_ignore_sources(("custom",), (), respect_gitignore=True) is True
    assert (
        has_python_only_ignore_sources(
            (),
            (Path("extra.ignore"),),
            respect_gitignore=True,
        )
        is False
    )
