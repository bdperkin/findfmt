"""Structured data serializers (JSON, JSONL, YAML, IPYNB)."""

from __future__ import annotations

import functools
import importlib
import json
import re
import sys
from typing import TYPE_CHECKING, TextIO

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

from findfmt.formatters._ipynb_helpers import build_notebook_payload
from findfmt.formatters.base import (
    Formatter,
    _configure_stream_surrogateescape,
    _write_text_safe,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    import yaml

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
        return (
            escape_surrogates(
                json.dumps(records, indent=self.indent, ensure_ascii=False),
            )
            + "\n"
        )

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
            raw_item = escape_surrogates(
                encoder.encode(file_info.to_dict(absolute=self.absolute)),
            )
            if not wrote_any:
                _write_text_safe(stream, "[" if indent is None else "[\n")
                wrote_any = True
            else:
                _write_text_safe(stream, ", " if indent is None else ",\n")

            if indent is None:
                _write_text_safe(stream, raw_item)
            else:
                _write_text_safe(stream, pad + raw_item.replace("\n", newline_pad))

        _write_text_safe(
            stream,
            "[]\n" if not wrote_any else ("]\n" if indent is None else "\n]\n"),
        )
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


_YAML_LINEBREAK_CHARS: tuple[str, ...] = ("\n", "\r", "\x85", "\u2028", "\u2029")


@functools.lru_cache(maxsize=1)
def _get_compact_yaml_dumper() -> type[object]:
    """Build a SafeDumper subclass that double-quotes multiline scalars onto one line."""
    yaml_mod = importlib.import_module("yaml")

    class _CompactFlowDumper(yaml_mod.SafeDumper):
        """Flow-style YAML SafeDumper keeping multiline strings single-line."""

    def _represent_str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
        """Double-quote multiline scalars so compact YAML stays single-line."""
        if any(ch in value for ch in _YAML_LINEBREAK_CHARS):
            return dumper.represent_scalar("tag:yaml.org,2002:str", value, style='"')

        return dumper.represent_scalar("tag:yaml.org,2002:str", value)

    _CompactFlowDumper.add_representer(str, _represent_str)
    return _CompactFlowDumper


class YamlFormatter(Formatter):
    """YAML document serializer (block style by default, compact flow style when ``no_indent=True``)."""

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

    def _dump_flow_record(self, file_info: FileInfo) -> str:
        """Serialize a single record as compact single-line flow-style YAML."""
        yaml_mod = importlib.import_module("yaml")
        dumped = str(
            yaml_mod.dump(
                file_info.to_dict(absolute=self.absolute),
                Dumper=_get_compact_yaml_dumper(),
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=True,
                width=sys.maxsize,
            ),
        )
        return escape_surrogates(dumped).rstrip("\n")

    def _dump_block_records(
        self,
        safe_dump: Callable[..., object],
        records: list[dict[str, object]],
    ) -> str:
        """Serialize records as indented block-style YAML with escaped surrogates."""
        dumped = str(
            safe_dump(
                records,
                sort_keys=False,
                indent=self.indent,
                allow_unicode=True,
                default_flow_style=False,
            ),
        )
        return escape_surrogates(dumped)

    @override
    def format(self, files: Iterable[FileInfo]) -> str:
        """Format FileInfo objects into a clean YAML document string.

        Args:
            files: Iterable of classified file objects.

        Returns:
            YAML document string ending with a newline.
        """
        if self.no_indent:
            items = [self._dump_flow_record(f) for f in files]
            return "[]\n" if not items else f"[{', '.join(items)}]\n"

        safe_dump = importlib.import_module("yaml").safe_dump
        records = [f.to_dict(absolute=self.absolute) for f in files]
        return self._dump_block_records(safe_dump, records)

    @override
    def stream(self, files: Iterable[FileInfo], stream: TextIO) -> None:
        """Stream FileInfo records as YAML entries with bounded memory."""
        _configure_stream_surrogateescape(stream)
        safe_dump = importlib.import_module("yaml").safe_dump
        wrote_any = False
        for file_info in files:
            if self.no_indent:
                _write_text_safe(stream, ", " if wrote_any else "[")
                _write_text_safe(stream, self._dump_flow_record(file_info))
            else:
                chunk = self._dump_block_records(
                    safe_dump,
                    [file_info.to_dict(absolute=self.absolute)],
                )
                _write_text_safe(stream, chunk)

            wrote_any = True

        if not wrote_any:
            _write_text_safe(stream, "[]\n")
        elif self.no_indent:
            _write_text_safe(stream, "]\n")

        stream.flush()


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
        manifest_literal = escape_surrogates(
            json.dumps(records, indent=2, ensure_ascii=False),
        )
        notebook = build_notebook_payload(manifest_literal)
        return escape_surrogates(json.dumps(notebook, indent=1, ensure_ascii=False)) + "\n"
