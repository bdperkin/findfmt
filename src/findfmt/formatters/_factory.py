"""Non-visual formatter construction builders for `findfmt.formatters`."""

from __future__ import annotations

import csv

from findfmt.formatters._factory_kwargs import (
    as_path,
    as_str,
    extract_document_kwargs,
    extract_text_kwargs,
    resolve_indent,
)
from findfmt.formatters.base import Formatter, OutputFormat
from findfmt.formatters.delimited import (
    CsvFormatter,
    CsvTableFormatter,
    TsvFormatter,
)
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.markup import MarkdownFormatter, RstFormatter
from findfmt.formatters.structured import (
    IpynbFormatter,
    JsonFormatter,
    JsonlFormatter,
    YamlFormatter,
)
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.xml_formatter import XmlFormatter

__all__ = [
    "create_delimited_formatter",
    "create_document_formatter",
    "create_markup_formatter",
    "create_structured_formatter",
    "create_text_formatter",
]


def create_structured_formatter(
    fmt_str: str,
    *,
    absolute: bool,
    kwargs: dict[str, object],
) -> Formatter | None:
    """Instantiate structured formatter if matched."""
    no_indent = bool(kwargs.get("no_indent", False))
    if fmt_str == OutputFormat.JSON.value:
        return JsonFormatter(
            absolute=absolute,
            indent=resolve_indent(kwargs, 2),
            no_indent=no_indent,
        )

    if fmt_str == OutputFormat.JSONL.value:
        return JsonlFormatter(absolute=absolute)

    if fmt_str == OutputFormat.YAML.value:
        indent_val = resolve_indent(kwargs, 2)
        indent_int = indent_val if isinstance(indent_val, int) else 2
        return YamlFormatter(absolute=absolute, indent=indent_int, no_indent=no_indent)

    if fmt_str == OutputFormat.IPYNB.value:
        return IpynbFormatter(absolute=absolute)

    return None


def create_document_formatter(
    fmt_str: str,
    *,
    absolute: bool,
    kwargs: dict[str, object],
) -> Formatter | None:
    """Instantiate XML or HTML document serializer if matched."""
    if fmt_str == OutputFormat.XML.value:
        common = extract_document_kwargs(kwargs)
        return XmlFormatter(
            absolute=absolute,
            no_indent=bool(kwargs.get("no_indent", False)),
            **common,
        )

    if fmt_str == OutputFormat.HTML.value:
        common = extract_document_kwargs(kwargs)
        return HtmlFormatter(
            absolute=absolute,
            base_href=as_str(kwargs.get("base_href")),
            title=as_str(kwargs.get("title")),
            intro=as_str(kwargs.get("intro")),
            intro_file=as_path(kwargs.get("intro_file")),
            outro=as_str(kwargs.get("outro")),
            outro_file=as_path(kwargs.get("outro_file")),
            no_links=bool(kwargs.get("no_links", False)),
            no_indent=bool(kwargs.get("no_indent", False)),
            **common,
        )

    return None


def create_delimited_formatter(
    fmt_str: str,
    *,
    absolute: bool,
    record_delimiter: str,
    kwargs: dict[str, object],
) -> Formatter | None:
    r"""Instantiate delimited formatter if matched."""
    lineterminator = "\0" if record_delimiter == "\0" else "\n"
    csv_safe = bool(kwargs.get("csv_safe", False))

    if fmt_str == OutputFormat.CSV.value:
        csv_delim = kwargs.get("delimiter", ",")
        if csv_delim in {"\n", "\0"}:
            csv_delim = ","

        delim_str = str(csv_delim)
        quoting = kwargs.get("quoting", csv.QUOTE_MINIMAL)
        quoting_int = int(quoting) if isinstance(quoting, int) else csv.QUOTE_MINIMAL
        return CsvFormatter(
            absolute=absolute,
            delimiter=delim_str,
            quoting=quoting_int,
            lineterminator=lineterminator,
            csv_safe=csv_safe,
        )

    if fmt_str == OutputFormat.TSV.value:
        return TsvFormatter(
            absolute=absolute,
            lineterminator=lineterminator,
            csv_safe=csv_safe,
        )

    if fmt_str == OutputFormat.CSV_TABLE.value:
        style = kwargs.get("table_style", "rounded")
        style_str = style if isinstance(style, str) else "rounded"
        color_raw = kwargs.get("force_color")
        color = color_raw if isinstance(color_raw, bool) else None
        return CsvTableFormatter(
            absolute=absolute,
            table_style=style_str,
            force_color=color,
            csv_safe=csv_safe,
        )

    return None


def create_markup_formatter(
    fmt_str: str,
    *,
    absolute: bool,
    kwargs: dict[str, object],
) -> Formatter | None:
    """Instantiate markup table formatter if matched."""
    if fmt_str == OutputFormat.MARKDOWN.value:
        return MarkdownFormatter(
            absolute=absolute,
            no_indent=bool(kwargs.get("no_indent", False)),
        )

    if fmt_str == OutputFormat.RST.value:
        style = kwargs.get("table_style", "grid")
        style_str = str(style) if isinstance(style, str) else "grid"
        return RstFormatter(absolute=absolute, table_style=style_str)

    return None


def create_text_formatter(
    *,
    absolute: bool,
    show_tags: bool,
    delimiter: str | None,
    kwargs: dict[str, object],
) -> TextFormatter:
    """Instantiate text formatter."""
    delim = delimiter if delimiter is not None else "\n"
    common = extract_text_kwargs(kwargs)
    return TextFormatter(
        absolute=absolute,
        show_tags=show_tags,
        delimiter=delim,
        **common,
    )
