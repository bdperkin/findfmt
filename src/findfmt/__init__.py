"""findfmt: A .gitignore-aware file discovery and classification suite."""

from __future__ import annotations

import importlib
import warnings
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from findfmt.classifier import get_known_tags
    from findfmt.classifiers.protocol import (
        ClassificationOutcome,
        ClassifierBackend,
        ClassifierContext,
        CustomClassifier,
    )
    from findfmt.classifiers.registry import (
        clear_classifiers,
        get_registered_classifiers,
        normalize_classifier_chain,
        register_classifier,
        unregister_classifier,
    )
    from findfmt.core import (
        classify_file,
        find_files,
        get_active_backend,
        is_rust_backend_active,
        is_rust_extension_loaded,
    )
    from findfmt.exceptions import (
        ConfigurationError,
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
    from findfmt.formatters import get_formatter
    from findfmt.formatters.base import Formatter, OutputFormat
    from findfmt.i18n import (
        detect_locale,
        detect_locales,
        get_current_locale,
        get_current_translation,
        ngettext,
        override_locale,
        reset_locale,
        set_locale,
    )
    from findfmt.ignore_registry import (
        clear_ignore_sources,
        get_ignore_source,
        get_registered_ignore_sources,
        normalize_ignore_types,
        register_ignore_source,
        unregister_ignore_source,
    )
    from findfmt.ignore_sources import IgnoreDialect, IgnoreMatcher, IgnoreSource
    from findfmt.metadata import extract_metadata, format_permissions
    from findfmt.models import FileInfo, SortKey, TraversalConfig
    from findfmt.sizes import (
        calculate_accumulated_sizes,
        format_size,
        format_size_binary,
        format_size_bytes,
        format_size_si,
    )
    from findfmt.traversal.engine import traverse_directory
    from findfmt.utils.hyperlinks import (
        build_file_uri,
        format_hyperlink,
        format_osc8_link,
        format_rich_link,
    )
    from findfmt.utils.strings import (
        format_display_path,
        format_timestamp,
        get_classification_indicator,
        mask_control_characters,
        quote_filename,
        strip_ansi_escapes,
    )

    __version__: str

_FALLBACK_VERSION: str = "1.6.2.dev0"


def _pkg_version(distribution_name: str) -> str:
    """Resolve installed distribution version without importing importlib.metadata eagerly."""
    metadata_mod = importlib.import_module("importlib.metadata")
    return str(metadata_mod.version(distribution_name))


def _resolve_package_version(resolver: Callable[[str], str] | None = None) -> str:
    """Retrieve package version using ``resolver`` or ``_FALLBACK_VERSION`` if uninstalled."""
    metadata_mod = importlib.import_module("importlib.metadata")
    lookup = _pkg_version if resolver is None else resolver
    try:
        return lookup("findfmt")
    except metadata_mod.PackageNotFoundError:
        return _FALLBACK_VERSION


def get_version() -> str:
    """Retrieve package version or fallback string."""
    return _resolve_package_version()


_LAZY_ATTRS: dict[str, str] = {
    "ClassificationOutcome": "findfmt.classifiers.protocol",
    "ClassifierBackend": "findfmt.classifiers.protocol",
    "ClassifierContext": "findfmt.classifiers.protocol",
    "ConfigurationError": "findfmt.exceptions",
    "CustomClassifier": "findfmt.classifiers.protocol",
    "FileInfo": "findfmt.models",
    "FindFmtError": "findfmt.exceptions",
    "Formatter": "findfmt.formatters.base",
    "IgnoreDialect": "findfmt.ignore_sources",
    "IgnoreMatcher": "findfmt.ignore_sources",
    "IgnoreSource": "findfmt.ignore_sources",
    "InvalidSortCriteriaError": "findfmt.exceptions",
    "MissingClassifierDependencyError": "findfmt.exceptions",
    "OutputFormat": "findfmt.formatters.base",
    "ParserError": "findfmt.exceptions",
    "SortKey": "findfmt.models",
    "TraversalConfig": "findfmt.models",
    "TraversalError": "findfmt.exceptions",
    "UnsupportedBoxStyleError": "findfmt.exceptions",
    "UnsupportedClassifierError": "findfmt.exceptions",
    "UnsupportedClassifierRuntimeError": "findfmt.exceptions",
    "UnsupportedFormatError": "findfmt.exceptions",
    "UnsupportedIgnoreSourceError": "findfmt.exceptions",
    "UnsupportedTableStyleError": "findfmt.exceptions",
    "build_file_uri": "findfmt.utils.hyperlinks",
    "calculate_accumulated_sizes": "findfmt.sizes",
    "classify_file": "findfmt.core",
    "clear_classifiers": "findfmt.classifiers.registry",
    "clear_ignore_sources": "findfmt.ignore_registry",
    "detect_locale": "findfmt.i18n",
    "detect_locales": "findfmt.i18n",
    "extract_metadata": "findfmt.metadata",
    "find_files": "findfmt.core",
    "format_display_path": "findfmt.utils.strings",
    "format_hyperlink": "findfmt.utils.hyperlinks",
    "format_osc8_link": "findfmt.utils.hyperlinks",
    "format_permissions": "findfmt.metadata",
    "format_rich_link": "findfmt.utils.hyperlinks",
    "format_size": "findfmt.sizes",
    "format_size_binary": "findfmt.sizes",
    "format_size_bytes": "findfmt.sizes",
    "format_size_si": "findfmt.sizes",
    "format_timestamp": "findfmt.utils.strings",
    "get_active_backend": "findfmt.core",
    "get_classification_indicator": "findfmt.utils.strings",
    "get_current_locale": "findfmt.i18n",
    "get_current_translation": "findfmt.i18n",
    "get_formatter": "findfmt.formatters",
    "get_ignore_source": "findfmt.ignore_registry",
    "get_known_tags": "findfmt.classifier",
    "get_registered_classifiers": "findfmt.classifiers.registry",
    "get_registered_ignore_sources": "findfmt.ignore_registry",
    "is_rust_backend_active": "findfmt.core",
    "is_rust_extension_loaded": "findfmt.core",
    "mask_control_characters": "findfmt.utils.strings",
    "ngettext": "findfmt.i18n",
    "normalize_classifier_chain": "findfmt.classifiers.registry",
    "normalize_ignore_types": "findfmt.ignore_registry",
    "override_locale": "findfmt.i18n",
    "quote_filename": "findfmt.utils.strings",
    "register_classifier": "findfmt.classifiers.registry",
    "register_ignore_source": "findfmt.ignore_registry",
    "reset_locale": "findfmt.i18n",
    "set_locale": "findfmt.i18n",
    "strip_ansi_escapes": "findfmt.utils.strings",
    "traverse_directory": "findfmt.traversal.engine",
    "unregister_classifier": "findfmt.classifiers.registry",
    "unregister_ignore_source": "findfmt.ignore_registry",
}
__all__ = [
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
]
_DEPRECATED_CLI_ENTRYPOINTS: frozenset[str] = frozenset(
    {
        "main",
        "main_findfilefmt",
        "main_findfilemime",
        "main_findfiles",
        "main_findfmt0",
        "main_findshebang",
        "main_findsummary",
    },
)


def __getattr__(name: str) -> object:
    """Lazily resolve public package exports, version, and deprecated entry points."""
    if name == "__version__":
        ver = get_version()
        globals()["__version__"] = ver
        return ver

    mod_name = _LAZY_ATTRS.get(name)
    if mod_name is not None:
        value = getattr(importlib.import_module(mod_name), name)
        globals()[name] = value
        return value

    if name in _DEPRECATED_CLI_ENTRYPOINTS:
        warnings.warn(
            f"'findfmt.{name}' is deprecated and will be removed in v2.0; "
            f"import '{name}' from 'findfmt.cli' or 'findfmt.cli.entrypoints' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        entrypoints = importlib.import_module("findfmt.cli.entrypoints")
        return getattr(entrypoints, name)

    if name == "_":
        warnings.warn(
            "'findfmt._' is deprecated and will be removed in v2.0; import '_' from 'findfmt.i18n' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return importlib.import_module("findfmt.i18n")._

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    """Return module attributes including lazily exported public symbols."""
    return sorted({*globals(), *__all__})
