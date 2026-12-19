"""Unit tests for XML and HTML document formatters."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.formatters import HtmlFormatter, OutputFormat, XmlFormatter, get_formatter
from findfmt.models import FileInfo


def _make_xml_html_sample_files() -> list[FileInfo]:
    """Build diverse sample FileInfo instances for XML and HTML formatting tests."""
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
            permissions_str="-rwxr-xr-x",
            owner_user="alice",
            owner_group="developers",
            inode=12345,
            device=6789,
            mtime=1700000000.0,
            ctime=1700000000.0,
            indicator="*",
        ),
        FileInfo(
            path=Path("/workspace/project/pkg/module.py"),
            relative_path=Path("pkg/module.py"),
            tags=frozenset({"python"}),
            shebang=None,
            mime_type="text/x-python",
            is_executable=False,
            is_symlink=False,
            size_bytes=2048,
        ),
        FileInfo(
            path=Path("/workspace/project/pkg/link.txt"),
            relative_path=Path("pkg/link.txt"),
            tags=frozenset({"text"}),
            shebang=None,
            mime_type="text/plain",
            is_executable=False,
            is_symlink=True,
            symlink_target="module.py",
            size_bytes=9,
        ),
    ]


@pytest.fixture
def sample_files() -> list[FileInfo]:
    """Provide diverse sample FileInfo instances for formatting tests."""
    return _make_xml_html_sample_files()


# -----------------------------------------------------------------------------
# XML Formatter Tests
# -----------------------------------------------------------------------------


def test_xml_formatter_empty() -> None:
    """Verify XmlFormatter produces valid empty tree document."""
    fmt = XmlFormatter()
    out = fmt.format([])
    assert out.startswith("<?xml")
    assert "<tree" in out
    parsed = ET.fromstring(out)
    assert parsed.tag == "tree"
    assert len(parsed) == 0
    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == out


def test_xml_formatter_hierarchy(sample_files: list[FileInfo]) -> None:
    """Verify XmlFormatter builds nested directories, files, tags, and MIME elements."""
    fmt = XmlFormatter(
        absolute=False,
        show_permissions=True,
        show_user=True,
        show_group=True,
    )
    out = fmt.format(sample_files)
    parsed = ET.fromstring(out)
    assert parsed.tag == "tree"
    # Root directory '.'
    root_dir = parsed.find("directory")
    assert root_dir is not None
    assert root_dir.attrib["name"] == "."
    # main.py file under root directory
    main_file = root_dir.find("file")
    assert main_file is not None
    assert main_file.attrib["name"] == "main.py"
    assert main_file.attrib["path"] == "main.py"
    assert main_file.attrib["size"] == "1024"
    assert main_file.attrib["executable"] == "true"
    assert main_file.attrib["symlink"] == "false"
    assert main_file.attrib["permissions"] == "-rwxr-xr-x"
    assert main_file.attrib["user"] == "alice"
    assert main_file.attrib["group"] == "developers"
    tags = [t.text for t in main_file.findall("tag")]
    assert tags == ["python", "text"]
    mime_node = main_file.find("mime")
    assert mime_node is not None
    assert mime_node.text == "text/x-python"
    shebang_node = main_file.find("shebang")
    assert shebang_node is not None
    assert shebang_node.text == "#!/usr/bin/env python3"
    # pkg subdirectory
    pkg_dir = root_dir.find("directory")
    assert pkg_dir is not None
    assert pkg_dir.attrib["name"] == "pkg"
    pkg_files = pkg_dir.findall("file")
    assert len(pkg_files) == 2
    symlink_file = next(f for f in pkg_files if f.attrib["name"] == "link.txt")
    assert symlink_file.attrib["symlink"] == "true"
    assert symlink_file.attrib["symlink_target"] == "module.py"


def test_xml_formatter_absolute(sample_files: list[FileInfo]) -> None:
    """Verify XmlFormatter handles absolute path hierarchies."""
    fmt = XmlFormatter(absolute=True)
    out = fmt.format(sample_files)
    parsed = ET.fromstring(out)
    root_dir = parsed.find("directory")
    assert root_dir is not None
    assert root_dir.attrib["name"] == "/"


def test_xml_formatter_no_indent(sample_files: list[FileInfo]) -> None:
    """Verify XmlFormatter suppresses indentation when no_indent=True."""
    fmt_pretty = XmlFormatter(no_indent=False)
    fmt_compact = XmlFormatter(no_indent=True)
    out_pretty = fmt_pretty.format(sample_files)
    out_compact = fmt_compact.format(sample_files)
    assert "  <directory" in out_pretty
    assert "  <directory" not in out_compact


def test_xml_formatter_sizes_and_du(sample_files: list[FileInfo]) -> None:
    """Verify XmlFormatter human-readable size formatting and accumulated sizes."""
    fmt = XmlFormatter(human_readable=True, accumulate_size=True)
    out = fmt.format(sample_files)
    parsed = ET.fromstring(out)
    root_dir = parsed.find("directory")
    assert root_dir is not None
    assert "accumulated_size" in root_dir.attrib


def test_xml_formatter_directory_file_info() -> None:
    """Verify XmlFormatter populates directory metadata when FileInfo represents a dir."""
    dir_info = FileInfo(
        path=Path("/workspace/project/pkg"),
        relative_path=Path("pkg"),
        tags=frozenset({"directory"}),
        permissions_str="drwxr-xr-x",
        owner_user="root",
        owner_group="root",
        indicator="/",
    )
    fmt = XmlFormatter(show_permissions=True, show_user=True, show_group=True, classify=True)
    out = fmt.format([dir_info])
    parsed = ET.fromstring(out)
    root_dir = parsed.find("directory")
    assert root_dir is not None
    pkg_dir = root_dir.find("directory")
    assert pkg_dir is not None
    assert pkg_dir.attrib["name"] == "pkg/"
    assert pkg_dir.attrib["permissions"] == "drwxr-xr-x"
    assert pkg_dir.attrib["user"] == "root"
    assert pkg_dir.attrib["group"] == "root"
    assert pkg_dir.attrib["indicator"] == "/"


def test_xml_formatter_epoch_timestamps() -> None:
    """Verify XmlFormatter keeps mtime and ctime attributes for a 0.0 (epoch) timestamp."""
    file_info = FileInfo(
        path=Path("/workspace/project/epoch.txt"),
        relative_path=Path("epoch.txt"),
        tags=frozenset({"text"}),
        mtime=0.0,
        ctime=0.0,
    )
    fmt = XmlFormatter(show_mtime=True, show_ctime=True)
    parsed = ET.fromstring(fmt.format([file_info]))
    file_elem = parsed.find(".//file")
    assert file_elem is not None
    assert "mtime" in file_elem.attrib
    assert "ctime" in file_elem.attrib


def test_xml_formatter_special_characters() -> None:
    """Verify XmlFormatter safely escapes XML special characters."""
    file_info = FileInfo(
        path=Path("/workspace/project/<test>&'\" file.txt"),
        relative_path=Path("<test>&'\" file.txt"),
        tags=frozenset({"tag<1>", "tag&2"}),
        mime_type="text/plain",
    )
    fmt = XmlFormatter()
    out = fmt.format([file_info])
    assert 'name="&lt;test&gt;&amp;\'&quot; file.txt"' in out
    parsed = ET.fromstring(out)
    assert parsed.tag == "tree"


def test_get_formatter_options_forwarding() -> None:
    """Verify get_formatter passes document-specific options to HtmlFormatter and XmlFormatter."""
    xml_fmt = get_formatter(
        OutputFormat.XML,
        no_indent=True,
        show_permissions=True,
    )
    assert isinstance(xml_fmt, XmlFormatter)
    assert xml_fmt.no_indent is True
    assert xml_fmt.show_permissions is True
    html_fmt = get_formatter(
        OutputFormat.HTML,
        base_href="http://example.com",
        title="Custom Title",
        no_links=True,
    )
    assert isinstance(html_fmt, HtmlFormatter)
    assert html_fmt.base_href == "http://example.com"
    assert html_fmt.title == "Custom Title"
    assert html_fmt.no_links is True


def test_duplicate_directory_entries() -> None:
    """Verify duplicate directory entries update existing tree node."""
    dir_info = FileInfo(
        path=Path("/workspace/project/subdir"),
        relative_path=Path("subdir"),
        tags=frozenset({"directory"}),
        mime_type=None,
        size_bytes=4096,
        indicator="/",
    )
    xml_out = XmlFormatter().format([dir_info, dir_info])
    assert '<directory name="subdir"' in xml_out
    html_out = HtmlFormatter().format([dir_info, dir_info])
    assert 'class="dir"><bdi>subdir</bdi></a>' in html_out


@pytest.mark.parametrize(
    "cli_flags",
    [["--sort", "size"], ["--reverse"], ["--dirsfirst"]],
)
@pytest.mark.parametrize("fmt", ["xml", "html"])
def test_html_xml_respect_sort(tmp_path: Path, cli_flags: list[str], fmt: str) -> None:
    """Verify HTML and XML formats preserve --sort, --reverse, and --dirsfirst order."""
    (tmp_path / "alpha.txt").write_bytes(b"x" * 100)
    (tmp_path / "beta.txt").write_bytes(b"x" * 10)
    sub = tmp_path / "subdir"
    sub.mkdir()
    (sub / "gamma.txt").write_bytes(b"x" * 50)
    runner = CliRunner()
    text_res = runner.invoke(app, [str(tmp_path), "-f", "text", *cli_flags])
    fmt_res = runner.invoke(app, [str(tmp_path), "-f", fmt, *cli_flags])
    assert text_res.exit_code == 0
    assert fmt_res.exit_code == 0
    expected_order = [Path(line).name for line in text_res.stdout.splitlines() if line.strip()]
    actual_order = [
        name
        for line in fmt_res.stdout.splitlines()
        for name in ("alpha.txt", "beta.txt", "gamma.txt")
        if name in line
    ]
    assert actual_order == expected_order
