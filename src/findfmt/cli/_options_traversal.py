"""Traversal-control Typer option definitions for ``findfmt.cli.options``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from findfmt.cli import help as h
from findfmt.i18n import N_

__all__ = [
    "OptAllowOutsideRoot",
    "OptDirsFirst",
    "OptDirsOnly",
    "OptExcludePattern",
    "OptFileLimit",
    "OptFilesFirst",
    "OptFollowSymlinks",
    "OptFromFile",
    "OptGitignoreFile",
    "OptHidden",
    "OptIgnoreCase",
    "OptIgnoreFiles",
    "OptIgnoreTypes",
    "OptMatchDirs",
    "OptMaxDepth",
    "OptNoIgnore",
    "OptOffline",
    "OptOneFileSystem",
    "OptPattern",
    "OptPrune",
    "OptReverse",
    "OptShebang",
    "OptSort",
    "OptUnsorted",
]
_PC = N_("Traversal Controls")
OptPattern = Annotated[
    list[str] | None,
    typer.Option(
        "-P",
        "--pattern",
        "--include-pattern",
        rich_help_panel=_PC,
        help=h.HELP_PATTERN,
    ),
]
OptExcludePattern = Annotated[
    list[str] | None,
    typer.Option(
        "-I",
        "--exclude-pattern",
        rich_help_panel=_PC,
        help=h.HELP_EXCLUDE_PATTERN,
    ),
]
OptIgnoreCase = Annotated[
    bool,
    typer.Option(
        "--ignore-case/--no-ignore-case",
        rich_help_panel=_PC,
        help=h.HELP_IGNORE_CASE,
    ),
]
OptMatchDirs = Annotated[
    bool,
    typer.Option(
        "--match-dirs/--no-match-dirs",
        "--matchdirs/--no-matchdirs",
        rich_help_panel=_PC,
        help=h.HELP_MATCH_DIRS,
    ),
]
OptShebang = Annotated[
    str | None,
    typer.Option("--shebang", rich_help_panel=_PC, help=h.HELP_SHEBANG),
]
OptNoIgnore = Annotated[
    bool,
    typer.Option("--no-ignore/--ignore", rich_help_panel=_PC, help=h.HELP_NO_IGNORE),
]
OptGitignoreFile = Annotated[
    Path | None,
    typer.Option("--gitignore-file", rich_help_panel=_PC, help=h.HELP_GITIGNORE_FILE),
]
OptIgnoreTypes = Annotated[
    list[str] | None,
    typer.Option("--ignore-type", rich_help_panel=_PC, help=h.HELP_IGNORE_TYPE),
]
OptIgnoreFiles = Annotated[
    list[Path] | None,
    typer.Option("--ignore-file", rich_help_panel=_PC, help=h.HELP_IGNORE_FILE),
]
OptFromFile = Annotated[
    str | None,
    typer.Option(
        "--from-file",
        "--fromfile",
        rich_help_panel=_PC,
        help=h.HELP_FROM_FILE,
    ),
]
OptOffline = Annotated[
    bool,
    typer.Option("--offline", rich_help_panel=_PC, help=h.HELP_OFFLINE),
]
OptAllowOutsideRoot = Annotated[
    bool,
    typer.Option(
        "--allow-outside-root/--no-allow-outside-root",
        rich_help_panel=_PC,
        help=h.HELP_ALLOW_OUTSIDE_ROOT,
    ),
]
OptHidden = Annotated[
    bool,
    typer.Option(
        "-a",
        "--all/--no-all",
        "--hidden/--no-hidden",
        rich_help_panel=_PC,
        help=h.HELP_HIDDEN,
    ),
]
OptFollowSymlinks = Annotated[
    bool,
    typer.Option(
        "-l",
        "--follow-links/--no-follow-links",
        "--follow-symlinks/--no-follow-symlinks",
        "--symlinks/--no-symlinks",
        rich_help_panel=_PC,
        help=h.HELP_FOLLOW_SYMLINKS,
    ),
]
OptDirsOnly = Annotated[
    bool,
    typer.Option(
        "-d",
        "--dirs-only/--no-dirs-only",
        rich_help_panel=_PC,
        help=h.HELP_DIRS_ONLY,
    ),
]
OptOneFileSystem = Annotated[
    bool,
    typer.Option(
        "-x",
        "--one-file-system/--no-one-file-system",
        rich_help_panel=_PC,
        help=h.HELP_ONE_FILE_SYSTEM,
    ),
]
OptMaxDepth = Annotated[
    int | None,
    typer.Option(
        "-L",
        "--max-depth",
        min=0,
        rich_help_panel=_PC,
        help=h.HELP_MAX_DEPTH,
    ),
]
OptFileLimit = Annotated[
    int | None,
    typer.Option(
        "--filelimit",
        "--file-limit",
        min=0,
        rich_help_panel=_PC,
        help=h.HELP_FILE_LIMIT,
    ),
]
OptPrune = Annotated[
    bool,
    typer.Option("--prune/--no-prune", rich_help_panel=_PC, help=h.HELP_PRUNE),
]
OptSort = Annotated[
    str | None,
    typer.Option("--sort", rich_help_panel=_PC, help=h.HELP_SORT),
]
OptReverse = Annotated[
    bool,
    typer.Option(
        "-r",
        "--reverse/--no-reverse",
        rich_help_panel=_PC,
        help=h.HELP_REVERSE,
    ),
]
OptUnsorted = Annotated[
    bool,
    typer.Option(
        "-U",
        "--unsorted/--no-unsorted",
        rich_help_panel=_PC,
        help=h.HELP_UNSORTED,
    ),
]
OptDirsFirst = Annotated[
    bool,
    typer.Option(
        "--dirsfirst/--no-dirsfirst",
        "--dirs-first/--no-dirs-first",
        "--group-directories-first/--no-group-directories-first",
        rich_help_panel=_PC,
        help=h.HELP_DIRS_FIRST,
    ),
]
OptFilesFirst = Annotated[
    bool,
    typer.Option(
        "--filesfirst/--no-filesfirst",
        "--files-first/--no-files-first",
        rich_help_panel=_PC,
        help=h.HELP_FILES_FIRST,
    ),
]
