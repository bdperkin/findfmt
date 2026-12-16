"""Output-formatting Typer option definitions for ``findfmt.cli.options``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from findfmt.cli import help as h
from findfmt.formatters.base import OutputFormat
from findfmt.i18n import N_

__all__ = [
    "OptAbsolute",
    "OptAnsiLines",
    "OptClassify",
    "OptColor",
    "OptCp437",
    "OptCsvSafe",
    "OptCtime",
    "OptDevice",
    "OptDu",
    "OptExitStatus",
    "OptGroup",
    "OptHideControlChars",
    "OptHtml",
    "OptHumanReadable",
    "OptHyperlink",
    "OptHyperlinkAuthority",
    "OptHyperlinkSchema",
    "OptInodes",
    "OptIntro",
    "OptJson",
    "OptListTags",
    "OptLiteral",
    "OptMtime",
    "OptNoIndent",
    "OptNoLinks",
    "OptOutput",
    "OptOutputFormat",
    "OptOutro",
    "OptPager",
    "OptPermissions",
    "OptPrint0",
    "OptQuoteName",
    "OptRelative",
    "OptSi",
    "OptSize",
    "OptSummary",
    "OptTableStyle",
    "OptTimeFormat",
    "OptTitle",
    "OptTree",
    "OptUser",
    "OptXml",
]
_PO = N_("Output Formatting")
OptOutputFormat = Annotated[
    OutputFormat,
    typer.Option(
        "-f",
        "--format",
        case_sensitive=False,
        rich_help_panel=_PO,
        help=h.HELP_FORMAT,
    ),
]
OptOutput = Annotated[
    Path | None,
    typer.Option("-o", "--output", rich_help_panel=_PO, help=h.HELP_OUTPUT),
]
OptTree = Annotated[
    bool,
    typer.Option("--tree/--no-tree", rich_help_panel=_PO, help=h.HELP_TREE),
]
OptJson = Annotated[
    bool,
    typer.Option("-J", "--json/--no-json", rich_help_panel=_PO, help=h.HELP_JSON),
]
OptXml = Annotated[
    bool,
    typer.Option("-X", "--xml/--no-xml", rich_help_panel=_PO, help=h.HELP_XML),
]
OptHtml = Annotated[
    str | None,
    typer.Option("-H", "--html", rich_help_panel=_PO, help=h.HELP_HTML),
]
OptIntro = Annotated[
    Path | None,
    typer.Option("--intro", rich_help_panel=_PO, help=h.HELP_INTRO),
]
OptOutro = Annotated[
    Path | None,
    typer.Option("--outro", rich_help_panel=_PO, help=h.HELP_OUTRO),
]
OptTitle = Annotated[
    str | None,
    typer.Option("-T", "--title", rich_help_panel=_PO, help=h.HELP_TITLE),
]
OptNoLinks = Annotated[
    bool,
    typer.Option("--nolinks/--no-nolinks", rich_help_panel=_PO, help=h.HELP_NO_LINKS),
]
OptHyperlink = Annotated[
    bool,
    typer.Option(
        "--hyperlink/--no-hyperlink",
        rich_help_panel=_PO,
        help=h.HELP_HYPERLINK,
    ),
]
OptHyperlinkSchema = Annotated[
    str,
    typer.Option(
        "--hyperlink-schema",
        rich_help_panel=_PO,
        help=h.HELP_HYPERLINK_SCHEMA,
    ),
]
OptHyperlinkAuthority = Annotated[
    str | None,
    typer.Option(
        "--hyperlink-authority",
        rich_help_panel=_PO,
        help=h.HELP_HYPERLINK_AUTHORITY,
    ),
]
OptTableStyle = Annotated[
    str | None,
    typer.Option("--table-style", rich_help_panel=_PO, help=h.HELP_TABLE_STYLE),
]
OptCsvSafe = Annotated[
    bool,
    typer.Option("--csv-safe/--no-csv-safe", rich_help_panel=_PO, help=h.HELP_CSV_SAFE),
]
OptPager = Annotated[
    bool | None,
    typer.Option("--pager/--no-pager", rich_help_panel=_PO, help=h.HELP_PAGER),
]
OptNoIndent = Annotated[
    bool,
    typer.Option(
        "-i",
        "--no-indent/--indent",
        rich_help_panel=_PO,
        help=h.HELP_NO_INDENT,
    ),
]
OptAnsiLines = Annotated[
    bool,
    typer.Option(
        "-A",
        "--ansi-lines/--no-ansi-lines",
        rich_help_panel=_PO,
        help=h.HELP_ANSI_LINES,
    ),
]
OptCp437 = Annotated[
    bool,
    typer.Option("-S", "--cp437/--no-cp437", rich_help_panel=_PO, help=h.HELP_CP437),
]
OptColor = Annotated[
    bool | None,
    typer.Option("-C/-n", "--color/--no-color", rich_help_panel=_PO, help=h.HELP_COLOR),
]
OptAbsolute = Annotated[
    bool,
    typer.Option(
        "--absolute/--no-absolute",
        "--full-path/--no-full-path",
        rich_help_panel=_PO,
        help=h.HELP_ABSOLUTE,
    ),
]
OptRelative = Annotated[
    bool,
    typer.Option(
        "--relative/--no-relative",
        "--relative-path/--no-relative-path",
        rich_help_panel=_PO,
        help=h.HELP_RELATIVE,
    ),
]
OptPermissions = Annotated[
    bool,
    typer.Option(
        "-p",
        "--permissions/--no-permissions",
        rich_help_panel=_PO,
        help=h.HELP_PERMISSIONS,
    ),
]
OptUser = Annotated[
    bool,
    typer.Option("-u", "--user/--no-user", rich_help_panel=_PO, help=h.HELP_USER),
]
OptGroup = Annotated[
    bool,
    typer.Option("-g", "--group/--no-group", rich_help_panel=_PO, help=h.HELP_GROUP),
]
OptInodes = Annotated[
    bool,
    typer.Option("--inodes/--no-inodes", rich_help_panel=_PO, help=h.HELP_INODES),
]
OptDevice = Annotated[
    bool,
    typer.Option("--device/--no-device", rich_help_panel=_PO, help=h.HELP_DEVICE),
]
OptSize = Annotated[
    bool,
    typer.Option("--size/--no-size", rich_help_panel=_PO, help=h.HELP_SIZE),
]
OptHumanReadable = Annotated[
    bool,
    typer.Option(
        "-h",
        "--human-readable/--no-human-readable",
        rich_help_panel=_PO,
        help=h.HELP_HUMAN_READABLE,
    ),
]
OptSi = Annotated[
    bool,
    typer.Option("--si/--no-si", rich_help_panel=_PO, help=h.HELP_SI),
]
OptDu = Annotated[
    bool,
    typer.Option(
        "--du/--no-du",
        "--accumulate-size/--no-accumulate-size",
        rich_help_panel=_PO,
        help=h.HELP_DU,
    ),
]
OptMtime = Annotated[
    bool,
    typer.Option("-D", "--mtime/--no-mtime", rich_help_panel=_PO, help=h.HELP_MTIME),
]
OptCtime = Annotated[
    bool,
    typer.Option("--ctime/--no-ctime", rich_help_panel=_PO, help=h.HELP_CTIME),
]
OptTimeFormat = Annotated[
    str | None,
    typer.Option(
        "--time-format",
        "--timefmt",
        rich_help_panel=_PO,
        help=h.HELP_TIME_FORMAT,
    ),
]
OptClassify = Annotated[
    bool,
    typer.Option(
        "-F",
        "--classify/--no-classify",
        rich_help_panel=_PO,
        help=h.HELP_CLASSIFY,
    ),
]
OptHideControlChars = Annotated[
    bool,
    typer.Option(
        "-q",
        "--hide-control-chars/--no-hide-control-chars",
        rich_help_panel=_PO,
        help=h.HELP_HIDE_CONTROL_CHARS,
    ),
]
OptLiteral = Annotated[
    bool,
    typer.Option(
        "-N",
        "--literal/--no-literal",
        rich_help_panel=_PO,
        help=h.HELP_LITERAL,
    ),
]
OptQuoteName = Annotated[
    bool,
    typer.Option(
        "-Q",
        "--quote-name/--no-quote-name",
        rich_help_panel=_PO,
        help=h.HELP_QUOTE_NAME,
    ),
]
OptPrint0 = Annotated[
    bool,
    typer.Option("-0", "--print0/--no-print0", rich_help_panel=_PO, help=h.HELP_PRINT0),
]
OptListTags = Annotated[
    bool,
    typer.Option(
        "--list-tags/--no-list-tags",
        rich_help_panel=_PO,
        help=h.HELP_LIST_TAGS,
    ),
]
OptSummary = Annotated[
    bool,
    typer.Option(
        "-s",
        "--summary/--no-summary",
        rich_help_panel=_PO,
        help=h.HELP_SUMMARY,
    ),
]
OptExitStatus = Annotated[
    bool,
    typer.Option(
        "--exit-status/--no-exit-status",
        rich_help_panel=_PO,
        help=h.HELP_EXIT_STATUS,
    ),
]
