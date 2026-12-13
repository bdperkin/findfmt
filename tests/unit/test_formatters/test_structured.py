"""Unit tests for structured formatters (JSON, JSONL, YAML)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
import yaml

from findfmt.formatters import (
    JsonFormatter,
    JsonlFormatter,
    YamlFormatter,
)
from findfmt.models import FileInfo


def _make_structured_sample_files() -> list[FileInfo]:
    """Build a diverse list of sample FileInfo objects for structured formatter tests."""
    return [
        FileInfo(
            path=Path("/workspace/project/main.py"),
            relative_path=Path("main.py"),
            tags=frozenset({"python", "text"}),
            shebang="#!/usr/bin/env python3",
            mime_type="text/x-python",
            is_executable=True,
            is_symlink=False,
            size_bytes=1024,
        ),
        FileInfo(
            path=Path("/workspace/project/data.json"),
            relative_path=Path("data.json"),
            tags=frozenset({"json", "text"}),
            shebang=None,
            mime_type="application/json",
            is_executable=False,
            is_symlink=True,
            size_bytes=256,
        ),
    ]


@pytest.fixture
def sample_files() -> list[FileInfo]:
    """Provide a diverse list of sample FileInfo objects for testing."""
    return _make_structured_sample_files()


def test_file_info_to_dict_relative(sample_files: list[FileInfo]) -> None:
    """Verify FileInfo.to_dict produces expected relative path representation."""
    d = sample_files[0].to_dict(absolute=False)
    assert d == {
        "path": "main.py",
        "relative_path": "main.py",
        "tags": ["python", "text"],
        "shebang": "#!/usr/bin/env python3",
        "mime_type": "text/x-python",
        "is_executable": True,
        "is_symlink": False,
        "size_bytes": 1024,
    }


def test_file_info_to_dict_absolute(sample_files: list[FileInfo]) -> None:
    """Verify FileInfo.to_dict produces expected absolute path representation."""
    d = sample_files[0].to_dict(absolute=True)
    assert d["path"] == str(sample_files[0].path)
    assert d["relative_path"] == "main.py"


def test_json_formatter_empty() -> None:
    """Verify JsonFormatter handles empty lists cleanly."""
    fmt = JsonFormatter()
    output = fmt.format([])
    assert output == "[]\n"
    assert json.loads(output) == []

    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == "[]\n"


def test_json_formatter_records(sample_files: list[FileInfo]) -> None:
    """Verify JsonFormatter produces valid JSON array with correct records."""
    fmt = JsonFormatter(absolute=False, indent=2)
    output = fmt.format(sample_files)
    data = json.loads(output)
    assert isinstance(data, list)
    assert len(data) == 2
    assert data[0]["path"] == "main.py"
    assert data[0]["tags"] == ["python", "text"]
    assert data[0]["is_executable"] is True
    assert data[1]["path"] == "data.json"
    assert data[1]["is_symlink"] is True

    buf = io.StringIO()
    fmt.stream(sample_files, buf)
    assert buf.getvalue() == output


def test_json_formatter_compact(sample_files: list[FileInfo]) -> None:
    """Verify JsonFormatter compact mode (indent=None)."""
    fmt = JsonFormatter(absolute=True, indent=None)
    output = fmt.format(sample_files)
    assert output.endswith("\n")
    data = json.loads(output)
    assert len(data) == 2
    assert data[0]["path"] == str(sample_files[0].path)


def test_jsonl_formatter_empty() -> None:
    """Verify JsonlFormatter returns empty string for no files."""
    fmt = JsonlFormatter()
    assert fmt.format([]) == ""

    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == ""


def test_jsonl_formatter_streaming(sample_files: list[FileInfo]) -> None:
    """Verify JsonlFormatter generates valid line-delimited records."""
    fmt = JsonlFormatter(absolute=False)
    output = fmt.format(sample_files)
    lines = [line for line in output.split("\n") if line]
    assert len(lines) == 2

    rec1 = json.loads(lines[0])
    rec2 = json.loads(lines[1])
    assert rec1["path"] == "main.py"
    assert rec1["mime_type"] == "text/x-python"
    assert rec2["path"] == "data.json"
    assert rec2["is_symlink"] is True

    buf = io.StringIO()
    fmt.stream(sample_files, buf)
    assert buf.getvalue() == output


def test_yaml_formatter_empty() -> None:
    """Verify YamlFormatter returns valid empty YAML document."""
    fmt = YamlFormatter()
    output = fmt.format([])
    assert output == "[]\n"
    assert yaml.safe_load(output) == []

    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == "[]\n"


def test_yaml_formatter_records(sample_files: list[FileInfo]) -> None:
    """Verify YamlFormatter produces valid block-style YAML."""
    fmt = YamlFormatter(absolute=False, indent=2)
    output = fmt.format(sample_files)
    parsed = yaml.safe_load(output)
    assert isinstance(parsed, list)
    assert len(parsed) == 2
    assert parsed[0]["path"] == "main.py"
    assert parsed[0]["tags"] == ["python", "text"]
    assert parsed[0]["shebang"] == "#!/usr/bin/env python3"
    assert parsed[1]["path"] == "data.json"
    assert parsed[1]["is_symlink"] is True

    buf = io.StringIO()
    fmt.stream(sample_files, buf)
    assert buf.getvalue() == output


def test_json_formatter_no_indent(sample_files: list[FileInfo]) -> None:
    """Verify JsonFormatter emits compact JSON without indentation when no_indent=True."""
    fmt = JsonFormatter(no_indent=True)
    output = fmt.format(sample_files)
    assert "\n" not in output.strip()
    assert json.loads(output) == [f.to_dict(absolute=False) for f in sample_files]


def test_yaml_formatter_no_indent(sample_files: list[FileInfo]) -> None:
    """Verify YamlFormatter emits compact YAML with zero indent when no_indent=True."""
    fmt = YamlFormatter(no_indent=True)
    output = fmt.format(sample_files)
    parsed = yaml.safe_load(output)
    assert len(parsed) == len(sample_files)
    assert fmt.indent == 0
