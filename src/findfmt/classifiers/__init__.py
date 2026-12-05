"""Pluggable file classification backends, protocol types, and Tier 4 registry (#112)."""

from __future__ import annotations

from findfmt.classifiers.mimetypes_backend import classify_with_mimetypes
from findfmt.classifiers.protocol import (
    BUILTIN_CLASSIFIERS,
    DEFAULT_CLASSIFIERS,
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    CustomClassifier,
    adjust_nt_tags,
    finalize_custom_outcome,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.registry import (
    clear_classifiers,
    get_available_classifier_names,
    get_custom_classifier,
    get_registered_classifiers,
    has_python_only_classifiers,
    normalize_classifier_chain,
    register_classifier,
    unregister_classifier,
)

__all__ = [
    "BUILTIN_CLASSIFIERS",
    "DEFAULT_CLASSIFIERS",
    "ClassificationOutcome",
    "ClassifierBackend",
    "ClassifierContext",
    "CustomClassifier",
    "adjust_nt_tags",
    "classify_with_mimetypes",
    "clear_classifiers",
    "finalize_custom_outcome",
    "get_available_classifier_names",
    "get_custom_classifier",
    "get_registered_classifiers",
    "has_python_only_classifiers",
    "mime_tags_for_type",
    "normalize_classifier_chain",
    "register_classifier",
    "structural_file_tags",
    "unregister_classifier",
]
