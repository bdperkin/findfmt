"""Output formatting engines for findfmt."""

from __future__ import annotations

from typing import TYPE_CHECKING

from findfmt.exceptions import UnsupportedBoxStyleError
from findfmt.formatters._factory import (
    create_delimited_formatter,
    create_document_formatter,
    create_markup_formatter,
    create_structured_formatter,
    create_text_formatter,
)
from findfmt.formatters._factory_kwargs import (
    extract_visual_kwargs,
    normalize_format_name,
)
from findfmt.formatters.base import (
    TABLE_FIELD_NAMES,
    Formatter,
    OutputFormat,
    UnsupportedFormatError,
    write_stream_safe,
)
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
from findfmt.formatters.xml_formatter import XmlFormatter

if TYPE_CHECKING:
    from findfmt.formatters.visual import RichTableFormatter, RichTreeFormatter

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
        delimiter: Optional delimiter string (for text/csv format).
        **kwargs: Extra formatter configuration arguments.

    Returns:
        Configured Formatter instance.

    Raises:
        UnsupportedFormatError: If format_type is not a recognized output format.
    """
    fmt_str = normalize_format_name(format_type)

    if delimiter is not None:
        kwargs["delimiter"] = delimiter

    if fmt_str == OutputFormat.TEXT.value:
        return create_text_formatter(
            absolute=absolute,
            show_tags=show_tags,
            delimiter=delimiter,
            kwargs=kwargs,
        )

    visual = _create_visual_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if visual is not None:
        return visual

    record_delim = delimiter if delimiter is not None else "\n"
    delimited = create_delimited_formatter(
        fmt_str,
        absolute=absolute,
        record_delimiter=record_delim,
        kwargs=kwargs,
    )
    if delimited is not None:
        return delimited

    markup = create_markup_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if markup is not None:
        return markup

    structured = create_structured_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if structured is not None:
        return structured

    document = create_document_formatter(fmt_str, absolute=absolute, kwargs=kwargs)
    if document is not None:
        return document

    valid_formats = ", ".join(f.value for f in OutputFormat)
    raise UnsupportedFormatError(str(format_type), valid_formats)


def __getattr__(name: str) -> type[Formatter]:
    """Lazily resolve Rich visual formatters on module attribute access."""
    if name == "RichTableFormatter":
        from findfmt.formatters.visual import RichTableFormatter

        return RichTableFormatter

    if name == "RichTreeFormatter":
        from findfmt.formatters.visual import RichTreeFormatter

        return RichTreeFormatter

    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)
