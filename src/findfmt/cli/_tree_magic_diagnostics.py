"""Runtime diagnostics and fallback warnings for optional Rust classifier backends (#812-#814)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

import typer

from findfmt.classifiers.magic_rust_backends import is_puremagic_installed
from findfmt.classifiers.magika_backend import is_python_magika_installed
from findfmt.core import (
    get_file_format_status,
    get_magika_status,
    get_mimetype_detector_status,
    get_tree_magic_status,
)
from findfmt.exceptions import _sanitize_diagnostic_text as sanitize_diagnostic_text
from findfmt.i18n import _

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "emit_optional_backend_warnings",
    "emit_tree_magic_fallback_warning",
    "format_magic_rust_fallback_warnings",
    "format_tree_magic_fallback_warning",
    "get_file_format_status_label",
    "get_magika_status_label",
    "get_mimetype_detector_status_label",
    "get_tree_magic_status_label",
]


def _format_feature_status_label(
    code: Literal["active", "not_compiled", "disabled"],
    cargo_feature: str,
) -> str:
    """Format a localized diagnostic status label for a Cargo-gated Rust classifier."""
    if code == "active":
        return _("active")

    if code == "not_compiled":
        return _("not compiled (enable Cargo feature '{feature}')").format(
            feature=cargo_feature,
        )

    return _("disabled (native extension inactive)")


def get_file_format_status_label() -> str:
    """Return localized runtime availability label for the ``file_format`` backend (#812)."""
    return _format_feature_status_label(
        get_file_format_status(),
        "classifier-file-format",
    )


def get_mimetype_detector_status_label() -> str:
    """Return localized runtime availability label for the ``mimetype_detector`` backend (#812)."""
    return _format_feature_status_label(
        get_mimetype_detector_status(),
        "classifier-mimetype-detector",
    )


def get_magika_status_label() -> str:
    """Return localized runtime availability label for the ``magika`` backend (#814)."""
    code = get_magika_status()
    if code == "active":
        return _("active")

    if is_python_magika_installed():
        return _("active (Python magika fallback)")

    return _format_feature_status_label(code, "classifier-magika")


def get_tree_magic_status_label() -> str:
    """Return localized runtime availability label for the ``tree_magic`` backend (#813)."""
    code, db_path = get_tree_magic_status()
    if code == "active":
        safe_db = sanitize_diagnostic_text(db_path or "")
        return _("active ({path})").format(path=safe_db)

    if code == "missing_db":
        return _("missing host shared-mime-info database")

    return _format_feature_status_label(code, "classifier-tree-magic")


def format_magic_rust_fallback_warnings(classifiers: Sequence[str]) -> list[str]:
    """Format localized stderr warnings when optional Cargo-gated backends degrade (#812, #814)."""
    specs = (
        (
            "file_format",
            "classifier-file-format",
            get_file_format_status,
            is_puremagic_installed,
        ),
        (
            "mimetype_detector",
            "classifier-mimetype-detector",
            get_mimetype_detector_status,
            is_puremagic_installed,
        ),
        ("magika", "classifier-magika", get_magika_status, is_python_magika_installed),
    )
    warnings: list[str] = []
    chain_tuple = tuple(classifiers)
    for backend, cargo_feature, status_fn, has_py_fallback in specs:
        if backend not in chain_tuple:
            continue

        code = status_fn()
        if code == "active" or has_py_fallback():
            continue

        reason = (
            _("Cargo feature '{feature}' is not compiled in").format(
                feature=cargo_feature,
            )
            if code == "not_compiled"
            else _("native Rust extension is inactive")
        )
        if chain_tuple == (backend,):
            warnings.append(
                _(
                    "Warning: classifier '{backend}' unavailable ({reason}); falling back to 'identify'.",
                ).format(backend=backend, reason=reason),
            )
        else:
            warnings.append(
                _(
                    "Warning: classifier '{backend}' unavailable ({reason}); "
                    "skipping to next classifier in chain.",
                ).format(backend=backend, reason=reason),
            )

    return warnings


def format_tree_magic_fallback_warning(classifiers: Sequence[str]) -> str | None:
    """Format a localized stderr warning when ``tree_magic`` falls back at runtime (#813)."""
    if "tree_magic" not in classifiers:
        return None

    code, _db_path = get_tree_magic_status()
    if code == "active":
        return None

    reasons = {
        "missing_db": _("no host FreeDesktop shared-mime-info database found"),
        "not_compiled": _("Cargo feature '{feature}' is not compiled in").format(
            feature="classifier-tree-magic",
        ),
        "disabled": _("native Rust extension is inactive"),
    }
    reason = reasons[code]
    if tuple(classifiers) == ("tree_magic",):
        return _(
            "Warning: classifier 'tree_magic' unavailable ({reason}); falling back to 'identify'.",
        ).format(reason=reason)

    return _(
        "Warning: classifier 'tree_magic' unavailable ({reason}); skipping to next classifier in chain.",
    ).format(reason=reason)


def emit_tree_magic_fallback_warning(classifiers: Sequence[str]) -> None:
    """Emit a localized warning to stderr if ``tree_magic`` is requested while unavailable."""
    warning = format_tree_magic_fallback_warning(classifiers)
    if warning is not None:
        typer.echo(warning, err=True)


def emit_optional_backend_warnings(classifiers: Sequence[str]) -> None:
    """Emit localized stderr warnings for any degraded optional Rust classifier backends."""
    for warning in format_magic_rust_fallback_warnings(classifiers):
        typer.echo(warning, err=True)

    emit_tree_magic_fallback_warning(classifiers)
