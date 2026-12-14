"""Regression tests for non-UTF-8 filesystem paths and surrogate escapes across formatters."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TYPE_CHECKING, cast

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.cli.output_sink import reconfigure_surrogateescape
from findfmt.formatters import OutputFormat
from findfmt.formatters._xml_sanitize import (
    is_valid_xml_char as _is_valid_xml_char,
)
from findfmt.formatters._xml_sanitize import (
    sanitize_xml_text as _sanitize_xml_text,
)
from findfmt.formatters.base import write_stream_safe
from findfmt.formatters.structured import escape_surrogates
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.models import FileInfo

if TYPE_CHECKING:
    from typing import TextIO

_SURROGATE_MIN = 0xD800
_SURROGATE_MAX = 0xDFFF


@pytest.mark.parametrize("output_format", [fmt.value for fmt in OutputFormat])
def test_formatter_handles_surrogate_paths(non_utf8_tree: Path, output_format: str) -> None:
    """Verify all registered formatters handle non-UTF-8 filenames without UnicodeEncodeError."""
    runner = CliRunner()
    result = runner.invoke(app, [str(non_utf8_tree), "-f", output_format])
    assert result.exit_code == 0, f"Format '{output_format}' failed: {result.exception}"
    assert result.exception is None
    assert "UnicodeEncodeError" not in (result.output or "")


def test_print0_round_trips_raw_bytes(non_utf8_tree: Path) -> None:
    """Verify findfmt -0 round-trips exact raw bytes for non-UTF-8 filenames."""
    proc = subprocess.run(
        [sys.executable, "-m", "findfmt", str(non_utf8_tree), "-0"],
        capture_output=True,
        check=False,
    )
    stderr_msg = proc.stderr.decode("utf-8", errors="replace")
    assert proc.returncode == 0, f"Process failed with stderr: {stderr_msg}"
    assert b"bad\xff.txt\x00" in proc.stdout


def test_json_output_is_valid_with_surrogate_path(non_utf8_tree: Path) -> None:
    """Verify json.loads succeeds on JSON output and identifies the surrogate path."""
    runner = CliRunner()
    result = runner.invoke(app, [str(non_utf8_tree), "-f", "json"])
    assert result.exit_code == 0
    records = json.loads(result.output)
    assert isinstance(records, list)
    matching = [r for r in records if "bad" in r.get("path", "")]
    assert len(matching) == 1
    record = matching[0]
    expected_surrogate_name = "bad\udcff.txt"
    assert record["path"] == expected_surrogate_name
    assert "path_bytes" in record
    assert bytes(record["path_bytes"]).endswith(b"bad\xff.txt")


def test_xml_output_parses_with_surrogate_path(non_utf8_tree: Path) -> None:
    """Verify XML output parses with xml.etree without ParseError."""
    runner = CliRunner()
    result = runner.invoke(app, [str(non_utf8_tree), "-f", "xml"])
    assert result.exit_code == 0
    root = ET.fromstring(result.output)
    assert root.tag == "tree"


def test_escape_surrogates_no_surrogates() -> None:
    """Verify escape_surrogates returns original string unmodified when no surrogates present."""
    text = "regular_unicode_café_日本語"
    assert escape_surrogates(text) is text


def test_escape_surrogates_with_surrogates() -> None:
    """Verify escape_surrogates replaces surrogate code points with \\uXXXX ASCII sequences."""
    text = "bad\udcff.txt"
    escaped = escape_surrogates(text)
    assert escaped == "bad\\udcff.txt"
    assert escaped.encode("utf-8") == b"bad\\udcff.txt"


def test_xml_char_validation() -> None:
    """Verify _is_valid_xml_char accurately discriminates valid XML 1.0 characters."""
    assert _is_valid_xml_char("\t")
    assert _is_valid_xml_char("\n")
    assert _is_valid_xml_char("\r")
    assert _is_valid_xml_char("a")
    assert _is_valid_xml_char("\u00a0")
    assert _is_valid_xml_char("\ud7ff")
    assert not _is_valid_xml_char("\udcff")
    assert not _is_valid_xml_char("\ud800")
    assert not _is_valid_xml_char("\udfff")
    assert _is_valid_xml_char("\ue000")
    assert _is_valid_xml_char("\ufffd")
    assert not _is_valid_xml_char("\ufffe")
    assert not _is_valid_xml_char("\uffff")
    assert not _is_valid_xml_char("\x00")
    assert not _is_valid_xml_char("\x1b")


def test_sanitize_xml_text() -> None:
    """Verify _sanitize_xml_text masks surrogates and control characters as '?'."""
    surrogate_str = "bad\x1b[31m\udcff\ufffe.txt"
    sanitized = _sanitize_xml_text(surrogate_str)
    assert sanitized == "bad??.txt"


def test_write_stream_safe_buffer_fallback() -> None:
    """Verify write_stream_safe encodes to stream.buffer on UnicodeEncodeError."""

    class StrictStream(io.TextIOBase):
        """Mock stream whose write method raises UnicodeEncodeError."""

        def __init__(self) -> None:
            super().__init__()
            self.buffer = io.BytesIO()

        encoding = "utf-8"

        @override
        def write(self, s: str) -> int:
            if any(_SURROGATE_MIN <= ord(c) <= _SURROGATE_MAX for c in s):
                enc = "utf-8"
                msg = "surrogates not allowed"
                raise UnicodeEncodeError(enc, s, 0, 1, msg)

            return len(s)

    stream = StrictStream()
    surrogate_text = "prefix_\udcfe_suffix"
    write_stream_safe(cast("TextIO", stream), surrogate_text)
    assert stream.buffer.getvalue() == b"prefix_\xfe_suffix"


def test_write_stream_safe_no_buffer_reraises() -> None:
    """Verify write_stream_safe reraises UnicodeEncodeError when buffer is not available."""

    class NoBufferStream(io.TextIOBase):
        @override
        def write(self, s: str) -> int:
            enc = "utf-8"
            msg = "surrogates not allowed"
            raise UnicodeEncodeError(enc, s, 0, 1, msg)

    stream = NoBufferStream()
    with pytest.raises(UnicodeEncodeError):
        write_stream_safe(cast("TextIO", stream), "bad\udcff")


def test_xml_formatter_clean_val_none() -> None:
    """Verify XmlFormatter._clean_val handles None input cleanly."""
    fmt = XmlFormatter()
    assert fmt._clean_val(None) is None  # noqa: SLF001 - white-box internal unit test


def test_xml_formatter_literal_masks_surrogates() -> None:
    """Verify XmlFormatter in literal mode masks surrogates, noncharacters, and illegal XML 1.0 chars."""
    fmt = XmlFormatter(literal=True)
    surrogate_text = "file_\udcff\ufffe_literal.txt"
    clean_val = fmt._clean_val  # noqa: SLF001 - white-box unit test for internal helper
    assert clean_val(surrogate_text) == "file_??_literal.txt"
    assert clean_val("normal_literal\x03.txt") == "normal_literal?.txt"
    assert clean_val("ansi_\x1b[31mred\x1b[0m.txt") == "ansi_?[31mred?[0m.txt"
    assert clean_val("legal\t\n\r\u202e.txt") == "legal\t\n\r\u202e.txt"


def test_file_info_to_dict_with_surrogate_path() -> None:
    """Verify FileInfo.to_dict includes path_bytes when path contains surrogate code points."""
    info = FileInfo(
        path=Path("bad\udcff.txt"),
        relative_path=Path("bad\udcff.txt"),
    )
    result = info.to_dict()
    assert "path_bytes" in result
    assert bytes(result["path_bytes"]) == b"bad\xff.txt"


def test_reconfigure_surrogateescape() -> None:
    """Verify reconfigure_surrogateescape safely configures streams."""
    buf = io.StringIO()
    reconfigure_surrogateescape(buf)

    bio = io.BytesIO()
    wrapper = io.TextIOWrapper(bio, encoding="utf-8")
    reconfigure_surrogateescape(wrapper)
    assert wrapper.errors == "surrogateescape"
