"""Output formatting engines for findfmt."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from findfmt.formatters._factory_kwargs import (
    extract_visual_kwargs,
    normalize_format_name,
)
from findfmt.formatters.base import OutputFormat, UnsupportedFormatError

if TYPE_CHECKING:
    from findfmt.exceptions import UnsupportedBoxStyleError
    from findfmt.formatters.base import TABLE_FIELD_NAMES, Formatter, write_stream_safe
    from findfmt.formatters.delimited import (
        FORMULA_TRIGGER_CHARS,
        CsvFormatter,
        CsvTableFormatter,
        TsvFormatter,
        sanitize_csv_cell,
    )
    from findfmt.formatters.html_formatter import HtmlFormatter
    from findfmt.formatters.markup import (
        MarkdownFormatter,
        RstFormatter,
        UnsupportedTableStyleError,
    )
    from findfmt.formatters.structured import (
        IpynbFormatter,
        JsonFormatter,
        JsonlFormatter,
        YamlFormatter,
    )
    from findfmt.formatters.text import TextFormatter
    from findfmt.formatters.visual import RichTableFormatter, RichTreeFormatter
    from findfmt.formatters.xml_formatter import XmlFormatter

_LAZY_ATTRS: dict[str, str] = {
    "CsvFormatter": "findfmt.formatters.delimited",
    "CsvTableFormatter": "findfmt.formatters.delimited",
    "FORMULA_TRIGGER_CHARS": "findfmt.formatters.delimited",
    "Formatter": "findfmt.formatters.base",
    "HtmlFormatter": "findfmt.formatters.html_formatter",
    "IpynbFormatter": "findfmt.formatters.structured",
    "JsonFormatter": "findfmt.formatters.structured",
    "JsonlFormatter": "findfmt.formatters.structured",
    "MarkdownFormatter": "findfmt.formatters.markup",
    "RichTableFormatter": "findfmt.formatters.visual",
    "RichTreeFormatter": "findfmt.formatters.visual",
    "RstFormatter": "findfmt.formatters.markup",
    "TABLE_FIELD_NAMES": "findfmt.formatters.base",
    "TextFormatter": "findfmt.formatters.text",
    "TsvFormatter": "findfmt.formatters.delimited",
    "UnsupportedBoxStyleError": "findfmt.exceptions",
    "UnsupportedTableStyleError": "findfmt.formatters.markup",
    "XmlFormatter": "findfmt.formatters.xml_formatter",
    "YamlFormatter": "findfmt.formatters.structured",
    "sanitize_csv_cell": "findfmt.formatters.delimited",
    "write_stream_safe": "findfmt.formatters.base",
}
__all__ = [
    "FORMULA_TRIGGER_CHARS",
    "TABLE_FIELD_NAMES",
    "CsvFormatter",
    "CsvTableFormatter",
    "Formatter",
    "HtmlFormatter",
    "IpynbFormatter",
    "JsonFormatter",
    "JsonlFormatter",
    "MarkdownFormatter",
    "OutputFormat",
    "RichTableFormatter",
    "RichTreeFormatter",
    "RstFormatter",
    "TextFormatter",
    "TsvFormatter",
    "UnsupportedBoxStyleError",
    "UnsupportedFormatError",
    "UnsupportedTableStyleError",
    "XmlFormatter",
    "YamlFormatter",
    "get_formatter",
    "sanitize_csv_cell",
    "write_stream_safe",
]


def _create_visual_formatter(
    fmt_str: str,
    *,
    absolute: bool,
    kwargs: dict[str, object],
) -> Formatter | None:
    """Instantiate Rich visual formatter lazily if matched."""
    force_color_raw = kwargs.get("force_color")
    force_color = force_color_raw if isinstance(force_color_raw, bool) else None
    common = extract_visual_kwargs(kwargs)
    if fmt_str == OutputFormat.TABLE.value:
        from findfmt.formatters.visual import RichTableFormatter

        default_style = "cp437" if kwargs.get("cp437") else "rounded"
        style = kwargs.get("table_style", default_style)
        style_str = str(style) if isinstance(style, str) else default_style
        return RichTableFormatter(
            absolute=absolute,
            table_style=style_str,
            force_color=force_color,
            **common,
        )

    if fmt_str == OutputFormat.TREE.value:
        from findfmt.formatters.visual import RichTreeFormatter

        return RichTreeFormatter(
            absolute=absolute,
            force_color=force_color,
            no_indent=bool(kwargs.get("no_indent", False)),
            ansi_lines=bool(kwargs.get("ansi_lines", False)),
            cp437=bool(kwargs.get("cp437", False)),
            **common,
        )

    return None


def get_formatter(
    format_type: OutputFormat | str,
    *,
    absolute: bool = False,
    show_tags: bool = False,
    delimiter: str | None = None,
    **kwargs: object,
) -> Formatter:
    """Retrieve the appropriate formatter instance for the given format.

    Args:
        format_type: Requested output format enum or string name.
        absolute: Whether to emit absolute paths.
        show_tags: Whether to display tags (for text format).
        delimiter: Optional delimiter string (for text, csv, and tsv formats).
        **kwargs: Extra formatter configuration arguments.

    Returns:
        Configured Formatter instance.

    Raises:
        UnsupportedFormatError: If format_type is not a recognized output format.
        UnsupportedBoxStyleError: If table/csv-table box_style or table_style is invalid.
        UnsupportedTableStyleError: If rst table_style is invalid.
        FindFmtError: If html base_href or intro_file/outro_file validation fails.
        TypeError: If intro_file/outro_file is neither a Path nor str.
    """
    fmt_str = normalize_format_name(format_type)
    if delimiter is not None:
        kwargs["delimiter"] = delimiter

    factory = importlib.import_module("findfmt.formatters._factory")
    if fmt_str == OutputFormat.TEXT.value:
        return factory.create_text_formatter(
            absolute=absolute,
            show_tags=show_tags,
            delimiter=delimiter,
            kwargs=kwargs,
        )

    visual = _create_visual_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if visual is not None:
        return visual

    record_delim = delimiter if delimiter is not None else "\n"
    delimited = factory.create_delimited_formatter(
        fmt_str,
        absolute=absolute,
        record_delimiter=record_delim,
        kwargs=kwargs,
    )
    if delimited is not None:
        return delimited

    markup = factory.create_markup_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if markup is not None:
        return markup

    structured = factory.create_structured_formatter(
        fmt_str,
        absolute=absolute,
        kwargs=kwargs,
    )
    if structured is not None:
        return structured

    document = factory.create_document_formatter(
        fmt_str,
        absolute=absolute,
        kwargs=kwargs,
    )
    if document is not None:
        return document

    valid_formats = ", ".join(f.value for f in OutputFormat)
    raise UnsupportedFormatError(str(format_type), valid_formats)


def __getattr__(name: str) -> object:
    """Lazily resolve formatter classes and helpers on module attribute access."""
    mod_name = _LAZY_ATTRS.get(name)
    if mod_name is not None:
        value = getattr(importlib.import_module(mod_name), name)
        globals()[name] = value
        return value

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def __dir__() -> list[str]:
    """Return module attributes including lazily exported formatter symbols."""
    return sorted({*globals(), *__all__})
