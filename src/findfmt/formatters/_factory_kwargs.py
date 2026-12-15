"""Typed keyword-argument extraction helpers for `findfmt.formatters`."""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from findfmt.formatters.base import OutputFormat

__all__ = [
    "BaseFormatterKwargs",
    "DocumentFormatterKwargs",
    "TextFormatterKwargs",
    "VisualFormatterKwargs",
    "as_path",
    "as_str",
    "extract_document_kwargs",
    "extract_text_kwargs",
    "extract_visual_kwargs",
    "normalize_format_name",
    "resolve_indent",
]


class BaseFormatterKwargs(TypedDict):
    """Shared POSIX metadata and display-rendering keyword arguments."""

    show_permissions: bool
    show_user: bool
    show_group: bool
    show_inodes: bool
    show_device: bool
    show_size: bool
    human_readable: bool
    show_si: bool
    show_mtime: bool
    show_ctime: bool
    time_format: str | None
    classify: bool
    hide_control_chars: bool
    literal: bool
    quote_name: bool


class DocumentFormatterKwargs(BaseFormatterKwargs):
    """Keyword arguments accepted by XML and HTML document formatters."""

    accumulate_size: bool


class TextFormatterKwargs(BaseFormatterKwargs):
    """Keyword arguments accepted by `TextFormatter`."""

    hyperlink: bool
    hyperlink_schema: str
    hyperlink_authority: str | None


class VisualFormatterKwargs(DocumentFormatterKwargs):
    """Keyword arguments accepted by Rich table and tree formatters."""

    hyperlink: bool
    hyperlink_schema: str
    hyperlink_authority: str | None


def normalize_format_name(format_type: OutputFormat | str) -> str:
    """Normalize format argument to lowercase string value."""
    val = format_type.value if isinstance(format_type, OutputFormat) else str(format_type).lower().strip()
    if val == OutputFormat.MD.value:
        return OutputFormat.MARKDOWN.value

    if val == OutputFormat.NDJSON.value:
        return OutputFormat.JSONL.value

    return val


def resolve_indent(kwargs: dict[str, object], default: int = 2) -> int | None:
    """Extract integer indent or default."""
    indent = kwargs.get("indent", default)
    return indent if isinstance(indent, int) or indent is None else default


def as_str(val: object | None) -> str | None:
    """Cast non-None value to string."""
    return str(val) if val is not None else None


def as_path(val: object | None) -> Path | None:
    """Coerce a Path or str value to Path, pass through None, or raise TypeError."""
    if val is None:
        return None

    if isinstance(val, Path):
        return val

    if isinstance(val, str):
        return Path(val)

    msg = f"Expected Path, str, or None, got {type(val).__name__}"
    raise TypeError(msg)


def _extract_base_kwargs(kwargs: dict[str, object]) -> BaseFormatterKwargs:
    """Extract POSIX metadata and path-rendering kwargs shared across serializers."""
    time_fmt_raw = kwargs.get("time_format")
    time_fmt = str(time_fmt_raw) if time_fmt_raw is not None else None
    return {
        "show_permissions": bool(kwargs.get("show_permissions", False)),
        "show_user": bool(kwargs.get("show_user", False)),
        "show_group": bool(kwargs.get("show_group", False)),
        "show_inodes": bool(kwargs.get("show_inodes", False)),
        "show_device": bool(kwargs.get("show_device", False)),
        "show_size": bool(kwargs.get("show_size", False)),
        "human_readable": bool(kwargs.get("human_readable", False)),
        "show_si": bool(kwargs.get("show_si", False)),
        "show_mtime": bool(kwargs.get("show_mtime", False)),
        "show_ctime": bool(kwargs.get("show_ctime", False)),
        "time_format": time_fmt,
        "classify": bool(kwargs.get("classify", False)),
        "hide_control_chars": bool(kwargs.get("hide_control_chars", False)),
        "literal": bool(kwargs.get("literal", False)),
        "quote_name": bool(kwargs.get("quote_name", False)),
    }


def extract_document_kwargs(kwargs: dict[str, object]) -> DocumentFormatterKwargs:
    """Extract typed keyword arguments for XML and HTML formatters."""
    return {
        **_extract_base_kwargs(kwargs),
        "accumulate_size": bool(kwargs.get("accumulate_size", False)),
    }


def extract_text_kwargs(kwargs: dict[str, object]) -> TextFormatterKwargs:
    """Extract typed keyword arguments for `TextFormatter`."""
    schema_raw = kwargs.get("hyperlink_schema")
    schema = str(schema_raw) if schema_raw is not None else "file://"
    auth_raw = kwargs.get("hyperlink_authority")
    auth = str(auth_raw) if auth_raw is not None else None
    return {
        **_extract_base_kwargs(kwargs),
        "hyperlink": bool(kwargs.get("hyperlink", False)),
        "hyperlink_schema": schema,
        "hyperlink_authority": auth,
    }


def extract_visual_kwargs(kwargs: dict[str, object]) -> VisualFormatterKwargs:
    """Extract typed keyword arguments for Rich table and tree formatters."""
    schema_raw = kwargs.get("hyperlink_schema")
    schema = str(schema_raw) if schema_raw is not None else "file://"
    auth_raw = kwargs.get("hyperlink_authority")
    auth = str(auth_raw) if auth_raw is not None else None
    return {
        **extract_document_kwargs(kwargs),
        "hyperlink": bool(kwargs.get("hyperlink", False)),
        "hyperlink_schema": schema,
        "hyperlink_authority": auth,
    }
