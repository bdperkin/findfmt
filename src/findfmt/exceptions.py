"""Exception hierarchy for the findfmt package."""

from __future__ import annotations

from findfmt.i18n import _
from findfmt.utils.strings import mask_control_characters, strip_ansi_escapes

_SURROGATE_MIN = 0xD800
_SURROGATE_MAX = 0xDFFF


def _sanitize_diagnostic_text(text: str) -> str:
    """Strip ANSI escapes and mask C0, C1, BiDi, and lone-surrogate code points."""
    cleaned = mask_control_characters(strip_ansi_escapes(text))
    if not any(_SURROGATE_MIN <= ord(c) <= _SURROGATE_MAX for c in cleaned):
        return cleaned

    return "".join("?" if _SURROGATE_MIN <= ord(c) <= _SURROGATE_MAX else c for c in cleaned)


__all__ = [
    "FindFmtError",
    "InvalidSortCriteriaError",
    "MissingClassifierDependencyError",
    "ParserError",
    "TraversalError",
    "UnsupportedBoxStyleError",
    "UnsupportedClassifierError",
    "UnsupportedClassifierRuntimeError",
    "UnsupportedFormatError",
    "UnsupportedIgnoreSourceError",
    "UnsupportedTableStyleError",
]


class FindFmtError(Exception):
    """Base exception for all findfmt library errors.

    Downstream callers can catch this exception to handle any findfmt-specific
    failure without having to catch generic exceptions.
    """


class UnsupportedFormatError(FindFmtError, ValueError):
    """Raised when an unsupported output format is requested."""

    def __init__(self, format_type: str, valid_formats: str) -> None:
        """Initialize UnsupportedFormatError.

        Args:
            format_type: The invalid format requested.
            valid_formats: Comma-separated list of valid formats.
        """
        self.format_type = format_type
        self.valid_formats = valid_formats
        super().__init__(
            _(
                "Unsupported output format: '{format}'. Expected one of: {valid_formats}",
            ).format(
                format=format_type,
                valid_formats=valid_formats,
            ),
        )


class UnsupportedClassifierError(FindFmtError, ValueError):
    """Raised when an unknown or empty classifier backend is requested."""

    def __init__(self, classifier: str, valid_classifiers: str) -> None:
        """Initialize UnsupportedClassifierError.

        Args:
            classifier: The invalid or empty classifier identifier requested.
            valid_classifiers: Comma-separated list of valid classifier identifiers.
        """
        safe_classifier = _sanitize_diagnostic_text(classifier)
        safe_valid = _sanitize_diagnostic_text(valid_classifiers)
        self.classifier = safe_classifier
        self.valid_classifiers = safe_valid
        super().__init__(
            _(
                "Unsupported classifier backend: '{classifier}'. Expected one of: {valid_classifiers}",
            ).format(
                classifier=safe_classifier,
                valid_classifiers=safe_valid,
            ),
        )


class UnsupportedIgnoreSourceError(FindFmtError, ValueError):
    """Raised when an unknown or empty ignore source identifier is requested."""

    def __init__(self, source: str, valid_sources: str) -> None:
        """Initialize UnsupportedIgnoreSourceError.

        Args:
            source: The invalid or empty ignore source identifier requested.
            valid_sources: Comma-separated list of valid ignore source identifiers.
        """
        safe_source = _sanitize_diagnostic_text(source)
        safe_valid = _sanitize_diagnostic_text(valid_sources)
        self.source = safe_source
        self.valid_sources = safe_valid
        super().__init__(
            _(
                "Unsupported ignore source: '{source}'. Expected one of: {valid_sources}",
            ).format(
                source=safe_source,
                valid_sources=safe_valid,
            ),
        )


class MissingClassifierDependencyError(FindFmtError, ImportError):
    """Raised when an optional classifier backend dependency extra is not installed."""

    def __init__(self, classifier: str, *, package: str, extra: str) -> None:
        """Initialize MissingClassifierDependencyError.

        Args:
            classifier: Identifier of the requested classifier backend.
            package: Importable Python package name required by the backend.
            extra: Optional ``findfmt`` extra name used to install the dependency.
        """
        safe_classifier = _sanitize_diagnostic_text(classifier)
        safe_package = _sanitize_diagnostic_text(package)
        safe_extra = _sanitize_diagnostic_text(extra)
        self.classifier = safe_classifier
        self.package = safe_package
        self.extra = safe_extra
        super().__init__(
            _(
                "Classifier backend '{classifier}' requires optional dependency '{package}'. "
                "Install it with: pip install 'findfmt[{extra}]'",
            ).format(
                classifier=safe_classifier,
                package=safe_package,
                extra=safe_extra,
            ),
        )


class UnsupportedClassifierRuntimeError(FindFmtError, RuntimeError):
    """Raised when a classifier backend requires a newer Python runtime version."""

    def __init__(
        self,
        classifier: str,
        *,
        min_python: str,
        current_python: str,
    ) -> None:
        """Initialize UnsupportedClassifierRuntimeError.

        Args:
            classifier: Identifier of the requested classifier backend.
            min_python: Minimum required Python ``major.minor`` version string.
            current_python: Active Python ``major.minor`` version string.
        """
        safe_classifier = _sanitize_diagnostic_text(classifier)
        safe_min = _sanitize_diagnostic_text(min_python)
        safe_current = _sanitize_diagnostic_text(current_python)
        self.classifier = safe_classifier
        self.min_python = safe_min
        self.current_python = safe_current
        super().__init__(
            _(
                "Classifier backend '{classifier}' requires Python >={min_python} "
                "(running Python {current_python}). Use 'identify', 'mimetypes', or 'filetype' instead.",
            ).format(
                classifier=safe_classifier,
                min_python=safe_min,
                current_python=safe_current,
            ),
        )


class UnsupportedTableStyleError(FindFmtError, ValueError):
    """Raised when an unsupported table border style is requested in RST formatter."""

    def __init__(self, table_style: str) -> None:
        """Initialize UnsupportedTableStyleError.

        Args:
            table_style: The invalid table style requested.
        """
        self.table_style = table_style
        super().__init__(
            _(
                "Unsupported RST table style: '{style}'. Expected 'grid' or 'simple'.",
            ).format(
                style=table_style,
            ),
        )


class UnsupportedBoxStyleError(FindFmtError, ValueError):
    """Raised when an unsupported table border style is requested in Rich table formatters."""

    def __init__(self, table_style: str, valid_styles: str) -> None:
        """Initialize UnsupportedBoxStyleError.

        Args:
            table_style: The invalid table style requested.
            valid_styles: Comma-separated list of valid box styles.
        """
        self.table_style = table_style
        self.valid_styles = valid_styles
        super().__init__(
            _(
                "Unsupported table style: '{style}'. Expected one of: {valid_styles}",
            ).format(
                style=table_style,
                valid_styles=valid_styles,
            ),
        )


class InvalidSortCriteriaError(FindFmtError, ValueError):
    """Raised when an invalid sort criteria is passed to resolve_sort_key."""

    def __init__(self, criteria: str) -> None:
        """Initialize InvalidSortCriteriaError.

        Args:
            criteria: The invalid sort criteria value.
        """
        self.criteria = criteria
        super().__init__(
            _(
                "Invalid sort criteria '{criteria}'. "
                "Choose from: name, version, time, mtime, ctime, size, none.",
            ).format(criteria=criteria),
        )


class TraversalError(FindFmtError):
    """Base exception for directory traversal errors."""


class _InvalidPatternError(TraversalError, ValueError):
    """Internal traversal and value error raised for malformed glob patterns."""


class _OverflowBoundError(TraversalError, OverflowError):
    """Internal traversal and overflow error raised when a bound exceeds platform usize."""


class ParserError(FindFmtError, ValueError):
    """Base exception for external input parsing and outline ingestion errors."""


def make_negative_bound_error(field: str, value: int) -> TraversalError:
    """Construct a localized TraversalError for a negative traversal bound."""
    return TraversalError(
        _("{field} must be non-negative, got {value}").format(field=field, value=value),
    )


def make_overflow_bound_error(field: str) -> OverflowError:
    """Construct a localized OverflowError when a bound exceeds platform usize."""
    return _OverflowBoundError(
        _("{field} exceeds platform limit").format(field=field),
    )


def make_invalid_pattern_error(pattern: str) -> TraversalError:
    """Construct a localized, sanitized TraversalError/ValueError for an invalid glob pattern."""
    safe_pattern = _sanitize_diagnostic_text(pattern)
    return _InvalidPatternError(
        _("Invalid glob pattern: '{pattern}'").format(pattern=safe_pattern),
    )
