"""Structured data serializers (JSON, JSONL, YAML, IPYNB)."""

from __future__ import annotations

import importlib
import json
import re
import sys
from typing import TYPE_CHECKING, Any, TextIO

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

from findfmt.formatters.base import (
    Formatter,
    _configure_stream_surrogateescape,
    _write_text_safe,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from findfmt.models import FileInfo

__all__ = [
    "IpynbFormatter",
    "JsonFormatter",
    "JsonlFormatter",
    "YamlFormatter",
    "escape_surrogates",
]

_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")
_COMPACT_JSON_ENCODER = json.JSONEncoder(ensure_ascii=False)


def escape_surrogates(text: str) -> str:
    r"""Escape Unicode surrogates as \uXXXX for valid UTF-8/ASCII serialization.

    Args:
        text: String potentially containing surrogate code points (0xD800-0xDFFF).

    Returns:
        String with surrogates replaced by ASCII escape sequences.
    """
    if text.isascii() or not _SURROGATE_RE.search(text):
        return text

    return _SURROGATE_RE.sub(lambda match: f"\\u{ord(match.group(0)):04x}", text)


class JsonFormatter(Formatter):
    """Deterministic JSON array formatter with configurable indentation."""

    def __init__(
        self,
        *,
        absolute: bool = False,
        indent: int | None = 2,
        no_indent: bool = False,
    ) -> None:
        """Initialize JsonFormatter.

        Args:
            absolute: Whether to emit absolute paths.
            indent: Indentation spaces for pretty-printing, or None for compact.
            no_indent: Whether to suppress indentation and emit compact JSON.
        """
        super().__init__(absolute=absolute)
        self.indent = None if no_indent else indent
        self.no_indent = no_indent

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        """Format FileInfo objects into a deterministic JSON array.

        Args:
            files: Iterable of classified file objects.

        Returns:
            JSON array string ending with a newline.
        """
        records = [f.to_dict(absolute=self.absolute) for f in files]
        return escape_surrogates(json.dumps(records, indent=self.indent, ensure_ascii=False)) + "\n"

    @override
    def stream(self, files: Iterable[FileInfo], stream: TextIO) -> None:
        """Stream FileInfo records as a deterministic JSON array with bounded memory."""
        _configure_stream_surrogateescape(stream)
        wrote_any = False
        indent = self.indent
        encoder = (
            _COMPACT_JSON_ENCODER if indent is None else json.JSONEncoder(indent=indent, ensure_ascii=False)
        )
        pad = "" if indent is None else " " * indent
        newline_pad = "\n" + pad
        for file_info in files:
            raw_item = escape_surrogates(encoder.encode(file_info.to_dict(absolute=self.absolute)))
            if not wrote_any:
                _write_text_safe(stream, "[" if indent is None else "[\n")
                wrote_any = True
            else:
                _write_text_safe(stream, ", " if indent is None else ",\n")

            if indent is None:
                _write_text_safe(stream, raw_item)
            else:
                _write_text_safe(stream, pad + raw_item.replace("\n", newline_pad))

        _write_text_safe(stream, "[]\n" if not wrote_any else ("]\n" if indent is None else "\n]\n"))
        stream.flush()


class JsonlFormatter(Formatter):
    """Line-delimited JSON (NDJSON) record serializer for streaming pipelines."""

    def __init__(self, *, absolute: bool = False) -> None:
        """Initialize JsonlFormatter.

        Args:
            absolute: Whether to emit absolute paths.
        """
        super().__init__(absolute=absolute)

    def format_item(self, file_info: FileInfo) -> str:
        """Serialize a single FileInfo item to a compact JSON line.

        Args:
            file_info: Classified file information.

        Returns:
            Single line JSON string ending with a newline.
        """
        data = file_info.to_dict(absolute=self.absolute)
        return escape_surrogates(_COMPACT_JSON_ENCODER.encode(data)) + "\n"

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        """Format an iterable of FileInfo objects into line-delimited JSON.

        Args:
            files: Iterable of classified file objects.

        Returns:
            Concatenated JSON lines string.
        """
        return "".join(self.format_item(f) for f in files)

    @override
    def stream(self, files: Iterable[FileInfo], stream: TextIO) -> None:
        """Stream FileInfo records as JSON lines directly to the output stream.

        Args:
            files: Iterable of classified file objects.
            stream: Target text stream.
        """
        _configure_stream_surrogateescape(stream)
        for file_info in files:
            _write_text_safe(stream, self.format_item(file_info))

        stream.flush()


class YamlFormatter(Formatter):
    """Block-style YAML document serializer using PyYAML."""

    def __init__(
        self,
        *,
        absolute: bool = False,
        indent: int = 2,
        no_indent: bool = False,
    ) -> None:
        """Initialize YamlFormatter.

        Args:
            absolute: Whether to emit absolute paths.
            indent: Indentation spaces for nested YAML structures.
            no_indent: Whether to suppress indentation and emit compact YAML.
        """
        super().__init__(absolute=absolute)
        self.indent = 0 if no_indent else indent
        self.no_indent = no_indent

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        """Format FileInfo objects into a clean YAML document string.

        Args:
            files: Iterable of classified file objects.

        Returns:
            YAML document string ending with a newline.
        """
        yaml_mod = importlib.import_module("yaml")
        records = [f.to_dict(absolute=self.absolute) for f in files]
        return str(
            yaml_mod.safe_dump(
                records,
                sort_keys=False,
                indent=self.indent,
                allow_unicode=True,
                default_flow_style=False,
            ),
        )

    @override
    def stream(self, files: Iterable[FileInfo], stream: TextIO) -> None:
        """Stream FileInfo records as block-style YAML entries with bounded memory."""
        _configure_stream_surrogateescape(stream)
        yaml_mod = importlib.import_module("yaml")
        wrote_any = False
        for file_info in files:
            wrote_any = True
            chunk = str(
                yaml_mod.safe_dump(
                    [file_info.to_dict(absolute=self.absolute)],
                    sort_keys=False,
                    indent=self.indent,
                    allow_unicode=True,
                    default_flow_style=False,
                ),
            )
            _write_text_safe(stream, chunk)

        if not wrote_any:
            _write_text_safe(stream, "[]\n")

        stream.flush()


def _json_string_literal(payload: str) -> str:
    r"""Embed a JSON payload as a raw Python string literal.

    ``json.dumps`` escapes every double quote, so a raw triple-quoted literal can never
    be terminated early by the payload; the payload also always ends with ``]``, so the
    literal never ends on a backslash. The result can therefore be spliced into generated
    Python source and handed to ``json.loads`` without any quoting analysis.

    Args:
        payload: JSON text produced by :func:`json.dumps`.

    Returns:
        Raw triple-quoted Python string literal containing ``payload``.
    """
    return f'r"""{payload}"""'


class IpynbFormatter(Formatter):
    """Jupyter Notebook v4 JSON serializer pre-populated with analysis code."""

    def __init__(self, *, absolute: bool = False) -> None:
        """Initialize IpynbFormatter.

        Args:
            absolute: Whether to emit absolute paths.
        """
        super().__init__(absolute=absolute)

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        """Format FileInfo objects into a valid Jupyter Notebook v4 JSON string.

        Args:
            files: Iterable of classified file objects.

        Returns:
            Formatted Jupyter Notebook JSON string.
        """
        records = [f.to_dict(absolute=self.absolute) for f in files]
        manifest_literal = escape_surrogates(json.dumps(records, indent=2, ensure_ascii=False))

        cells: list[dict[str, Any]] = [
            {
                "cell_type": "markdown",
                "id": "intro",
                "metadata": {},
                "source": [
                    "# findfmt File Discovery Report\n",
                    "\n",
                    "Discovered files manifest generated by `findfmt`.\n",
                ],
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "id": "manifest-data",
                "metadata": {},
                "outputs": [],
                "source": (
                    "import json\n"
                    "import pandas as pd\n\n"
                    "# Discovered files manifest\n"
                    f"FILES = json.loads({_json_string_literal(manifest_literal)})\n\n"
                    "# Ingest into pandas DataFrame\n"
                    "df = pd.DataFrame(FILES)\n\n"
                    "# Optional: Ingest into polars DataFrame\n"
                    "# import polars as pl\n"
                    "# pl_df = pl.DataFrame(FILES)\n\n"
                    "df.head()\n"
                ).splitlines(keepends=True),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "id": "analysis",
                "metadata": {},
                "outputs": [],
                "source": (
                    "# Summary statistics\n"
                    'print(f"Total matched files: {len(df)}")\n'
                    'if not df.empty and "tags" in df.columns:\n'
                    '    print("\\nTop classification tags:")\n'
                    '    print(df.explode("tags")["tags"].value_counts().head(10))\n'
                    'if not df.empty and "mime_type" in df.columns:\n'
                    '    print("\\nTop MIME types:")\n'
                    '    print(df["mime_type"].value_counts().head(10))\n'
                ).splitlines(keepends=True),
            },
        ]

        notebook: dict[str, Any] = {
            "cells": cells,
            "metadata": {
                "language_info": {
                    "name": "python",
                    "version": "3",
                },
            },
            "nbformat": 4,
            "nbformat_minor": 5,
        }

        return escape_surrogates(json.dumps(notebook, indent=1, ensure_ascii=False)) + "\n"
