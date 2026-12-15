"""CLI option validation and normalization helpers for ``findfmt.cli.config``."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import typer

from findfmt.classifiers.protocol import DEFAULT_CLASSIFIERS
from findfmt.classifiers.registry import (
    ensure_classifier_chain_available,
    normalize_classifier_chain,
)
from findfmt.cli.diagnostics import emit_cli_error
from findfmt.exceptions import (
    MissingClassifierDependencyError,
    UnsupportedClassifierError,
    UnsupportedClassifierRuntimeError,
    UnsupportedIgnoreSourceError,
)
from findfmt.i18n import _
from findfmt.ignore_registry import normalize_ignore_types
from findfmt.traversal.sorting import resolve_sort_key

if TYPE_CHECKING:
    from findfmt.models import SortKey

__all__ = ["validate_cli_options"]


def _validate_file_exists(file_path: Path | None, label: str) -> None:
    """Validate that specified file exists if provided."""
    if file_path is not None and not file_path.is_file():
        msg = _("Error: {label} '{path}' not found.").format(
            label=_(label),
            path=file_path,
        )
        typer.echo(msg, err=True)
        raise typer.Exit(code=2)


def _validate_ignore_files(ignore_files: list[Path] | None) -> None:
    """Validate that every configured external ignore file exists."""
    if ignore_files is None:
        return

    for file_path in ignore_files:
        _validate_file_exists(file_path, "Ignore file")


def _validate_utf8_file(file_path: Path | None, label: str) -> None:
    """Validate that specified file exists and is readable as UTF-8."""
    if file_path is None:
        return

    _validate_file_exists(file_path, label)
    try:
        file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        typer.echo(f"Error: Cannot read '{file_path}' as UTF-8: {err}", err=True)
        raise typer.Exit(code=2) from err


def _validate_format_conflicts(
    *,
    tree: bool,
    xml: bool,
    html: str | None,
    json: bool = False,
) -> None:
    """Ensure mutually exclusive output format flags are not combined."""
    active = [
        opt
        for opt, flag in (
            ("--tree", tree),
            ("-J/--json", json),
            ("-X/--xml", xml),
            ("-H/--html", html is not None),
        )
        if flag
    ]
    if len(active) > 1:
        typer.echo(
            _("Error: Conflicting format options: {options}.").format(
                options=", ".join(active),
            ),
            err=True,
        )
        raise typer.Exit(code=2)


def _validate_from_file(from_file: str | None) -> None:
    """Validate from-file path existence if not standard input."""
    if from_file is not None and from_file != "-":
        from_file_path = Path(from_file)
        if not from_file_path.is_file():
            typer.echo(
                _("Error: Input file '{path}' not found.").format(path=from_file),
                err=True,
            )
            raise typer.Exit(code=2)


def _resolve_cli_classifiers(classifier: list[str] | None) -> tuple[str, ...]:
    """Normalize CLI classifier list or exit with code 2 on unsupported or missing backends."""
    if classifier is None:
        return DEFAULT_CLASSIFIERS

    try:
        resolved = normalize_classifier_chain(classifier)
        ensure_classifier_chain_available(resolved)
    except (
        UnsupportedClassifierError,
        MissingClassifierDependencyError,
        UnsupportedClassifierRuntimeError,
    ) as err:
        emit_cli_error(err)
        raise typer.Exit(code=2) from err

    return resolved


def _resolve_cli_ignore_types(ignore_types: list[str] | None) -> tuple[str, ...]:
    """Normalize CLI ignore source names or exit with code 2 on unknown sources."""
    if ignore_types is None:
        return ()

    try:
        return normalize_ignore_types(ignore_types)
    except UnsupportedIgnoreSourceError as err:
        emit_cli_error(err)
        raise typer.Exit(code=2) from err


def _validate_ordering(*, dirs_first: bool, files_first: bool) -> None:
    """Ensure mutually exclusive directory/file ordering flags are not combined."""
    if dirs_first and files_first:
        typer.echo(
            _("Error: Cannot specify both --dirsfirst and --filesfirst."),
            err=True,
        )
        raise typer.Exit(code=2)


def validate_cli_options(  # noqa: PLR0913 - wide CLI/config signature
    *,
    gitignore_file: Path | None,
    ignore_files: list[Path] | None = None,
    sort: str | None,
    unsorted: bool,
    dirs_first: bool,
    files_first: bool,
    from_file: str | None = None,
    intro: Path | None = None,
    outro: Path | None = None,
    tree: bool = False,
    xml: bool = False,
    html: str | None = None,
    json: bool = False,
) -> SortKey:
    """Validate CLI flag combinations and return resolved canonical SortKey.

    Args:
        gitignore_file: Optional external gitignore file path.
        ignore_files: Optional external ignore file paths.
        sort: Optional sort criterion name string.
        unsorted: Whether raw unsorted mode flag is set.
        dirs_first: Whether directories first grouping is requested.
        files_first: Whether files first grouping is requested.
        from_file: Optional input file path or '-' for stdin.
        intro: Optional HTML template intro header fragment path.
        outro: Optional HTML template outro footer fragment path.
        tree: Whether tree format flag is active.
        xml: Whether XML format flag is active.
        html: Optional HTML base HREF string if active.
        json: Whether JSON format flag is active.

    Returns:
        Resolved canonical SortKey enum value.

    Raises:
        typer.Exit: On invalid argument values or conflicting options.
    """
    _validate_file_exists(gitignore_file, "Gitignore file")
    _validate_ignore_files(ignore_files)
    _validate_utf8_file(intro, "Intro file")
    _validate_utf8_file(outro, "Outro file")
    _validate_format_conflicts(tree=tree, xml=xml, html=html, json=json)
    _validate_from_file(from_file)
    _validate_ordering(dirs_first=dirs_first, files_first=files_first)
    try:
        return resolve_sort_key(sort, unsorted=unsorted)
    except ValueError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2) from e
