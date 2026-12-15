"""Unit tests for Sphinx PyO3 `findfmt._rust_ext` API documentation and CI/RTD configs (#770)."""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from tools.hatch_build import is_maturin_disabled

from tests.unit.conftest import REPO_ROOT, load_repo_yaml

if TYPE_CHECKING:
    from types import ModuleType

_SHA_PIN_RE = re.compile(r"^[^@]+@[0-9a-f]{40}$")
_TRUTHY_ENV = frozenset({"1", "true", "yes", "on"})


def _is_pure_python_mode_requested() -> bool:
    """Return True when pure-Python fallback mode is intentionally configured via environment."""
    no_ext = os.environ.get("FINDFMT_NO_EXTENSIONS", "").strip().lower() in _TRUTHY_ENV
    return is_maturin_disabled() or no_ext


def _load_rust_autodoc() -> ModuleType:
    """Import `docs/source/_ext/rust_autodoc.py` for direct unit testing."""
    ext_path = REPO_ROOT / "docs" / "source" / "_ext" / "rust_autodoc.py"
    spec = importlib.util.spec_from_file_location("rust_autodoc_test_mod", ext_path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_readthedocs_and_pyproject_compile_rust_extension() -> None:
    """Ensure .readthedocs.yaml and pyproject.toml build `findfmt._rust_ext` (#770)."""
    rtd = load_repo_yaml(".readthedocs.yaml")
    tools = rtd["build"]["tools"]
    assert tools.get("rust") == "latest"
    assert tools.get("python") == "3.14"
    install_cmds = [str(c) for c in rtd["build"]["jobs"]["install"]]
    assert len(install_cmds) == 1
    assert "uv sync --locked --no-default-groups --group docs" in install_cmds[0]
    assert "HATCH_MATURIN_DISABLE" not in install_cmds[0]
    assert "FINDFMT_NO_EXTENSIONS" not in install_cmds[0]
    pyproject = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"),
    )
    docs_group = pyproject["dependency-groups"]["docs"]
    assert {"include-group": "build"} in docs_group


def test_docs_workflow_provisions_pinned_rust_toolchain_and_cache() -> None:
    """Ensure .github/workflows/docs.yml installs SHA-pinned Rust toolchain + cache before uv sync (#770)."""
    docs_wf = load_repo_yaml(".github/workflows/docs.yml")
    steps = docs_wf["jobs"]["build"]["steps"]
    uses_by_idx = [(idx, str(s.get("uses", ""))) for idx, s in enumerate(steps)]
    rust_tc = [(idx, u) for idx, u in uses_by_idx if u.startswith("dtolnay/rust-toolchain@")]
    rust_cache = [(idx, u) for idx, u in uses_by_idx if u.startswith("Swatinem/rust-cache@")]
    assert len(rust_tc) == 1
    assert len(rust_cache) == 1
    assert _SHA_PIN_RE.match(rust_tc[0][1])
    assert _SHA_PIN_RE.match(rust_cache[0][1])
    cache_step = steps[rust_cache[0][0]]
    cache_with = cache_step.get("with")
    assert isinstance(cache_with, dict)
    assert cache_with.get("workspaces") == "findfmt_rs"
    assert cache_with.get("lookup-only") is not True
    sync_idx = next(idx for idx, s in enumerate(steps) if "uv sync" in str(s.get("run", "")))
    sphinx_idx = next(idx for idx, s in enumerate(steps) if "make -C docs" in str(s.get("run", "")))
    verify_idx = next(
        idx for idx, s in enumerate(steps) if "is_rust_backend_active()" in str(s.get("run", ""))
    )
    assert rust_tc[0][0] < rust_cache[0][0] < sync_idx < verify_idx < sphinx_idx


def test_api_findfmt_md_and_conf_py_expose_rust_ext() -> None:
    """Verify docs/source/api/findfmt.md and conf.py document all `_rust_ext.pyi` symbols (#770)."""
    api_md = (REPO_ROOT / "docs" / "source" / "api" / "findfmt.md").read_text(
        encoding="utf-8",
    )
    assert ".. automodule:: findfmt._rust_ext" in api_md
    conf_py = (REPO_ROOT / "docs" / "source" / "conf.py").read_text(encoding="utf-8")
    assert '"rust_autodoc"' in conf_py
    assert 'importlib.util.find_spec("findfmt") is None' in conf_py
    pyi_tree = ast.parse(
        (REPO_ROOT / "src" / "findfmt" / "_rust_ext.pyi").read_text(encoding="utf-8"),
    )
    pyi_symbols = [
        node.name
        for node in pyi_tree.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_")
    ]
    assert pyi_symbols == [
        "RustFileIterator",
        "backend_name",
        "rust_ext_version",
        "guess_mime_rs",
        "infer_buffer_rs",
        "file_format_status_rs",
        "file_format_buffer_rs",
        "file_format_path_rs",
        "mimetype_detector_status_rs",
        "mimetype_detector_buffer_rs",
        "tree_magic_status_rs",
        "tree_magic_buffer_rs",
        "magika_status_rs",
        "magika_buffer_rs",
        "magika_path_rs",
        "magika_batch_paths_rs",
        "find_files_rs",
        "find_files",
        "classify_file_rs",
        "classify_file",
        "classify_batch_rs",
    ]
    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ModuleNotFoundError as exc:
        if exc.name == "findfmt._rust_ext" and _is_pure_python_mode_requested():
            return

        raise

    exported_all = list(getattr(rust_ext, "__all__", ()))
    assert "__doc__" not in exported_all
    assert set(exported_all) == set(pyi_symbols)
    assert isinstance(rust_ext.__doc__, str)
    assert "PyO3" in rust_ext.__doc__


def test_rust_autodoc_signature_and_markdown_conversion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `.pyi` PEP 484 signature overlay, Markdown conversion, and fail-fast guard (#770)."""
    mod = _load_rust_autodoc()
    sigs = mod.load_pyi_signatures()
    assert sigs["RustFileIterator"] == ("", None)
    find_sig, find_ret = sigs["find_files_rs"]
    assert "config: findfmt.models.TraversalConfig" in find_sig
    assert find_ret == "Iterator[findfmt.models.FileInfo]"
    # Custom .pyi with __init__, *args, and **kwargs
    custom_pyi = tmp_path / "custom.pyi"
    custom_pyi.write_text(
        "from findfmt.models import FileInfo as FI\n"
        "class Boxed:\n"
        "    def __init__(self, item: FI, *args: int, **kwargs: str) -> None: ...\n"
        "def noop(x) -> None: ...\n",
        encoding="utf-8",
    )
    custom_sigs = mod.load_pyi_signatures(custom_pyi)
    assert custom_sigs["Boxed"] == (
        "(item: findfmt.models.FileInfo, *args: int, **kwargs: str)",
        None,
    )
    assert custom_sigs["noop"] == ("(x)", "None")
    md_lines = [
        "Classify `path` using ``raw`` or :py:class:`Path` (see [PyO3](https://pyo3.rs)).",
        "",
        "```",
        "x = 1",
        "",
        "```",
    ]
    converted = mod.convert_markdown_docstring(md_lines)
    assert converted[0] == (
        "Classify ``path`` using ``raw`` or :py:class:`Path` (see `PyO3 <https://pyo3.rs>`_)."
    )
    assert ".. code-block:: python" in converted
    assert "   x = 1" in converted
    # Sphinx event callbacks only touch findfmt._rust_ext targets
    rust_lines = ['Return `"rust"`.']
    mod.process_rust_ext_docstring(
        None,
        "function",
        "findfmt._rust_ext.backend_name",
        None,
        None,
        rust_lines,
    )
    assert rust_lines == ['Return ``"rust"``.']
    py_lines = ['Return `"python"`.']
    mod.process_rust_ext_docstring(
        None,
        "function",
        "findfmt.core.get_active_backend",
        None,
        None,
        py_lines,
    )
    assert py_lines == ['Return `"python"`.']
    overridden = mod.process_rust_ext_signature(
        None,
        "function",
        "findfmt._rust_ext.backend_name",
        None,
        None,
        "()",
        None,
    )
    assert overridden == ("()", "str")
    passthrough = mod.process_rust_ext_signature(
        None,
        "function",
        "findfmt.core.find_files",
        None,
        None,
        "(cfg)",
        "Iterator",
    )
    assert passthrough == ("(cfg)", "Iterator")
    unknown_ext = mod.process_rust_ext_signature(
        None,
        "method",
        "findfmt._rust_ext.RustFileIterator.__iter__",
        None,
        None,
        "()",
        "RustFileIterator",
    )
    assert unknown_ext == ("()", "RustFileIterator")
    # Verify default_pyi_path() raises TypeError when findfmt.__file__ is missing or non-string
    findfmt_pkg = importlib.import_module("findfmt")
    monkeypatch.setattr(findfmt_pkg, "__file__", None)
    with pytest.raises(TypeError, match=r"findfmt\.__file__"):
        mod.default_pyi_path()

    monkeypatch.undo()
    fake_app = MagicMock()
    monkeypatch.setattr(mod.importlib, "import_module", lambda _name: MagicMock())
    meta = mod.setup(fake_app)
    assert meta["parallel_read_safe"] is True
    assert fake_app.connect.call_count == 2

    def _fail_import(name: str) -> object:
        msg = f"missing {name}"
        raise ImportError(msg)

    monkeypatch.setattr(mod.importlib, "import_module", _fail_import)
    with pytest.raises(RuntimeError, match=r"findfmt\._rust_ext"):
        mod.verify_rust_extension_importable()
