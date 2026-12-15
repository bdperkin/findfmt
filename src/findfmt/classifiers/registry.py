"""Tier 4 custom classifier registry and priority-chain normalization (#112)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from findfmt.classifiers.filetype_backend import ensure_filetype_available
from findfmt.classifiers.protocol import (
    BUILTIN_CLASSIFIERS,
    DEFAULT_CLASSIFIERS,
    NATIVE_CLASSIFIERS,
    ClassifierBackend,
)
from findfmt.classifiers.puremagic_backend import ensure_puremagic_available
from findfmt.exceptions import ConfigurationError, UnsupportedClassifierError

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from findfmt.classifiers.protocol import CustomClassifier

__all__ = [
    "clear_classifiers",
    "ensure_classifier_chain_available",
    "get_available_classifier_names",
    "get_custom_classifier",
    "get_registered_classifiers",
    "has_python_only_classifiers",
    "normalize_classifier_chain",
    "register_classifier",
    "unregister_classifier",
]
_CUSTOM_CLASSIFIERS: dict[str, CustomClassifier] = {}
_CLASSIFIER_ALIASES: dict[str, str] = {
    "file-format": ClassifierBackend.FILE_FORMAT.value,
    "mime-guess": ClassifierBackend.MIME_GUESS.value,
    "mimetype-detector": ClassifierBackend.MIMETYPE_DETECTOR.value,
    "tree-magic": ClassifierBackend.TREE_MAGIC.value,
    "tree-magic-mini": ClassifierBackend.TREE_MAGIC.value,
    "tree_magic_mini": ClassifierBackend.TREE_MAGIC.value,
}


def _normalize_name(name: str) -> str:
    """Normalize a classifier identifier by stripping whitespace, lowercasing, and resolving aliases."""
    cleaned = name.strip().lower()
    return _CLASSIFIER_ALIASES.get(cleaned, cleaned)


def register_classifier(
    name: str,
    classifier: CustomClassifier,
    *,
    replace: bool = False,
) -> str:
    """Register a Tier 4 custom Python classifier under ``name``.

    Args:
        name: Case-insensitive identifier for the custom classifier.
        classifier: Callable accepting a ``ClassifierContext`` and returning an outcome.
        replace: Whether to overwrite an existing custom classifier with the same name.

    Returns:
        Normalized lowercase classifier name.

    Raises:
        TypeError: If ``classifier`` is not callable.
        ConfigurationError: If ``name`` is empty, contains a comma, collides with a built-in
            backend, or is already registered without ``replace=True``.
    """
    if not callable(classifier):
        msg = "classifier must be callable"
        raise TypeError(msg)

    normalized = _normalize_name(name)
    if not normalized or "," in normalized:
        msg = f"Invalid classifier name: {name!r}"
        raise ConfigurationError(msg)

    if normalized in BUILTIN_CLASSIFIERS:
        msg = f"Cannot override built-in classifier backend: {normalized!r}"
        raise ConfigurationError(msg)

    if normalized in _CUSTOM_CLASSIFIERS and not replace:
        msg = f"Classifier {normalized!r} is already registered; pass replace=True to overwrite"
        raise ConfigurationError(msg)

    _CUSTOM_CLASSIFIERS[normalized] = classifier
    return normalized


def unregister_classifier(name: str) -> bool:
    """Remove a previously registered Tier 4 custom classifier by name.

    Returns:
        True if a registered classifier was removed, False otherwise.
    """
    return _CUSTOM_CLASSIFIERS.pop(_normalize_name(name), None) is not None


def clear_classifiers() -> None:
    """Remove all registered Tier 4 custom Python classifiers."""
    _CUSTOM_CLASSIFIERS.clear()


def get_registered_classifiers() -> dict[str, CustomClassifier]:
    """Return a shallow copy of currently registered Tier 4 custom classifiers."""
    return dict(_CUSTOM_CLASSIFIERS)


def get_custom_classifier(name: str) -> CustomClassifier | None:
    """Look up a registered Tier 4 custom classifier by name, or return None."""
    return _CUSTOM_CLASSIFIERS.get(_normalize_name(name))


def get_available_classifier_names() -> tuple[str, ...]:
    """Return sorted identifiers of all built-in and registered custom classifiers."""
    return tuple(sorted(BUILTIN_CLASSIFIERS | set(_CUSTOM_CLASSIFIERS)))


def _iter_raw_tokens(classifiers: Iterable[str] | str) -> list[str]:
    """Expand a string or iterable of comma-separated classifier strings into tokens."""
    items = [classifiers] if isinstance(classifiers, str) else list(classifiers)
    tokens: list[str] = []
    for item in items:
        tokens.extend(_normalize_name(part) for part in str(item).split(",") if part.strip())

    return tokens


def normalize_classifier_chain(
    classifiers: Iterable[str] | str | None,
) -> tuple[str, ...]:
    """Validate, normalize, and deduplicate a classifier backend or priority chain.

    Args:
        classifiers: Optional classifier name, comma-separated chain, or iterable of names.

    Returns:
        Ordered tuple of unique lowercase classifier names (defaults to ``('identify',)``).

    Raises:
        UnsupportedClassifierError: When an empty chain or unknown backend name is supplied.
    """
    if classifiers is None or classifiers == DEFAULT_CLASSIFIERS:
        return DEFAULT_CLASSIFIERS

    valid_names = get_available_classifier_names()
    valid_display = ", ".join(valid_names)
    tokens = _iter_raw_tokens(classifiers)
    if not tokens:
        raw_desc = classifiers if isinstance(classifiers, str) else ",".join(str(x) for x in classifiers)
        raise UnsupportedClassifierError(raw_desc, valid_display)

    allowed = set(valid_names)
    deduped: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token not in allowed:
            raise UnsupportedClassifierError(token, valid_display)

        if token not in seen:
            seen.add(token)
            deduped.append(token)

    return tuple(deduped)


def ensure_classifier_chain_available(classifiers: Sequence[str]) -> None:
    """Verify optional dependencies and runtime versions for every backend in ``classifiers``.

    Args:
        classifiers: Normalized sequence of classifier backend identifiers.

    Raises:
        MissingClassifierDependencyError: When an optional backend extra is missing.
        UnsupportedClassifierRuntimeError: When a backend requires a newer Python runtime.
    """
    if classifiers == DEFAULT_CLASSIFIERS:
        return

    if ClassifierBackend.FILETYPE.value in classifiers:
        ensure_filetype_available()

    if ClassifierBackend.PUREMAGIC.value in classifiers:
        ensure_puremagic_available()


def has_python_only_classifiers(
    classifiers: Sequence[str],
    custom_classifier: CustomClassifier | None = None,
) -> bool:
    """Return True when Tier 4 Python hooks or Python-only backends are active."""
    return custom_classifier is not None or any(name not in NATIVE_CLASSIFIERS for name in classifiers)
