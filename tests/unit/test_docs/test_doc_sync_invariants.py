"""End-to-end documentation, docstring, and PyO3 stub parity invariants (Epic #798)."""

from __future__ import annotations

import ast
import dataclasses
import importlib
import inspect
import re
from typing import TYPE_CHECKING

from findfmt.models import FileInfo, TraversalConfig
from tests.unit.conftest import REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path

_ARGS_SECTION_RE = re.compile(
    r"(?:^|\n)([ \t]*)Args:\n(.*?)"
    r"(?=\n\1(?:Returns|Yields|Raises|Notes|Examples|Attributes|Warns|See Also):|\Z)",
    re.DOTALL,
)
_ATTRS_SECTION_RE = re.compile(
    r"(?:^|\n)([ \t]*)Attributes:\n(.*?)"
    r"(?=\n\1(?:Args|Returns|Yields|Raises|Notes|Examples|Warns|See Also):|\Z)",
    re.DOTALL,
)
_DOC_ITEM_RE = re.compile(r"^\s{2,}(\*{0,2}[A-Za-z_]\w*)\s*(?:\([^)]*\))?\s*:")
_LATEX_MATH_RE = re.compile(
    r"(?<!\\)\$\$[^$]+\$\$|(?<!\\)\$(?:O\([^$\n]+\)|[^$\n]*(?:\\[A-Za-z]+|[\^"
    "\u00d7"
    r"])[^$\n]*)\$",
)
_GH_ALERT_RE = re.compile(r"^\s*>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", re.MULTILINE)
_AUTOMODULE_RE = re.compile(r"^\.\.\s+automodule::\s+([A-Za-z0-9_.]+)\s*$", re.MULTILINE)
_FENCED_BLOCK_RE = re.compile(r"^[ \t]*([`~]{3,})[^\n]*\n.*?^[ \t]*\1[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")


def _extract_section_names(doc: str, pattern: re.Pattern[str]) -> list[str]:
    """Return documented parameter or attribute names from a Google-style section."""
    match = pattern.search(doc)
    if match is None:
        return []

    names: list[str] = []
    for line in match.group(2).splitlines():
        item = _DOC_ITEM_RE.match(line)
        if item is not None:
            names.append(item.group(1).lstrip("*"))

    return names


def _strip_code_from_markdown(text: str) -> str:
    """Remove fenced code blocks and inline code spans before scanning prose."""
    return _INLINE_CODE_RE.sub("", _FENCED_BLOCK_RE.sub("", text))


def _signature_arg_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Return ordered non-self/cls parameter names from a Python function AST node."""
    names = [
        arg.arg
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
        if arg.arg not in ("self", "cls")
    ]
    if node.args.vararg is not None:
        names.append(node.args.vararg.arg)

    if node.args.kwarg is not None:
        names.append(node.args.kwarg.arg)

    return names


def _stub_param_specs(node: ast.FunctionDef) -> list[tuple[str, str, bool]]:
    """Return ``(name, kind, has_default)`` tuples for a ``.pyi`` function definition."""
    pos_args = [*node.args.posonlyargs, *node.args.args]
    pos_default_start = len(pos_args) - len(node.args.defaults)
    specs: list[tuple[str, str, bool]] = []
    for idx, arg in enumerate(pos_args):
        kind = "POSITIONAL_ONLY" if idx < len(node.args.posonlyargs) else "POSITIONAL_OR_KEYWORD"
        specs.append((arg.arg, kind, idx >= pos_default_start))

    for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
        specs.append((arg.arg, "KEYWORD_ONLY", default is not None))

    return specs


def _iter_python_sources() -> list[Path]:
    """Return all production Python source files under ``src/findfmt`` and ``tools``."""
    files: list[Path] = []
    for root_name in ("src/findfmt", "tools"):
        files.extend(sorted((REPO_ROOT / root_name).rglob("*.py")))

    return files


def test_google_args_docstrings_match_function_signatures() -> None:
    """Every ``Args:`` block in ``src/findfmt`` and ``tools`` matches its function signature."""
    mismatches: list[str] = []
    for path in _iter_python_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            doc = ast.get_docstring(node)
            if doc is None or _ARGS_SECTION_RE.search(doc) is None:
                continue

            doc_args = _extract_section_names(doc, _ARGS_SECTION_RE)
            sig_args = _signature_arg_names(node)
            extra = [name for name in doc_args if name not in sig_args]
            missing = [name for name in sig_args if name not in doc_args]
            if extra or missing:
                rel = path.relative_to(REPO_ROOT).as_posix()
                mismatches.append(f"{rel}:{node.lineno} {node.name}: extra={extra} missing={missing}")

    assert not mismatches, "Docstring Args drift detected:\n" + "\n".join(mismatches)


def test_core_model_dataclass_attributes_match_docstrings() -> None:
    """``FileInfo`` and ``TraversalConfig`` ``Attributes:`` blocks cover every dataclass field."""
    for model_cls in (FileInfo, TraversalConfig):
        doc = inspect.getdoc(model_cls) or ""
        documented = _extract_section_names(doc, _ATTRS_SECTION_RE)
        actual = [f.name for f in dataclasses.fields(model_cls)]
        assert documented == actual, f"{model_cls.__name__} Attributes drift: {documented!r} != {actual!r}"


def test_rust_ext_pyi_and_compiled_exports_signatures_and_docstrings() -> None:
    """Compiled ``findfmt._rust_ext`` exports, signatures, and docstrings match ``_rust_ext.pyi``."""
    stub_path = REPO_ROOT / "src" / "findfmt" / "_rust_ext.pyi"
    stub_tree = ast.parse(stub_path.read_text(encoding="utf-8"))
    stub_classes = {node.name for node in stub_tree.body if isinstance(node, ast.ClassDef)}
    stub_funcs = {node.name: node for node in stub_tree.body if isinstance(node, ast.FunctionDef)}
    assert stub_classes == {"RustFileIterator"}
    assert len(stub_funcs) >= 20

    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ModuleNotFoundError as exc:
        if exc.name == "findfmt._rust_ext":
            return

        raise

    runtime_exports = {name for name in dir(rust_ext) if not name.startswith("_")}
    assert runtime_exports == stub_classes | set(stub_funcs)

    for name, fn_node in sorted(stub_funcs.items()):
        runtime_fn = getattr(rust_ext, name)
        sig = inspect.signature(runtime_fn)
        runtime_specs = [
            (p.name, p.kind.name, p.default is not inspect.Parameter.empty) for p in sig.parameters.values()
        ]
        assert runtime_specs == _stub_param_specs(fn_node), f"Signature mismatch for {name}"
        doc = inspect.getdoc(runtime_fn) or ""
        first_line = doc.splitlines()[0] if doc else ""
        assert first_line.endswith("."), f"{name} docstring summary must end with a period: {first_line!r}"
        assert "Option<" not in doc, f"{name} Python-facing docstring leaks Rust Option<...>: {doc!r}"


def test_sphinx_markdown_myst_hygiene_and_automodule_targets() -> None:
    """Sphinx Markdown has no unrendered LaTeX math or GitHub alerts, and all automodules import."""
    md_files = [*sorted((REPO_ROOT / "docs" / "source").rglob("*.md")), REPO_ROOT / "docs" / "performance.md"]
    errors: list[str] = []
    for path in md_files:
        prose = _strip_code_from_markdown(path.read_text(encoding="utf-8"))
        rel = path.relative_to(REPO_ROOT).as_posix()
        errors.extend(
            f"{rel}: unrendered LaTeX math {math_match.group(0)!r}"
            for math_match in _LATEX_MATH_RE.finditer(prose)
        )

        if _GH_ALERT_RE.search(prose):
            errors.append(f"{rel}: uses GitHub blockquote alert instead of MyST directive")

    assert not errors, "Sphinx MyST hygiene violations:\n" + "\n".join(errors)

    api_doc = (REPO_ROOT / "docs" / "source" / "api" / "findfmt.md").read_text(encoding="utf-8")
    modules = _AUTOMODULE_RE.findall(api_doc)
    assert len(modules) >= 20
    for mod_name in modules:
        if mod_name == "findfmt._rust_ext":
            continue

        assert importlib.import_module(mod_name) is not None
