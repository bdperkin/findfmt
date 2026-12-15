"""Regression tests for Issue #949 YAML and XML schema fixes (C-11, C-13)."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from findfmt.formatters.structured import YamlFormatter
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.models import FileInfo


def test_yaml_formatter_surrogates_and_compact_no_indent() -> None:
    """YamlFormatter escapes surrogates and emits compact single-line flow YAML for no_indent (C-11)."""
    items = [
        FileInfo(
            path=Path("/repo/bad\udcff.py"),
            relative_path=Path("bad\udcff.py"),
            tags=frozenset({"python"}),
        ),
        FileInfo(
            path=Path("/repo/ok.txt"),
            relative_path=Path("ok.txt"),
            tags=frozenset({"text"}),
        ),
        FileInfo(
            path=Path("/repo/a\nb.py"),
            relative_path=Path("a\nb.py"),
            tags=frozenset({"python"}),
        ),
    ]
    for no_indent in (False, True):
        fmt = YamlFormatter(no_indent=no_indent)
        rendered = fmt.format(items)
        rendered.encode("utf-8")
        streamed = io.StringIO()
        fmt.stream(iter(items), streamed)
        assert streamed.getvalue() == rendered
        parsed = yaml.safe_load(rendered)
        assert len(parsed) == 3
        assert parsed[1]["path"] == "ok.txt"
        assert parsed[2]["path"] == "a\nb.py"
        if no_indent:
            assert "\n" not in rendered.strip()

    empty_compact = YamlFormatter(no_indent=True)
    assert empty_compact.format([]) == "[]\n"
    empty_buf = io.StringIO()
    empty_compact.stream([], empty_buf)
    assert empty_buf.getvalue() == "[]\n"


def test_xml_formatter_gates_metadata_attributes_on_flags() -> None:
    """XmlFormatter only emits optional metadata attributes when their show_* flags are enabled (C-13)."""
    full_info = FileInfo(
        path=Path("/repo/app.py"),
        relative_path=Path("app.py"),
        tags=frozenset({"python"}),
        is_executable=True,
        size_bytes=512,
        permissions_str="-rwxr-xr-x",
        owner_user="alice",
        owner_group="staff",
        inode=12345,
        device=99,
        accumulated_size=2048,
        mtime=1700000000.0,
        ctime=1700000001.0,
        indicator="*",
    )
    default_root = ET.fromstring(XmlFormatter().format([full_info]))
    default_file = default_root.find(".//file")
    assert default_file is not None
    assert default_file.attrib["size"] == "512"
    assert default_file.attrib["executable"] == "true"
    assert default_file.attrib["symlink"] == "false"
    gated_attrs = (
        "permissions",
        "user",
        "group",
        "inode",
        "device",
        "mtime",
        "ctime",
        "accumulated_size",
        "indicator",
    )
    for gated in gated_attrs:
        assert gated not in default_file.attrib

    enabled_fmt = XmlFormatter(
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_inodes=True,
        show_device=True,
        show_mtime=True,
        show_ctime=True,
        accumulate_size=True,
        classify=True,
    )
    enabled_root = ET.fromstring(enabled_fmt.format([full_info]))
    enabled_file = enabled_root.find(".//file")
    assert enabled_file is not None
    assert enabled_file.attrib["permissions"] == "-rwxr-xr-x"
    assert enabled_file.attrib["user"] == "alice"
    assert enabled_file.attrib["group"] == "staff"
    assert enabled_file.attrib["inode"] == "12345"
    assert enabled_file.attrib["device"] == "99"
    assert enabled_file.attrib["accumulated_size"] == "2048"
    assert "mtime" in enabled_file.attrib
    assert "ctime" in enabled_file.attrib
    assert enabled_file.attrib["indicator"] == "*"
