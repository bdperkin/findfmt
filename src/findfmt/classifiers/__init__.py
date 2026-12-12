"""Pluggable file classification backends, protocol types, and Tier 4 registry (#112)."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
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

_LAZY_ATTRS: dict[str, str] = {
    "BUILTIN_CLASSIFIERS": "findfmt.classifiers.protocol",
    "ClassificationOutcome": "findfmt.classifiers.protocol",
    "ClassifierBackend": "findfmt.classifiers.protocol",
    "ClassifierContext": "findfmt.classifiers.protocol",
    "CustomClassifier": "findfmt.classifiers.protocol",
    "DEFAULT_CLASSIFIERS": "findfmt.classifiers.protocol",
    "FILETYPE_HEADER_BYTES": "findfmt.classifiers.filetype_backend",
    "INFER_HEADER_BYTES": "findfmt.classifiers.infer_backend",
    "MIMETYPE_DETECTOR_HEADER_BYTES": "findfmt.classifiers.magic_rust_backends",
    "NATIVE_CLASSIFIERS": "findfmt.classifiers.protocol",
    "PUREMAGIC_MIN_PYTHON": "findfmt.classifiers.puremagic_backend",
    "TREE_MAGIC_HEADER_BYTES": "findfmt.classifiers.tree_magic_backend",
    "adjust_nt_tags": "findfmt.classifiers.protocol",
    "classify_with_file_format": "findfmt.classifiers.magic_rust_backends",
    "classify_with_filetype": "findfmt.classifiers.filetype_backend",
    "classify_with_infer": "findfmt.classifiers.infer_backend",
    "classify_with_magika": "findfmt.classifiers.magika_backend",
    "classify_with_mime_guess": "findfmt.classifiers.mimetypes_backend",
    "classify_with_mimetype_detector": "findfmt.classifiers.magic_rust_backends",
    "classify_with_mimetypes": "findfmt.classifiers.mimetypes_backend",
    "classify_with_puremagic": "findfmt.classifiers.puremagic_backend",
    "classify_with_tree_magic": "findfmt.classifiers.tree_magic_backend",
    "clear_classifiers": "findfmt.classifiers.registry",
    "ensure_classifier_chain_available": "findfmt.classifiers.registry",
    "ensure_filetype_available": "findfmt.classifiers.filetype_backend",
    "ensure_puremagic_available": "findfmt.classifiers.puremagic_backend",
    "finalize_custom_outcome": "findfmt.classifiers.protocol",
    "get_available_classifier_names": "findfmt.classifiers.registry",
    "get_custom_classifier": "findfmt.classifiers.registry",
    "get_registered_classifiers": "findfmt.classifiers.registry",
    "has_python_only_classifiers": "findfmt.classifiers.registry",
    "is_filetype_installed": "findfmt.classifiers.infer_backend",
    "is_puremagic_installed": "findfmt.classifiers.magic_rust_backends",
    "is_python_magika_installed": "findfmt.classifiers.magika_backend",
    "mime_tags_for_type": "findfmt.classifiers.protocol",
    "normalize_classifier_chain": "findfmt.classifiers.registry",
    "register_classifier": "findfmt.classifiers.registry",
    "structural_file_tags": "findfmt.classifiers.protocol",
    "unregister_classifier": "findfmt.classifiers.registry",
}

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


def __getattr__(name: str) -> object:
    """Lazily resolve classifier backend symbols on demand."""
    mod_name = _LAZY_ATTRS.get(name)
    if mod_name is not None:
        value = getattr(importlib.import_module(mod_name), name)
        globals()[name] = value
        return value

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    """Return module attributes including lazily exported classifier symbols."""
    return sorted({*globals(), *__all__})
