"""CLI option validation and normalization helpers for ``findfmt.cli.config``."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal, NoReturn

import typer

from findfmt.classifiers.protocol import DEFAULT_CLASSIFIERS
from findfmt.classifiers.registry import (
    ensure_classifier_chain_available,
    normalize_classifier_chain,
)
from findfmt.cli._format_provenance import get_cli_format_flags
from findfmt.cli.diagnostics import emit_cli_error
from findfmt.exceptions import (
    MissingClassifierDependencyError,
    UnsupportedClassifierError,
    UnsupportedClassifierRuntimeError,
    UnsupportedIgnoreSourceError,
    _sanitize_diagnostic_text,
)
from findfmt.formatters.base import OutputFormat
from findfmt.i18n import N_, _
from findfmt.ignore_registry import normalize_ignore_types
from findfmt.traversal.sorting import resolve_sort_key

if TYPE_CHECKING:
    from findfmt.models import SortKey

__all__ = ["validate_cli_options"]
_FileLabel = Literal["Gitignore file", "Ignore file", "Intro file", "Outro file"]
_FILE_NOT_FOUND_TEMPLATES: dict[_FileLabel, str] = {
    "Gitignore file": N_("Error: Gitignore file '{path}' not found."),
    "Ignore file": N_("Error: Ignore file '{path}' not found."),
    "Intro file": N_("Error: Intro file '{path}' not found."),
    "Outro file": N_("Error: Outro file '{path}' not found."),
}


def _validate_file_exists(file_path: Path | None, label: _FileLabel) -> None:
    """Validate that specified file exists if provided."""
    if file_path is not None and not file_path.is_file():
        msg = _(_FILE_NOT_FOUND_TEMPLATES[label]).format(
            path=_sanitize_diagnostic_text(str(file_path)),
        )
        typer.echo(msg, err=True)
        raise typer.Exit(code=2)


def _validate_ignore_files(ignore_files: list[Path] | None) -> None:
    """Validate that every configured external ignore file exists."""
    if ignore_files is None:
        return

    for file_path in ignore_files:
        _validate_file_exists(file_path, "Ignore file")


def _validate_utf8_file(file_path: Path | None, label: _FileLabel) -> None:
    """Validate that specified file exists and is readable as UTF-8."""
    if file_path is None:
        return

    _validate_file_exists(file_path, label)
    try:
        file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        typer.echo(
            _("Error: Cannot read '{path}' as UTF-8: {error}").format(
                path=_sanitize_diagnostic_text(str(file_path)),
                error=_sanitize_diagnostic_text(str(err)),
            ),
            err=True,
        )
        raise typer.Exit(code=2) from err


def _emit_format_conflict(options: list[str]) -> NoReturn:
    """Emit a localized conflicting format options error and exit with code 2."""
    typer.echo(
        _("Error: Conflicting format options: {options}.").format(
            options=", ".join(options),
        ),
        err=True,
    )
    raise typer.Exit(code=2)


def _has_cli_format_mismatch(
    active_shortcuts: list[tuple[str, OutputFormat]],
    output_format: OutputFormat | str | None,
) -> bool:
    """Return True when active CLI format shortcuts conflict with explicit ``--format``."""
    if len(active_shortcuts) > 1:
        return True

    if output_format is None or not active_shortcuts:
        return False

    fmt_str = (
        output_format.value if isinstance(output_format, OutputFormat) else str(output_format).strip().lower()
    )
    return any(fmt.value != fmt_str for _, fmt in active_shortcuts)


def _validate_cli_format_shortcuts(
    active_shortcuts: list[tuple[str, OutputFormat]],
    *,
    has_cli_format: bool,
    output_format: OutputFormat | str | None,
) -> None:
    """Validate conflicts among explicitly supplied CLI format options."""
    if has_cli_format:
        if _has_cli_format_mismatch(active_shortcuts, output_format):
            _emit_format_conflict(["--format", *(opt for opt, _ in active_shortcuts)])

        return

    if len(active_shortcuts) > 1:
        _emit_format_conflict([opt for opt, _ in active_shortcuts])


def _validate_format_conflicts(  # noqa: PLR0913 - wide CLI/config signature
    *,
    tree: bool,
    xml: bool,
    html: str | None,
    json: bool = False,
    output_format: OutputFormat | str | None = None,
    cli_format_flags: frozenset[str] = frozenset(),
) -> None:
    """Ensure mutually exclusive output format flags are not combined at the same precedence layer."""
    shortcuts: tuple[tuple[str, str, bool, OutputFormat], ...] = (
        ("tree", "--tree", tree, OutputFormat.TREE),
        ("json", "-J/--json", json, OutputFormat.JSON),
        ("xml", "-X/--xml", xml, OutputFormat.XML),
        ("html", "-H/--html", html is not None, OutputFormat.HTML),
    )
    if cli_format_flags:
        active_shortcuts = [
            (opt, fmt) for key, opt, flag, fmt in shortcuts if key in cli_format_flags and flag
        ]
        if "output_format" in cli_format_flags or active_shortcuts:
            _validate_cli_format_shortcuts(
                active_shortcuts,
                has_cli_format="output_format" in cli_format_flags,
                output_format=output_format,
            )
            return

    active = [opt for _key, opt, flag, _fmt in shortcuts if flag]
    if len(active) > 1:
        _emit_format_conflict(active)


def _validate_from_file(from_file: str | None) -> None:
    """Validate from-file path existence if not standard input."""
    if from_file is not None and from_file != "-":
        from_file_path = Path(from_file)
        if not from_file_path.is_file():
            typer.echo(
                _("Error: Input file '{path}' not found.").format(
                    path=_sanitize_diagnostic_text(from_file),
                ),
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
    _validate_format_conflicts(
        tree=tree,
        xml=xml,
        html=html,
        json=json,
        cli_format_flags=get_cli_format_flags(),
    )
    _validate_from_file(from_file)
    _validate_ordering(dirs_first=dirs_first, files_first=files_first)
    try:
        return resolve_sort_key(sort, unsorted=unsorted)
    except ValueError as e:
        emit_cli_error(e)
        raise typer.Exit(code=2) from e
