"""API surface stability, public export contract, and exception hierarchy tests."""

from __future__ import annotations

import ast
import importlib
import subprocess
import sys
import warnings
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from unittest.mock import patch

import pytest

import findfmt
from findfmt import _FALLBACK_VERSION
from findfmt.exceptions import (
    FindFmtError,
    InvalidSortCriteriaError,
    MissingClassifierDependencyError,
    ParserError,
    TraversalError,
    UnsupportedBoxStyleError,
    UnsupportedClassifierError,
    UnsupportedClassifierRuntimeError,
    UnsupportedFormatError,
    UnsupportedIgnoreSourceError,
    UnsupportedTableStyleError,
)
from findfmt.traversal.sorting import resolve_sort_key


def test_exception_hierarchy_inheritance() -> None:
    """Verify that custom library exceptions inherit from FindFmtError."""
    assert issubclass(FindFmtError, Exception)

    # Format errors inherit from FindFmtError and ValueError
    assert issubclass(UnsupportedFormatError, FindFmtError)
    assert issubclass(UnsupportedFormatError, ValueError)

    assert issubclass(UnsupportedTableStyleError, FindFmtError)
    assert issubclass(UnsupportedTableStyleError, ValueError)

    assert issubclass(UnsupportedBoxStyleError, FindFmtError)
    assert issubclass(UnsupportedBoxStyleError, ValueError)

    # Traversal and sorting errors
    assert issubclass(InvalidSortCriteriaError, FindFmtError)
    assert issubclass(InvalidSortCriteriaError, ValueError)

    assert issubclass(TraversalError, FindFmtError)
    assert not issubclass(TraversalError, ValueError)

    # Ingestion / parser errors
    assert issubclass(ParserError, FindFmtError)
    assert issubclass(ParserError, ValueError)

    # Classifier and ignore source errors
    assert issubclass(UnsupportedClassifierError, FindFmtError)
    assert issubclass(UnsupportedClassifierError, ValueError)
    assert issubclass(UnsupportedIgnoreSourceError, FindFmtError)
    assert issubclass(UnsupportedIgnoreSourceError, ValueError)
    assert issubclass(MissingClassifierDependencyError, FindFmtError)
    assert issubclass(MissingClassifierDependencyError, ImportError)
    assert issubclass(UnsupportedClassifierRuntimeError, FindFmtError)
    assert issubclass(UnsupportedClassifierRuntimeError, RuntimeError)


def test_exception_instantiation_and_attributes() -> None:
    """Verify custom exception constructors populate structured attributes and messages."""
    fmt_err = UnsupportedFormatError("invalid_fmt", "json, text")
    assert fmt_err.format_type == "invalid_fmt"
    assert fmt_err.valid_formats == "json, text"
    assert "invalid_fmt" in str(fmt_err)

    table_err = UnsupportedTableStyleError("fancy")
    assert table_err.table_style == "fancy"
    assert "fancy" in str(table_err)

    box_err = UnsupportedBoxStyleError("neon", "rounded, simple")
    assert box_err.table_style == "neon"
    assert box_err.valid_styles == "rounded, simple"
    assert "neon" in str(box_err)

    sort_err = InvalidSortCriteriaError("random")
    assert sort_err.criteria == "random"
    assert "random" in str(sort_err)

    trav_err = TraversalError("filesystem error")
    assert "filesystem error" in str(trav_err)

    parse_err = ParserError("malformed tab outline")
    assert "malformed tab outline" in str(parse_err)

    ign_err = UnsupportedIgnoreSourceError("bad_src", "gitignore")
    assert ign_err.source == "bad_src"
    assert ign_err.valid_sources == "gitignore"
    assert "bad_src" in str(ign_err)


def test_exception_catching_catch_all_base() -> None:
    """Verify consumers can catch any findfmt exception via FindFmtError or ValueError."""
    exceptions_to_test: list[tuple[Exception, str]] = [
        (UnsupportedFormatError("bad_fmt", "json"), "Unsupported output format"),
        (UnsupportedTableStyleError("bad_table"), "Unsupported RST table style"),
        (UnsupportedBoxStyleError("bad_box", "rounded"), "Unsupported table style"),
        (InvalidSortCriteriaError("bad_criteria"), "Invalid sort criteria"),
        (ParserError("parse failure"), "parse failure"),
    ]

    for exc, match_str in exceptions_to_test:
        # Catchable as FindFmtError
        with pytest.raises(FindFmtError):
            raise exc

        # Catchable as ValueError
        with pytest.raises(ValueError, match=match_str):
            raise exc

    # TraversalError is catchable as FindFmtError
    err_msg = "disk error"
    with pytest.raises(FindFmtError):
        raise TraversalError(err_msg)


def test_resolve_sort_key_raises_invalid_sort_criteria_error() -> None:
    """Verify resolve_sort_key raises InvalidSortCriteriaError."""
    invalid_val = "nonexistent_criteria"
    with pytest.raises(InvalidSortCriteriaError) as exc_info:
        resolve_sort_key(invalid_val)

    assert exc_info.value.criteria == invalid_val

    # Catchable as base package exception
    with pytest.raises(FindFmtError):
        resolve_sort_key(invalid_val)

    # Backwards-compatible catchable as ValueError
    with pytest.raises(ValueError, match="Invalid sort criteria"):
        resolve_sort_key(invalid_val)


def test_all_submodules_define_all() -> None:
    """Verify every python submodule in src/findfmt explicitly declares __all__."""
    pkg_root = Path(findfmt.__file__).resolve().parent
    py_files = sorted(pkg_root.rglob("*.py"))

    missing_all: list[str] = []

    for file_path in py_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        has_all_decl = any(
            (
                isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
            )
            or (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "__all__"
            )
            for node in tree.body
        )
        if not has_all_decl:
            missing_all.append(str(file_path.relative_to(pkg_root)))

    assert not missing_all, f"The following modules lack explicit __all__: {missing_all}"


def test_all_symbols_in_all_exist_and_are_importable() -> None:
    """Verify all symbols listed in __all__ across all modules exist and are importable."""
    pkg_root = Path(findfmt.__file__).resolve().parent
    py_files = sorted(pkg_root.rglob("*.py"))

    for file_path in py_files:
        rel_parts = file_path.relative_to(pkg_root).with_suffix("").parts
        if not rel_parts or rel_parts == ("__init__",):
            mod_name = "findfmt"
        else:
            mod_name = f"findfmt.{'.'.join(rel_parts)}".removesuffix(".__init__")

        mod = importlib.import_module(mod_name)
        all_symbols = getattr(mod, "__all__", None)
        assert all_symbols is not None, f"Module {mod_name} does not define __all__"

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            for sym in all_symbols:
                msg = f"Symbol '{sym}' listed in {mod_name}.__all__ is missing from module"
                assert hasattr(mod, sym), msg


def test_no_private_symbols_in_all() -> None:
    """Verify no internal private symbols are exposed in __all__."""
    pkg_root = Path(findfmt.__file__).resolve().parent
    py_files = sorted(pkg_root.rglob("*.py"))

    for file_path in py_files:
        rel_parts = file_path.relative_to(pkg_root).with_suffix("").parts
        if not rel_parts or rel_parts == ("__init__",):
            mod_name = "findfmt"
        else:
            mod_name = f"findfmt.{'.'.join(rel_parts)}".removesuffix(".__init__")

        mod = importlib.import_module(mod_name)
        all_symbols = getattr(mod, "__all__", [])
        for sym in all_symbols:
            if sym.startswith("_") and sym not in {"_", "__version__"}:
                pytest.fail(f"Module {mod_name} exports internal symbol '{sym}' in __all__")


def test_root_package_exports() -> None:
    """Verify root findfmt package exports deliberate, stable public contract."""
    expected_exports = {
        "ClassificationOutcome",
        "ClassifierBackend",
        "ClassifierContext",
        "CustomClassifier",
        "FileInfo",
        "FindFmtError",
        "Formatter",
        "IgnoreDialect",
        "IgnoreMatcher",
        "IgnoreSource",
        "InvalidSortCriteriaError",
        "MissingClassifierDependencyError",
        "OutputFormat",
        "ParserError",
        "SortKey",
        "TraversalConfig",
        "TraversalError",
        "UnsupportedBoxStyleError",
        "UnsupportedClassifierError",
        "UnsupportedClassifierRuntimeError",
        "UnsupportedFormatError",
        "UnsupportedIgnoreSourceError",
        "UnsupportedTableStyleError",
        "__version__",
        "build_file_uri",
        "calculate_accumulated_sizes",
        "classify_file",
        "clear_classifiers",
        "clear_ignore_sources",
        "detect_locale",
        "detect_locales",
        "extract_metadata",
        "find_files",
        "format_display_path",
        "format_hyperlink",
        "format_osc8_link",
        "format_permissions",
        "format_rich_link",
        "format_size",
        "format_size_binary",
        "format_size_bytes",
        "format_size_si",
        "format_timestamp",
        "get_active_backend",
        "get_classification_indicator",
        "get_current_locale",
        "get_current_translation",
        "get_formatter",
        "get_ignore_source",
        "get_known_tags",
        "get_registered_classifiers",
        "get_registered_ignore_sources",
        "get_version",
        "is_rust_backend_active",
        "is_rust_extension_loaded",
        "mask_control_characters",
        "ngettext",
        "normalize_classifier_chain",
        "normalize_ignore_types",
        "override_locale",
        "quote_filename",
        "register_classifier",
        "register_ignore_source",
        "reset_locale",
        "set_locale",
        "strip_ansi_escapes",
        "traverse_directory",
        "unregister_classifier",
        "unregister_ignore_source",
    }

    assert set(findfmt.__all__) == expected_exports
    for export in expected_exports:
        msg = f"Expected export '{export}' missing from root findfmt package"
        assert hasattr(findfmt, export), msg


@pytest.mark.parametrize(
    "attr",
    [
        "main",
        "main_findfilefmt",
        "main_findfilemime",
        "main_findfiles",
        "main_findfmt0",
        "main_findshebang",
        "main_findsummary",
        "_",
    ],
)
def test_lazy_deprecated_root_exports(attr: str) -> None:
    """Deprecated CLI entry points and _ lazy-load from findfmt with DeprecationWarning (#452)."""
    with pytest.deprecated_call(match=rf"'findfmt\.{attr}' is deprecated"):
        resolved = getattr(findfmt, attr)

    assert callable(resolved)


def test_lazy_module_getattr_and_importtime() -> None:
    """Verify lazy __getattr__ fallbacks and that importing findfmt skips typer and rich (#452)."""
    assert findfmt.get_version() == findfmt.__version__
    with patch("findfmt._pkg_version", side_effect=PackageNotFoundError):
        assert findfmt.get_version() == _FALLBACK_VERSION

    with pytest.raises(AttributeError, match="has no attribute 'nonexistent_symbol'"):
        findfmt.__getattr__("nonexistent_symbol")

    assert (
        getattr(findfmt.formatters.__getattr__("RichTableFormatter"), "__name__", None)
        == "RichTableFormatter"
    )
    assert (
        getattr(findfmt.formatters.__getattr__("RichTreeFormatter"), "__name__", None) == "RichTreeFormatter"
    )
    with pytest.raises(AttributeError, match="has no attribute 'nonexistent_formatter'"):
        findfmt.formatters.__getattr__("nonexistent_formatter")

    cli_mod = importlib.import_module("findfmt.cli")
    with pytest.raises(AttributeError, match="has no attribute 'nonexistent_cli_attr'"):
        cli_mod.__getattr__("nonexistent_cli_attr")

    proc = subprocess.run(
        [sys.executable, "-X", "importtime", "-c", "import findfmt"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "typer" not in proc.stderr
    assert "rich" not in proc.stderr


def test_core_modules_import_without_typer() -> None:
    """Core modules (traversal, classifier, formatters) import without loading typer (#453)."""
    script = (
        "import findfmt.traversal, findfmt.classifier, findfmt.formatters, sys; "
        "assert 'typer' not in sys.modules, [k for k in sys.modules if 'typer' in k]"
    )
    subprocess.run([sys.executable, "-c", script], check=True)


@pytest.mark.parametrize(
    ("shim_name", "target_name"),
    [
        ("findfmt.diagnostics", "findfmt.cli.diagnostics"),
        ("findfmt.entrypoints", "findfmt.cli.entrypoints"),
        ("findfmt.summary", "findfmt.cli.summary"),
        ("findfmt.terminal", "findfmt.cli.terminal"),
    ],
)
def test_deprecated_cli_module_shims(shim_name: str, target_name: str) -> None:
    """Relocated CLI module shims re-export symbols and emit DeprecationWarning (#453)."""
    shim_mod = importlib.import_module(shim_name)
    target_mod = importlib.import_module(target_name)
    assert shim_mod.__all__ == target_mod.__all__

    for sym in shim_mod.__all__:
        with pytest.deprecated_call(match=rf"'{shim_name}\.{sym}' is deprecated"):
            assert getattr(shim_mod, sym) is getattr(target_mod, sym)

    with pytest.raises(AttributeError, match="has no attribute 'nonexistent_symbol'"):
        shim_mod.__getattr__("nonexistent_symbol")
