"""Pluggable file classification backends, protocol types, and Tier 4 registry (#112)."""

from __future__ import annotations

from findfmt.classifiers.filetype_backend import (
    FILETYPE_HEADER_BYTES,
    classify_with_filetype,
    ensure_filetype_available,
)
from findfmt.classifiers.infer_backend import (
    INFER_HEADER_BYTES,
    classify_with_infer,
    is_filetype_installed,
)
from findfmt.classifiers.magic_rust_backends import (
    MIMETYPE_DETECTOR_HEADER_BYTES,
    classify_with_file_format,
    classify_with_mimetype_detector,
    is_puremagic_installed,
)
from findfmt.classifiers.magika_backend import (
    classify_with_magika,
    is_python_magika_installed,
)
from findfmt.classifiers.mimetypes_backend import (
    classify_with_mime_guess,
    classify_with_mimetypes,
)
from findfmt.classifiers.protocol import (
    BUILTIN_CLASSIFIERS,
    DEFAULT_CLASSIFIERS,
    NATIVE_CLASSIFIERS,
    ClassificationOutcome,
    ClassifierBackend,
    ClassifierContext,
    CustomClassifier,
    adjust_nt_tags,
    finalize_custom_outcome,
    mime_tags_for_type,
    structural_file_tags,
)
from findfmt.classifiers.puremagic_backend import (
    PUREMAGIC_MIN_PYTHON,
    classify_with_puremagic,
    ensure_puremagic_available,
)
from findfmt.classifiers.registry import (
    clear_classifiers,
    ensure_classifier_chain_available,
    get_available_classifier_names,
    get_custom_classifier,
    get_registered_classifiers,
    has_python_only_classifiers,
    normalize_classifier_chain,
    register_classifier,
    unregister_classifier,
)
from findfmt.classifiers.tree_magic_backend import (
    TREE_MAGIC_HEADER_BYTES,
    classify_with_tree_magic,
)

__all__ = [
    "BUILTIN_CLASSIFIERS",
    "DEFAULT_CLASSIFIERS",
    "FILETYPE_HEADER_BYTES",
    "INFER_HEADER_BYTES",
    "MIMETYPE_DETECTOR_HEADER_BYTES",
    "NATIVE_CLASSIFIERS",
    "PUREMAGIC_MIN_PYTHON",
    "TREE_MAGIC_HEADER_BYTES",
    "ClassificationOutcome",
    "ClassifierBackend",
    "ClassifierContext",
    "CustomClassifier",
    "adjust_nt_tags",
    "classify_with_file_format",
    "classify_with_filetype",
    "classify_with_infer",
    "classify_with_magika",
    "classify_with_mime_guess",
    "classify_with_mimetype_detector",
    "classify_with_mimetypes",
    "classify_with_puremagic",
    "classify_with_tree_magic",
    "clear_classifiers",
    "ensure_classifier_chain_available",
    "ensure_filetype_available",
    "ensure_puremagic_available",
    "finalize_custom_outcome",
    "get_available_classifier_names",
    "get_custom_classifier",
    "get_registered_classifiers",
    "has_python_only_classifiers",
    "is_filetype_installed",
    "is_puremagic_installed",
    "is_python_magika_installed",
    "mime_tags_for_type",
    "normalize_classifier_chain",
    "register_classifier",
    "structural_file_tags",
    "unregister_classifier",
]
