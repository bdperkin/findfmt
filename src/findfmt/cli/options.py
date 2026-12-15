"""Typer command-line option definitions and metadata annotations."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from findfmt.cli import help as h
from findfmt.cli._options_meta import (
    OptConfig,
    OptDiagnostics,
    OptGenerateConfig,
    OptHelpAll,
    OptKnownTags,
    OptLocale,
    OptNoConfig,
    OptShowConfig,
    OptVerbose,
    OptVersion,
    generate_config_callback,
    help_all_callback,
    known_tags_callback,
    show_config_callback,
)
from findfmt.cli._options_output import (
    OptAbsolute,
    OptAnsiLines,
    OptClassify,
    OptColor,
    OptCp437,
    OptCsvSafe,
    OptCtime,
    OptDevice,
    OptDu,
    OptExitStatus,
    OptGroup,
    OptHideControlChars,
    OptHtml,
    OptHumanReadable,
    OptHyperlink,
    OptHyperlinkAuthority,
    OptHyperlinkSchema,
    OptInodes,
    OptIntro,
    OptJson,
    OptListTags,
    OptLiteral,
    OptMtime,
    OptNoIndent,
    OptNoLinks,
    OptOutput,
    OptOutputFormat,
    OptOutro,
    OptPager,
    OptPermissions,
    OptPrint0,
    OptQuoteName,
    OptRelative,
    OptSi,
    OptSize,
    OptSummary,
    OptTableStyle,
    OptTimeFormat,
    OptTitle,
    OptTree,
    OptUser,
    OptXml,
)
from findfmt.i18n import _

__all__ = [
    "OptAbsolute",
    "OptAllTags",
    "OptAllowOutsideRoot",
    "OptAnsiLines",
    "OptClassifier",
    "OptClassify",
    "OptColor",
    "OptConfig",
    "OptCp437",
    "OptCsvSafe",
    "OptCtime",
    "OptDevice",
    "OptDiagnostics",
    "OptDirsFirst",
    "OptDirsOnly",
    "OptDu",
    "OptExcludePattern",
    "OptExcludeTags",
    "OptExitStatus",
    "OptFileLimit",
    "OptFilesFirst",
    "OptFollowSymlinks",
    "OptFromFile",
    "OptGenerateConfig",
    "OptGitignoreFile",
    "OptGroup",
    "OptHelpAll",
    "OptHidden",
    "OptHideControlChars",
    "OptHtml",
    "OptHumanReadable",
    "OptHyperlink",
    "OptHyperlinkAuthority",
    "OptHyperlinkSchema",
    "OptIgnoreCase",
    "OptIgnoreFiles",
    "OptIgnoreTypes",
    "OptInodes",
    "OptIntro",
    "OptJson",
    "OptKnownTags",
    "OptListTags",
    "OptLiteral",
    "OptLocale",
    "OptMatchDirs",
    "OptMaxDepth",
    "OptMtime",
    "OptNoConfig",
    "OptNoIgnore",
    "OptNoIndent",
    "OptNoLinks",
    "OptOffline",
    "OptOneFileSystem",
    "OptOutput",
    "OptOutputFormat",
    "OptOutro",
    "OptPager",
    "OptPaths",
    "OptPattern",
    "OptPermissions",
    "OptPrint0",
    "OptPrune",
    "OptQuoteName",
    "OptRelative",
    "OptReverse",
    "OptShebang",
    "OptShowConfig",
    "OptSi",
    "OptSize",
    "OptSort",
    "OptSummary",
    "OptTableStyle",
    "OptTags",
    "OptTimeFormat",
    "OptTitle",
    "OptTree",
    "OptUnsorted",
    "OptUser",
    "OptVerbose",
    "OptVersion",
    "OptXml",
    "generate_config_callback",
    "help_all_callback",
    "known_tags_callback",
    "show_config_callback",
]
_PT = _("Tag Filtering")
_PC = _("Traversal Controls")
OptPaths = Annotated[list[Path] | None, typer.Argument(help=h.HELP_PATHS)]
OptTags = Annotated[
    list[str] | None,
    typer.Option("-t", "--type", "--tag", rich_help_panel=_PT, help=h.HELP_TAGS),
]
OptExcludeTags = Annotated[
    list[str] | None,
    typer.Option(
        "-e",
        "--exclude",
        "--exclude-tag",
        rich_help_panel=_PT,
        help=h.HELP_EXCLUDE_TAGS,
    ),
]
OptAllTags = Annotated[
    bool,
    typer.Option("--all-tags/--no-all-tags", rich_help_panel=_PT, help=h.HELP_ALL_TAGS),
]
OptClassifier = Annotated[
    list[str] | None,
    typer.Option("--classifier", rich_help_panel=_PT, help=h.HELP_CLASSIFIER),
]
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
    typer.Option("-d", "--dirs-only", rich_help_panel=_PC, help=h.HELP_DIRS_ONLY),
]
OptOneFileSystem = Annotated[
    bool,
    typer.Option(
        "-x",
        "--one-file-system",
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
    typer.Option("--filelimit", min=0, rich_help_panel=_PC, help=h.HELP_FILE_LIMIT),
]
OptPrune = Annotated[
    bool,
    typer.Option("--prune", rich_help_panel=_PC, help=h.HELP_PRUNE),
]
OptSort = Annotated[
    str | None,
    typer.Option("--sort", rich_help_panel=_PC, help=h.HELP_SORT),
]
OptReverse = Annotated[
    bool,
    typer.Option("-r", "--reverse", rich_help_panel=_PC, help=h.HELP_REVERSE),
]
OptUnsorted = Annotated[
    bool,
    typer.Option("-U", "--unsorted", rich_help_panel=_PC, help=h.HELP_UNSORTED),
]
OptDirsFirst = Annotated[
    bool,
    typer.Option(
        "--dirsfirst",
        "--group-directories-first",
        rich_help_panel=_PC,
        help=h.HELP_DIRS_FIRST,
    ),
]
OptFilesFirst = Annotated[
    bool,
    typer.Option("--filesfirst", rich_help_panel=_PC, help=h.HELP_FILES_FIRST),
]
