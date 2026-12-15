"""Unit tests for root package public exports, lazy __getattr__, and deprecated CLI shims."""

from __future__ import annotations

import importlib
import subprocess
import sys
from importlib.metadata import PackageNotFoundError
from unittest.mock import patch

import pytest

import findfmt
from findfmt import _FALLBACK_VERSION


def test_root_package_exports() -> None:
    """Verify root findfmt package exports deliberate, stable public contract."""
    expected_exports = {
        "ClassificationOutcome",
        "ClassifierBackend",
        "ClassifierContext",
        "ConfigurationError",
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
    with pytest.raises(
        AttributeError,
        match="has no attribute 'nonexistent_formatter'",
    ):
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
