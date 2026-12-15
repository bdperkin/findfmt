"""Meta, diagnostics, locale, and configuration Typer option annotations."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from findfmt.cli import help as h
from findfmt.cli.diagnostics import (
    diagnostics_callback,
    generate_config_callback,
    show_config_callback,
    version_callback,
)
from findfmt.i18n import locale_callback

help_all_callback = h.help_all_callback
known_tags_callback = h.known_tags_callback
__all__ = [
    "OptConfig",
    "OptDiagnostics",
    "OptGenerateConfig",
    "OptHelpAll",
    "OptKnownTags",
    "OptLocale",
    "OptNoConfig",
    "OptShowConfig",
    "OptVerbose",
    "OptVersion",
    "generate_config_callback",
    "help_all_callback",
    "known_tags_callback",
    "show_config_callback",
]
OptKnownTags = Annotated[
    bool,
    typer.Option(
        "--known-tags",
        is_eager=True,
        callback=known_tags_callback,
        help=h.HELP_KNOWN_TAGS,
    ),
]
OptVerbose = Annotated[bool, typer.Option("--verbose", help=h.HELP_VERBOSE)]
OptDiagnostics = Annotated[
    bool,
    typer.Option(
        "--diagnostics",
        is_eager=True,
        callback=diagnostics_callback,
        help=h.HELP_DIAGNOSTICS,
    ),
]
OptVersion = Annotated[
    bool | None,
    typer.Option(
        "-v",
        "-V",
        "--version",
        is_eager=True,
        callback=version_callback,
        help=h.HELP_VERSION,
    ),
]
OptHelpAll = Annotated[
    bool,
    typer.Option(
        "--help-all",
        is_eager=True,
        callback=help_all_callback,
        help=h.HELP_HELP_ALL,
    ),
]
OptLocale = Annotated[
    str | None,
    typer.Option(
        "--locale",
        "--lang",
        is_eager=True,
        callback=locale_callback,
        help=h.HELP_LOCALE,
    ),
]
OptConfig = Annotated[Path | None, typer.Option("--config", help=h.HELP_CONFIG)]
OptNoConfig = Annotated[bool, typer.Option("--no-config", help=h.HELP_NO_CONFIG)]
OptShowConfig = Annotated[
    bool,
    typer.Option(
        "--show-config",
        help=h.HELP_SHOW_CONFIG,
    ),
]
OptGenerateConfig = Annotated[
    bool,
    typer.Option(
        "--generate-config",
        is_eager=True,
        callback=generate_config_callback,
        help=h.HELP_GENERATE_CONFIG,
    ),
]
