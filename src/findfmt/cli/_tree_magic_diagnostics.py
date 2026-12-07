"""Runtime diagnostics and fallback warnings for the optional ``tree_magic`` backend (#813)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import typer

from findfmt.core import get_tree_magic_status
from findfmt.exceptions import _sanitize_diagnostic_text as sanitize_diagnostic_text
from findfmt.i18n import _

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "emit_tree_magic_fallback_warning",
    "format_tree_magic_fallback_warning",
    "get_tree_magic_status_label",
]


def get_tree_magic_status_label() -> str:
    """Return localized runtime availability label for the ``tree_magic`` backend (#813)."""
    code, db_path = get_tree_magic_status()
    if code == "active":
        safe_db = sanitize_diagnostic_text(db_path or "")
        return _("active ({path})").format(path=safe_db)

    if code == "missing_db":
        return _("missing host shared-mime-info database")

    if code == "not_compiled":
        return _("not compiled (enable Cargo feature 'classifier-tree-magic')")

    return _("disabled (native extension inactive)")


def format_tree_magic_fallback_warning(classifiers: Sequence[str]) -> str | None:
    """Format a localized stderr warning when ``tree_magic`` falls back at runtime (#813)."""
    if "tree_magic" not in classifiers:
        return None

    code, _db_path = get_tree_magic_status()
    if code == "active":
        return None

    reasons = {
        "missing_db": _("no host FreeDesktop shared-mime-info database found"),
        "not_compiled": _("Cargo feature 'classifier-tree-magic' is not compiled in"),
        "disabled": _("native Rust extension is inactive"),
    }
    reason = reasons[code]
    if tuple(classifiers) == ("tree_magic",):
        return _(
            "Warning: classifier 'tree_magic' unavailable ({reason}); falling back to 'identify'.",
        ).format(
            reason=reason,
        )

    return _(
        "Warning: classifier 'tree_magic' unavailable ({reason}); skipping to next classifier in chain.",
    ).format(reason=reason)


def emit_tree_magic_fallback_warning(classifiers: Sequence[str]) -> None:
    """Emit a localized warning to stderr if ``tree_magic`` is requested while unavailable."""
    warning = format_tree_magic_fallback_warning(classifiers)
    if warning is not None:
        typer.echo(warning, err=True)
