"""Contract regression tests for Issue #948 (C-01 through C-07)."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

import findfmt
from findfmt import classifier as py_classifier
from findfmt import cli as findfmt_cli
from findfmt import core, get_formatter
from findfmt.classifiers.protocol import ClassificationOutcome
from findfmt.classifiers.registry import clear_classifiers, register_classifier
from findfmt.cli import diagnostics
from findfmt.exceptions import (
    ConfigurationError,
    FindFmtError,
    InvalidPatternError,
    InvalidSortCriteriaError,
    NegativeBoundError,
    OverflowBoundError,
    TraversalError,
    UnsupportedBoxStyleError,
    UnsupportedFormatError,
    UnsupportedTableStyleError,
    make_invalid_pattern_error,
    make_negative_bound_error,
    make_overflow_bound_error,
)
from findfmt.formatters._factory_kwargs import as_path
from findfmt.formatters.base import OutputFormat
from findfmt.ignore_registry import clear_ignore_sources, register_ignore_source
from findfmt.ignore_sources import IgnoreSource
from findfmt.models import SortKey, TraversalConfig


def test_traversal_config_sort_by_and_output_format_coercion(tmp_path: Path) -> None:
    """TraversalConfig normalizes string sort_by/output_format and rejects invalid criteria (C-01)."""
    (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("y = 2\n", encoding="utf-8")

    cfg_name = TraversalConfig(root_paths=(tmp_path,), sort_by="NAME", output_format="json")
    assert cfg_name.sort_by is SortKey.NAME
    assert cfg_name.output_format is OutputFormat.JSON
    assert [item.relative_path.name for item in core.find_files(cfg_name)] == ["a.py", "b.py"]

    cfg_unsorted = TraversalConfig(root_paths=(tmp_path,), sort_by="unsorted")
    assert cfg_unsorted.sort_by is SortKey.NONE
    assert len(list(core.find_files(cfg_unsorted))) == 2

    cfg_enum = TraversalConfig(root_paths=(tmp_path,), sort_by=SortKey.VERSION)
    assert cfg_enum.sort_by is SortKey.VERSION

    with pytest.raises(InvalidSortCriteriaError) as exc_info:
        TraversalConfig(sort_by="bogus")

    assert isinstance(exc_info.value, FindFmtError)
    assert isinstance(exc_info.value, ValueError)


def test_traversal_config_tuple_coercion_preserves_hashability(tmp_path: Path) -> None:
    """TraversalConfig coerces single/list root_paths and patterns to hashable tuples (C-02)."""
    single_root: Any = tmp_path
    single_inc: Any = "*.py"
    single_exc: Any = "*.pyc"
    cfg_single = TraversalConfig(
        root_paths=single_root,
        include_patterns=single_inc,
        exclude_patterns=single_exc,
    )
    assert cfg_single.root_paths == (tmp_path,)
    assert cfg_single.include_patterns == ("*.py",)
    assert cfg_single.exclude_patterns == ("*.pyc",)
    assert isinstance(hash(cfg_single), int)

    str_root: Any = str(tmp_path)
    cfg_str_root = TraversalConfig(root_paths=str_root)
    assert cfg_str_root.root_paths == (tmp_path,)

    list_roots: Any = [str(tmp_path), tmp_path]
    list_inc: Any = ["*.py", "*.rs"]
    list_exc: Any = ["*.tmp"]
    cfg_lists = TraversalConfig(
        root_paths=list_roots,
        include_patterns=list_inc,
        exclude_patterns=list_exc,
    )
    assert cfg_lists.root_paths == (tmp_path, tmp_path)
    assert cfg_lists.include_patterns == ("*.py", "*.rs")
    assert cfg_lists.exclude_patterns == ("*.tmp",)
    assert isinstance(hash(cfg_lists), int)


def test_unified_findfmt_error_hierarchy_and_public_subclasses() -> None:
    """Validation and registry errors inherit from both FindFmtError and ValueError (C-03)."""
    assert findfmt.ConfigurationError is ConfigurationError

    with pytest.raises(NegativeBoundError) as depth_exc:
        TraversalConfig(max_depth=-1)

    assert isinstance(depth_exc.value, TraversalError)
    assert isinstance(depth_exc.value, ValueError)

    with pytest.raises(ConfigurationError) as conflict_exc:
        TraversalConfig(dirs_first=True, files_first=True)

    assert isinstance(conflict_exc.value, FindFmtError)
    assert isinstance(conflict_exc.value, ValueError)

    with pytest.raises(ConfigurationError):
        IgnoreSource(name="bad,name", filename=".bad")

    with pytest.raises(ConfigurationError):
        IgnoreSource(name="custom", filename="../bad")

    with pytest.raises(ConfigurationError):
        IgnoreSource(name="custom", filename=".custom", dialect="   ")

    clear_ignore_sources()
    clear_classifiers()
    try:
        with pytest.raises(ConfigurationError):
            register_ignore_source(IgnoreSource(name="gitignore", filename=".gitignore"))

        register_ignore_source(IgnoreSource(name="mycustom948", filename=".mycustom948"))
        with pytest.raises(ConfigurationError):
            register_ignore_source(IgnoreSource(name="mycustom948", filename=".mycustom948"))

        def _dummy(_ctx: Any) -> ClassificationOutcome | None:
            return None

        with pytest.raises(ConfigurationError):
            register_classifier("bad,name", _dummy)

        with pytest.raises(ConfigurationError):
            register_classifier("identify", _dummy)

        register_classifier("mycls948", _dummy)
        with pytest.raises(ConfigurationError):
            register_classifier("mycls948", _dummy)
    finally:
        clear_ignore_sources()
        clear_classifiers()

    neg = make_negative_bound_error("max_depth", -5)
    assert isinstance(neg, NegativeBoundError)
    assert isinstance(neg, TraversalError)
    assert isinstance(neg, ValueError)
    ovf = make_overflow_bound_error("max_depth")
    assert isinstance(ovf, OverflowBoundError)
    assert isinstance(ovf, TraversalError)
    assert isinstance(ovf, OverflowError)
    pat = make_invalid_pattern_error("[bad")
    assert isinstance(pat, InvalidPatternError)
    assert isinstance(pat, TraversalError)
    assert isinstance(pat, ValueError)


def test_older_exceptions_sanitize_diagnostic_text() -> None:
    """UnsupportedFormat/TableStyle/BoxStyle and InvalidSortCriteria sanitize hostile strings (C-04)."""
    hostile = "\x1b[31mbad\x07\u202e\udcff"
    for err in (
        UnsupportedFormatError(hostile, "json, text"),
        UnsupportedTableStyleError(hostile),
        UnsupportedBoxStyleError(hostile, "rounded"),
        InvalidSortCriteriaError(hostile),
    ):
        text = str(err)
        assert "\x1b" not in text
        assert "\x07" not in text
        assert "\u202e" not in text
        assert "\udcff" not in text
        assert "bad" in text


def test_classify_file_negative_accumulated_size_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative accumulated_size raises NegativeBoundError identically in Rust and Python (C-05)."""
    sample = tmp_path / "sample.py"
    sample.write_text("print(1)\n", encoding="utf-8")

    with pytest.raises(NegativeBoundError):
        py_classifier.classify_file(sample, accumulated_size=-1)

    with pytest.raises(NegativeBoundError):
        core.classify_file(sample, accumulated_size=-1)

    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    with pytest.raises(NegativeBoundError):
        core.classify_file(sample, accumulated_size=-1)

    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)

    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        with pytest.raises(NegativeBoundError):
            rust_ext.classify_file_rs(sample, accumulated_size=-1)

        with pytest.raises(OverflowBoundError):
            rust_ext.classify_file_rs(sample, accumulated_size=1 << 80)

        class _IndexOnly:
            def __init__(self, value: int) -> None:
                self._value = value

            def __index__(self) -> int:
                return self._value

        idx_pos: Any = _IndexOnly(42)
        assert rust_ext.classify_file_rs(sample, accumulated_size=idx_pos).accumulated_size == 42
        idx_neg: Any = _IndexOnly(-3)
        with pytest.raises(NegativeBoundError):
            rust_ext.classify_file_rs(sample, accumulated_size=idx_neg)

        bad_size: Any = "bad"
        with pytest.raises(TypeError):
            rust_ext.classify_file_rs(sample, accumulated_size=bad_size)

        with pytest.raises(NegativeBoundError):
            rust_ext.classify_batch_rs([(sample, None, -1)], root_path=tmp_path)


def test_as_path_and_html_formatter_str_intro_file(tmp_path: Path) -> None:
    """as_path coerces str to Path, rejects invalid types, and HTML formatter loads str paths (C-05)."""
    intro = tmp_path / "intro.html"
    intro.write_text("<p>Header 948</p>", encoding="utf-8")
    assert as_path(None) is None
    assert as_path(intro) == intro
    assert as_path(str(intro)) == intro
    with pytest.raises(TypeError, match="Expected Path, str, or None"):
        as_path(123)

    formatter = get_formatter("html", intro_file=str(intro))
    rendered = formatter.format([])
    assert "<p>Header 948</p>" in rendered


def test_cli_dir_and_deduplicated_get_version() -> None:
    """findfmt.cli exposes __all__ via __dir__ and shares version resolution with findfmt (C-06)."""
    cli_dir = set(dir(findfmt_cli))
    assert set(findfmt_cli.__all__).issubset(cli_dir)
    assert diagnostics.get_version() == findfmt.get_version()
