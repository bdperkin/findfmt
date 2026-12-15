"""Unit tests for the Jupyter Notebook (IPYNB) formatter and generated cell execution."""

from __future__ import annotations

import ast
import io
import json
import sys
import types
from pathlib import Path

import pytest

from findfmt.formatters import IpynbFormatter
from findfmt.models import FileInfo
from tests.unit.test_formatters.test_structured import _make_structured_sample_files


@pytest.fixture
def sample_files() -> list[FileInfo]:
    """Provide a diverse list of sample FileInfo objects for notebook tests."""
    return _make_structured_sample_files()


def test_ipynb_formatter_empty() -> None:
    """Verify IpynbFormatter generates valid notebook with empty files."""
    fmt = IpynbFormatter()
    output = fmt.format([])
    nb = json.loads(output)
    assert nb["nbformat"] == 4
    assert nb["nbformat_minor"] == 5
    assert len(nb["cells"]) == 3
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    for cell in code_cells:
        code_text = "".join(cell["source"])
        ast.parse(code_text)

    buf = io.StringIO()
    fmt.stream([], buf)
    assert buf.getvalue() == output


def test_ipynb_formatter_records(sample_files: list[FileInfo]) -> None:
    """Verify IpynbFormatter embeds files manifest and valid Python code cells."""
    fmt = IpynbFormatter(absolute=True)
    output = fmt.format(sample_files)
    nb = json.loads(output)
    assert nb["nbformat"] == 4
    assert nb["metadata"]["language_info"]["name"] == "python"
    intro_cell = nb["cells"][0]
    assert intro_cell["cell_type"] == "markdown"
    assert "# findfmt File Discovery Report" in "".join(intro_cell["source"])
    data_cell = nb["cells"][1]
    assert data_cell["cell_type"] == "code"
    data_source = "".join(data_cell["source"])
    assert "import pandas as pd" in data_source
    assert "main.py" in data_source
    ast.parse(data_source)
    analysis_cell = nb["cells"][2]
    assert analysis_cell["cell_type"] == "code"
    analysis_source = "".join(analysis_cell["source"])
    assert "value_counts" in analysis_source
    ast.parse(analysis_source)
    buf = io.StringIO()
    fmt.stream(sample_files, buf)
    assert buf.getvalue() == output


class _FakeFrame:
    """Minimal stand-in for ``pandas.DataFrame`` used to exec generated cells."""

    def __init__(self, records: object) -> None:
        """Store the records passed to the stub constructor.

        Args:
            records: Value handed to ``DataFrame(...)`` by the generated cell.
        """
        self.records = records

    def head(self) -> object:
        """Return the stored records, mirroring ``DataFrame.head()``.

        Returns:
            The records supplied at construction time.
        """
        return self.records


def _exec_manifest_cell(
    monkeypatch: pytest.MonkeyPatch,
    files: list[FileInfo],
) -> dict[str, object]:
    """Execute the generated ipynb manifest cell with pandas stubbed out.

    Args:
        monkeypatch: Pytest monkeypatch fixture used to stub ``pandas``.
        files: Records rendered into the notebook.

    Returns:
        Namespace produced by executing the manifest cell.
    """
    notebook = json.loads(IpynbFormatter().format(files))
    source = "".join(notebook["cells"][1]["source"])
    monkeypatch.setitem(
        sys.modules,
        "pandas",
        types.SimpleNamespace(DataFrame=_FakeFrame),
    )
    namespace: dict[str, object] = {}
    exec(compile(source, "<ipynb-manifest-cell>", "exec"), namespace)
    return namespace


def test_ipynb_code_cell_executes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify the generated manifest cell runs and preserves JSON nulls and booleans."""
    files = [
        FileInfo(
            path=Path("/workspace/project/data.json"),
            relative_path=Path("data.json"),
            tags=frozenset({"json", "text"}),
            shebang=None,
            mime_type="application/json",
            is_executable=False,
            is_symlink=True,
            symlink_target=None,
            size_bytes=256,
        ),
        FileInfo(
            path=Path("/workspace/project/run.sh"),
            relative_path=Path("run.sh"),
            tags=frozenset({"shell", "text"}),
            shebang="#!/bin/sh",
            mime_type="text/x-shellscript",
            is_executable=True,
            is_symlink=False,
            symlink_target=None,
            size_bytes=64,
        ),
    ]
    namespace = _exec_manifest_cell(monkeypatch, files)
    assert namespace["FILES"] == [f.to_dict() for f in files]


def test_ipynb_is_valid_nbformat() -> None:
    """Verify the generated notebook passes nbformat validation when installed."""
    nbformat = pytest.importorskip("nbformat")
    files = [
        FileInfo(
            path=Path("/workspace/project/main.py"),
            relative_path=Path("main.py"),
            tags=frozenset({"python", "text"}),
            is_executable=True,
            size_bytes=1024,
        ),
    ]
    nbformat.validate(json.loads(IpynbFormatter().format(files)))


@pytest.mark.parametrize(
    "name",
    [
        'triple"quote.py',
        "triple'quote.py",
        "mixed'''\"\"\".py",
        "back\\slash.py",
    ],
)
def test_ipynb_manifest_quoting_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """Verify awkward file names still yield parseable, executable manifest cells."""
    files = [
        FileInfo(
            path=Path("/workspace/project") / name,
            relative_path=Path(name),
            tags=frozenset({"text"}),
            is_executable=False,
            size_bytes=1,
        ),
    ]
    notebook = json.loads(IpynbFormatter().format(files))
    source = "".join(notebook["cells"][1]["source"])
    ast.parse(source)
    namespace = _exec_manifest_cell(monkeypatch, files)
    assert namespace["FILES"] == [f.to_dict() for f in files]
