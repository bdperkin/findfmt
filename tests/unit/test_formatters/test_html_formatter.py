"""Unit tests for the HTML5 document formatter."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from findfmt.formatters import HtmlFormatter
from findfmt.models import FileInfo
from tests.unit.test_formatters.test_xml_html import _make_xml_html_sample_files


@pytest.fixture
def sample_files() -> list[FileInfo]:
    """Provide diverse sample FileInfo instances for HTML formatter tests."""
    return _make_xml_html_sample_files()


def test_html_formatter_empty() -> None:
    """Verify HtmlFormatter produces valid HTML5 page for empty results."""
    fmt = HtmlFormatter()
    out = fmt.format([])
    assert "<!DOCTYPE html>" in out
    assert "<title>Directory Tree</title>" in out
    assert "<h1>Directory Tree</h1>" in out
    assert '<pre class="tree"><code></code></pre>' in out
    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == out


def test_html_formatter_hyperlinks_and_base_href(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter constructs clickable hyperlinks with base HREF prefix."""
    fmt = HtmlFormatter(base_href="http://localhost:8000")
    out = fmt.format(sample_files)
    assert '<a href="http://localhost:8000" class="dir"><bdi>.</bdi></a>' in out
    assert '<a href="http://localhost:8000/main.py" class="file"><bdi>main.py</bdi></a>' in out
    assert '<a href="http://localhost:8000/pkg/module.py" class="file"><bdi>module.py</bdi></a>' in out
    assert '<a href="http://localhost:8000/pkg/link.txt" class="symlink"><bdi>link.txt</bdi></a>' in out


def test_html_formatter_base_href_trailing_slash(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter handles base HREF with trailing slash cleanly."""
    fmt = HtmlFormatter(base_href="http://localhost:8000/")
    out = fmt.format(sample_files)
    assert "http://localhost:8000/main.py" in out
    assert "http://localhost:8000//main.py" not in out


def test_html_formatter_no_links(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter suppresses hyperlinks when no_links=True."""
    fmt = HtmlFormatter(no_links=True)
    out = fmt.format(sample_files)
    assert "<a href=" not in out
    assert '<span class="dir"><bdi>.</bdi></span>' in out
    assert '<span class="file"><bdi>main.py</bdi></span>' in out
    assert '<span class="symlink"><bdi>link.txt</bdi></span>' in out


def test_html_formatter_title_customization(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter customizes document title and heading."""
    fmt = HtmlFormatter(title="Custom Project Files")
    out = fmt.format(sample_files)
    assert "<title>Custom Project Files</title>" in out
    assert "<h1>Custom Project Files</h1>" in out


def test_html_formatter_intro_outro_templates(
    sample_files: list[FileInfo],
    tmp_path: Path,
) -> None:
    """Verify HtmlFormatter reads and injects intro/outro template fragments."""
    intro_file = tmp_path / "intro.html"
    intro_file.write_text(
        "<div class='custom-intro'>Header Info</div>\n",
        encoding="utf-8",
    )
    outro_file = tmp_path / "outro.html"
    outro_file.write_text(
        "<div class='custom-outro'>Footer Copyright</div>\n",
        encoding="utf-8",
    )
    fmt = HtmlFormatter(intro_file=intro_file, outro_file=outro_file)
    out = fmt.format(sample_files)
    assert "<div class='custom-intro'>Header Info</div>" in out
    assert "<div class='custom-outro'>Footer Copyright</div>" in out
    # Verify intro precedes tree listing and outro follows tree listing
    intro_idx = out.index("custom-intro")
    tree_idx = out.index('<pre class="tree">')
    outro_idx = out.index("custom-outro")
    assert intro_idx < tree_idx < outro_idx


def test_html_formatter_intro_outro_direct_strings(
    sample_files: list[FileInfo],
) -> None:
    """Verify HtmlFormatter accepts intro and outro directly as strings."""
    fmt = HtmlFormatter(intro="<!-- intro -->", outro="<!-- outro -->")
    out = fmt.format(sample_files)
    assert "<!-- intro -->" in out
    assert "<!-- outro -->" in out


def test_html_formatter_special_characters_url_encoding() -> None:
    """Verify HtmlFormatter URL-encodes special path characters and escapes text."""
    file_info = FileInfo(
        path=Path("/workspace/project/my folder/report & data.html"),
        relative_path=Path("my folder/report & data.html"),
        tags=frozenset({"html"}),
    )
    fmt = HtmlFormatter(base_href="https://example.com/repo")
    out = fmt.format([file_info])
    assert "https://example.com/repo/my%20folder/report%20%26%20data.html" in out
    assert "report &amp; data.html" in out


def test_html_formatter_metadata_badges_sizes(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter renders metadata, sizes, badges, and mime types."""
    fmt = HtmlFormatter(
        show_permissions=True,
        show_user=True,
        show_group=True,
        show_size=True,
        human_readable=True,
        accumulate_size=True,
        classify=True,
    )
    out = fmt.format(sample_files)
    assert '<span class="meta">[' in out
    assert '<span class="size">' in out
    assert '<span class="badge badge-python">python</span>' in out
    assert '<span class="mime">text/x-python</span>' in out


def test_html_formatter_no_indent(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter omits tree guide lines when no_indent=True."""
    fmt_guides = HtmlFormatter(no_indent=False)
    fmt_no_guides = HtmlFormatter(no_indent=True)
    out_guides = fmt_guides.format(sample_files)
    out_no_guides = fmt_no_guides.format(sample_files)
    assert "├── " in out_guides or "└── " in out_guides
    assert "├── " not in out_no_guides
    assert "└── " not in out_no_guides


def test_html_formatter_absolute(sample_files: list[FileInfo]) -> None:
    """Verify HtmlFormatter handles absolute root paths."""
    fmt = HtmlFormatter(absolute=True)
    out = fmt.format(sample_files)
    assert 'class="dir"><bdi>/</bdi></a>' in out


def test_html_formatter_empty_tags_with_mime() -> None:
    """Verify HTML entry rendering when tags is empty and mime type is present."""
    child = FileInfo(
        path=Path("/workspace/project/plain.txt"),
        relative_path=Path("plain.txt"),
        tags=frozenset(),
        mime_type="text/plain",
        size_bytes=100,
        indicator="",
    )
    html_out = HtmlFormatter().format([child])
    assert '<span class="mime">text/plain</span>' in html_out
    assert '<span class="badge' not in html_out
