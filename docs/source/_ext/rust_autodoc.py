"""Sphinx autodoc extension for PyO3 `findfmt._rust_ext` Markdown docstrings and `.pyi` types."""

from __future__ import annotations

import ast
import copy
import functools
import importlib
import re
from pathlib import Path
from typing import Protocol, cast

_FENCE_RE = re.compile(r"^(\s*)```([A-Za-z0-9_+-]*)\s*$")
_SIG_REST_INDEX = 2
_RET_REST_INDEX = 3
_NAPOLEON_BACKTICK_PARAM_RE = re.compile(
    r"^(\s+)`(\*{0,2}[A-Za-z_][A-Za-z0-9_]*)`(\s*:.*)$",
)
_INLINE_TOKEN_RE = re.compile(
    r"``[^`\n]+``"
    r"|:[A-Za-z0-9_:-]+:`[^`\n]+`"
    r"|`[^`\n]+`__?"
    r"|\[(?P<link_text>[^\]]+)\]\((?P<link_url>https?://[^)\s]+)\)"
    r"|`(?P<code>[^`\n]+)`",
)


def _rewrite_inline_markdown(line: str) -> str:
    """Convert Markdown links, `Args:` backticked parameter names, and inline code to RST."""
    unwrapped = _NAPOLEON_BACKTICK_PARAM_RE.sub(r"\1\2\3", line)

    def _replace(match: re.Match[str]) -> str:
        link_text = match.group("link_text")
        if link_text is not None:
            return f"`{link_text} <{match.group('link_url')}>`_"

        code = match.group("code")
        if code is not None:
            return f"``{code}``"

        return match.group(0)

    return _INLINE_TOKEN_RE.sub(_replace, unwrapped)


class _SphinxApp(Protocol):
    """Minimal Sphinx application protocol for extension registration."""

    def connect(self, event: str, callback: object, priority: int = 500) -> int:
        """Connect a callback to a Sphinx build lifecycle event."""
        ...


def _make_dotted_expr(dotted: str, location_source: ast.AST) -> ast.expr:
    """Build a dotted `ast.Attribute` chain matching `dotted` with source locations copied."""
    parts = dotted.split(".")
    expr: ast.expr = ast.Name(id=parts[0], ctx=ast.Load())
    for part in parts[1:]:
        expr = ast.Attribute(value=expr, attr=part, ctx=ast.Load())

    return ast.copy_location(expr, location_source)


def _rewrite_node_names(node: ast.AST, qualified_map: dict[str, str]) -> ast.AST:
    """Recursively replace imported `ast.Name` nodes with fully qualified `ast.Attribute` chains."""
    if isinstance(node, ast.Name):
        dotted = qualified_map.get(node.id)
        if dotted is not None:
            return _make_dotted_expr(dotted, node)

    for field, value in ast.iter_fields(node):
        if isinstance(value, list):
            setattr(
                node,
                field,
                [
                    (_rewrite_node_names(item, qualified_map) if isinstance(item, ast.AST) else item)
                    for item in value
                ],
            )
        elif isinstance(value, ast.AST):
            setattr(node, field, _rewrite_node_names(value, qualified_map))

    return node


def _qualify_annotation(
    node: ast.expr | None,
    qualified_map: dict[str, str],
) -> ast.expr | None:
    """Return a deep-copied annotation AST with `findfmt.*` imports fully qualified."""
    if node is None:
        return None

    cloned = copy.deepcopy(node)
    transformed = _rewrite_node_names(cloned, qualified_map)
    return transformed if isinstance(transformed, ast.expr) else cloned


def _qualify_arguments(
    args: ast.arguments,
    qualified_map: dict[str, str],
) -> ast.arguments:
    """Return a deep-copied `ast.arguments` node with parameter annotations qualified."""
    cloned = copy.deepcopy(args)
    all_args = [*cloned.posonlyargs, *cloned.args, *cloned.kwonlyargs]
    if cloned.vararg is not None:
        all_args.append(cloned.vararg)

    if cloned.kwarg is not None:
        all_args.append(cloned.kwarg)

    for arg in all_args:
        arg.annotation = _qualify_annotation(arg.annotation, qualified_map)

    return cloned


def _collect_findfmt_imports(tree: ast.Module) -> dict[str, str]:
    """Extract `from findfmt... import X` mappings from a `.pyi` AST."""
    mapping: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module is not None and stmt.module.startswith("findfmt"):
            for alias in stmt.names:
                local_name = alias.asname or alias.name
                mapping[local_name] = f"{stmt.module}.{alias.name}"

    return mapping


def _format_class_signature(
    cls_node: ast.ClassDef,
    qualified_map: dict[str, str],
) -> tuple[str, str | None]:
    """Format constructor signature for a `.pyi` class definition (or `""` if non-instantiable)."""
    for item in cls_node.body:
        if isinstance(item, ast.FunctionDef) and item.name == "__init__":
            init_args = _qualify_arguments(item.args, qualified_map)
            if init_args.args and init_args.args[0].arg == "self":
                init_args.args = init_args.args[1:]

            return f"({ast.unparse(init_args)})", None

    return "", None


def default_pyi_path() -> Path:
    """Locate `src/findfmt/_rust_ext.pyi` adjacent to the active `findfmt` package."""
    pkg = importlib.import_module("findfmt")
    pkg_file = getattr(pkg, "__file__", None)
    if not isinstance(pkg_file, str):
        msg = "Unable to resolve findfmt.__file__ for _rust_ext.pyi lookup"
        raise TypeError(msg)

    return Path(pkg_file).resolve().with_name("_rust_ext.pyi")


@functools.lru_cache(maxsize=4)
def load_pyi_signatures(
    pyi_path: Path | None = None,
) -> dict[str, tuple[str, str | None]]:
    """Parse `_rust_ext.pyi` into `symbol -> (signature, return_annotation)` tuples."""
    target = default_pyi_path() if pyi_path is None else pyi_path
    source = target.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(target))
    qualified_map = _collect_findfmt_imports(tree)
    signatures: dict[str, tuple[str, str | None]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            q_args = _qualify_arguments(node.args, qualified_map)
            q_ret = _qualify_annotation(node.returns, qualified_map)
            ret_str = ast.unparse(q_ret) if q_ret is not None else None
            signatures[node.name] = (f"({ast.unparse(q_args)})", ret_str)
        elif isinstance(node, ast.ClassDef):
            signatures[node.name] = _format_class_signature(node, qualified_map)

    return signatures


def convert_markdown_docstring(lines: list[str]) -> list[str]:
    """Convert Markdown inline code, links, and fenced blocks in Rust `///` docstrings to RST."""
    converted: list[str] = []
    in_fence = False
    fence_indent = ""
    for line in lines:
        fence_match = _FENCE_RE.match(line)
        if fence_match is not None:
            if not in_fence:
                fence_indent = fence_match.group(1)
                lang = fence_match.group(2) or "python"
                converted.append(f"{fence_indent}.. code-block:: {lang}")
                converted.append("")
                in_fence = True
            else:
                in_fence = False

            continue

        if in_fence:
            converted.append(f"{fence_indent}   {line}" if line.strip() else "")
            continue

        converted.append(_rewrite_inline_markdown(line))

    return converted


def _is_rust_ext_target(name: str) -> bool:
    """Return True when the documented object belongs to `findfmt._rust_ext`."""
    return name == "findfmt._rust_ext" or name.startswith("findfmt._rust_ext.")


def process_rust_ext_docstring(
    _app: object,
    _what: str,
    name: str,
    *rest: object,
) -> None:
    """Sphinx `autodoc-process-docstring` callback converting Rust Markdown docstrings."""
    raw_lines = rest[-1] if rest else None
    if _is_rust_ext_target(name) and isinstance(raw_lines, list) and raw_lines:
        target_lines = cast("list[str]", raw_lines)
        target_lines[:] = convert_markdown_docstring(
            [str(item) for item in target_lines],
        )


def process_rust_ext_signature(
    _app: object,
    _what: str,
    name: str,
    *rest: object,
) -> tuple[str | None, str | None]:
    """Sphinx `autodoc-process-signature` callback overlaying `.pyi` PEP 484 type annotations."""
    raw_sig = rest[_SIG_REST_INDEX] if len(rest) > _SIG_REST_INDEX else None
    raw_ret = rest[_RET_REST_INDEX] if len(rest) > _RET_REST_INDEX else None
    signature = raw_sig if isinstance(raw_sig, str) else None
    return_annotation = raw_ret if isinstance(raw_ret, str) else None
    prefix = "findfmt._rust_ext."
    if name.startswith(prefix):
        short_name = name.removeprefix(prefix)
        override = load_pyi_signatures().get(short_name)
        if override is not None:
            return override

    return signature, return_annotation


def verify_rust_extension_importable() -> None:
    """Fail fast if `findfmt._rust_ext` is unavailable when building Sphinx API documentation."""
    try:
        importlib.import_module("findfmt._rust_ext")
    except ImportError as exc:
        msg = (
            "Sphinx documentation build requires the compiled findfmt._rust_ext PyO3 module. "
            "Ensure a Rust >=1.93 toolchain is installed and HATCH_MATURIN_DISABLE is unset."
        )
        raise RuntimeError(msg) from exc


def setup(app: _SphinxApp) -> dict[str, object]:
    """Verify `findfmt._rust_ext` availability and register PyO3 autodoc hooks (#770)."""
    verify_rust_extension_importable()
    app.connect("autodoc-process-docstring", process_rust_ext_docstring, priority=400)
    app.connect("autodoc-process-signature", process_rust_ext_signature, priority=400)
    return {
        "parallel_read_safe": True,
        "parallel_write_safe": True,
        "version": "1.0",
    }
