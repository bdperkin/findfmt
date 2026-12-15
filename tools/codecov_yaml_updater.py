"""AST-guided YAML updater, duplicate-key validator, and atomic writer for `.github/codecov.yml` (#767)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import yaml
from yaml.constructor import ConstructorError
from yaml.nodes import CollectionNode, MappingNode, ScalarNode, SequenceNode


class _DuplicateKeyError(ConstructorError):
    """Raised when a YAML mapping contains duplicate scalar keys."""

    def __init__(
        self,
        map_mark: yaml.Mark | None,
        key_name: str,
        key_mark: yaml.Mark | None,
    ) -> None:
        """Initialize with mapping and duplicate-key source coordinates."""
        super().__init__(
            "while constructing a mapping",
            map_mark,
            f"found duplicate key {key_name!r}",
            key_mark,
        )


def _check_no_duplicate_keys(node: yaml.Node | None, visited: set[int]) -> None:
    """Walk a composed YAML AST and raise `_DuplicateKeyError` on duplicate mapping keys."""
    if node is None or id(node) in visited:
        return

    visited.add(id(node))
    if isinstance(node, MappingNode):
        seen_keys: set[tuple[str, str]] = set()
        for key_node, val_node in node.value:
            if isinstance(key_node, ScalarNode) and key_node.value != "<<":
                signature = (key_node.tag, key_node.value)
                if signature in seen_keys:
                    raise _DuplicateKeyError(
                        node.start_mark,
                        key_node.value,
                        key_node.start_mark,
                    )

                seen_keys.add(signature)

            _check_no_duplicate_keys(key_node, visited)
            _check_no_duplicate_keys(val_node, visited)
    elif isinstance(node, SequenceNode):
        for item in node.value:
            _check_no_duplicate_keys(item, visited)


def safe_load_unique(
    raw_text: str,
) -> dict[str, Any] | list[Any] | str | float | bool | None:
    """Parse YAML safely while rejecting duplicate mapping keys."""
    _check_no_duplicate_keys(yaml.compose(raw_text, Loader=yaml.SafeLoader), set())
    return yaml.safe_load(raw_text)


def format_yaml_error(codecov_file: Path, exc: yaml.YAMLError) -> str:
    """Format a PyYAML parse error with file path and 1-based line/column coordinates."""
    mark = getattr(exc, "problem_mark", None)
    if mark is not None:
        return f"YAML syntax error in {codecov_file}:{mark.line + 1}:{mark.column + 1}: {exc}"

    return f"YAML syntax error in {codecov_file}: {exc}"


def render_individual_components_lines(
    components: list[dict[str, Any]],
    indent: int = 2,
) -> list[str]:
    """Render `individual_components:` lines in repository `yamlfix` style."""
    pad = " " * indent
    lines = [f"{pad}individual_components:"]
    for comp in components:
        lines.append(f"{pad}  - component_id: {comp['component_id']}")
        lines.append(f"{pad}    name: {comp['name']}")
        lines.append(f"{pad}    paths:")
        lines.extend(f"{pad}      - {pat}" for pat in comp["paths"])

    return lines


def _find_yaml_block_end(
    lines: list[str],
    header_idx: int,
    header_indent: int,
    *,
    allow_indentless_seq: bool = False,
) -> int:
    """Return exclusive end line index of a YAML block, spanning blank, comment, and sequence lines."""
    end_idx = header_idx + 1
    for idx in range(header_idx + 1, len(lines)):
        stripped = lines[idx].lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            continue

        line_indent = len(lines[idx]) - len(stripped)
        is_indentless_seq = allow_indentless_seq and (stripped == "-" or stripped.startswith("- "))
        if line_indent > header_indent or (is_indentless_seq and line_indent == header_indent):
            end_idx = idx + 1
        else:
            break

    return end_idx


def _node_end_line_exclusive(start_line: int, node: yaml.Node) -> int:
    """Return exclusive 0-based end line for an AST node."""
    raw_end = node.end_mark.line + (1 if node.end_mark.column > 0 else 0)
    return max(start_line + 1, raw_end)


def _expand_flow_component_management(
    parsed_cm: object,
    components: list[dict[str, Any]],
    base_indent: int,
) -> list[str]:
    """Expand a flow-style, aliased, or null `component_management` node into block YAML."""
    pad = " " * base_indent
    block = [f"{pad}component_management:"]
    siblings = (
        {k: v for k, v in parsed_cm.items() if k != "individual_components"}
        if isinstance(parsed_cm, dict)
        else {}
    )
    if siblings:
        dumped = yaml.safe_dump(
            siblings,
            sort_keys=False,
            default_flow_style=False,
        ).splitlines()
        block.extend(f"{pad}  {ln}" if ln else "" for ln in dumped)

    block.extend(render_individual_components_lines(components, indent=base_indent + 2))
    return block


def _update_block_component_management(
    lines: list[str],
    cm_key_node: yaml.Node,
    cm_val_node: MappingNode,
    components: list[dict[str, Any]],
) -> str:
    """Update `individual_components` inside an existing block-style `component_management` mapping."""
    for ic_key_node, ic_val_node in cm_val_node.value:
        if getattr(ic_key_node, "value", None) == "individual_components":
            ic_start = ic_key_node.start_mark.line
            ic_indent = ic_key_node.start_mark.column
            ic_is_alias = ic_val_node.start_mark.index < ic_key_node.end_mark.index
            if isinstance(ic_val_node, CollectionNode) and ic_val_node.flow_style and not ic_is_alias:
                ic_end = _node_end_line_exclusive(ic_start, ic_val_node)
            else:
                ic_end = _find_yaml_block_end(
                    lines,
                    ic_start,
                    header_indent=ic_indent,
                    allow_indentless_seq=True,
                )

            rendered = render_individual_components_lines(components, indent=ic_indent)
            return "\n".join([*lines[:ic_start], *rendered, *lines[ic_end:]]) + "\n"

    cm_indent = cm_key_node.start_mark.column
    cm_end = _find_yaml_block_end(
        lines,
        cm_key_node.start_mark.line,
        header_indent=cm_indent,
    )
    rendered = render_individual_components_lines(components, indent=cm_indent + 2)
    return "\n".join([*lines[:cm_end], *rendered, *lines[cm_end:]]) + "\n"


def _replace_existing_cm_node(
    lines: list[str],
    key_node: yaml.Node,
    val_node: yaml.Node,
    parsed_root: dict[str, Any],
    components: list[dict[str, Any]],
) -> str:
    """Replace an existing `component_management` mapping, flow block, or alias in `lines`."""
    is_alias = val_node.start_mark.index < key_node.end_mark.index
    if isinstance(val_node, MappingNode) and not val_node.flow_style and not is_alias:
        return _update_block_component_management(lines, key_node, val_node, components)

    cm_start = key_node.start_mark.line
    cm_indent = key_node.start_mark.column
    cm_end = (
        _find_yaml_block_end(lines, cm_start, header_indent=cm_indent)
        if is_alias
        else _node_end_line_exclusive(cm_start, val_node)
    )
    cm_block = _expand_flow_component_management(
        parsed_root.get("component_management"),
        components,
        base_indent=cm_indent,
    )
    return "\n".join([*lines[:cm_start], *cm_block, *lines[cm_end:]]) + "\n"


def _render_flow_root_fallback(
    parsed_root: dict[str, Any],
    components: list[dict[str, Any]],
) -> str:
    """Expand a flow-style root mapping into block YAML with updated individual_components."""
    base_keys = {k: v for k, v in parsed_root.items() if k != "component_management"}
    prefix_lines = (
        yaml.safe_dump(
            base_keys,
            sort_keys=False,
            default_flow_style=False,
        ).splitlines()
        if base_keys
        else []
    )
    cm_lines = _expand_flow_component_management(
        parsed_root.get("component_management"),
        components,
        base_indent=0,
    )
    merged = [*prefix_lines, "", *cm_lines] if prefix_lines else cm_lines
    return "\n".join(merged) + "\n"


def update_individual_components_yaml(
    raw_text: str,
    parsed_root: dict[str, Any],
    components: list[dict[str, Any]],
) -> str:
    """Surgically replace or insert `component_management.individual_components` while preserving siblings."""
    lines = raw_text.splitlines()
    root_node = yaml.compose(raw_text, Loader=yaml.SafeLoader)
    if not isinstance(root_node, MappingNode) or root_node.flow_style:
        return _render_flow_root_fallback(parsed_root, components)

    for key_node, val_node in root_node.value:
        if getattr(key_node, "value", None) == "component_management":
            return _replace_existing_cm_node(
                lines,
                key_node,
                val_node,
                parsed_root,
                components,
            )

    while lines and not lines[-1].strip():
        lines.pop()

    rendered = render_individual_components_lines(components, indent=2)
    return "\n".join([*lines, "", "component_management:", *rendered]) + "\n"


def write_validated_codecov_yaml(codecov_file: Path, updated_text: str) -> None:
    """Validate candidate YAML as a duplicate-free mapping and atomically replace `codecov_file`."""
    validated = safe_load_unique(updated_text)
    if not isinstance(validated, dict):
        msg = f"Generated content for {codecov_file} is not a YAML mapping"
        raise yaml.YAMLError(msg)

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=codecov_file.parent,
            prefix=".codecov.yml.",
            delete=False,
        ) as tmp_fh:
            tmp_path = Path(tmp_fh.name)
            tmp_fh.write(updated_text)

        tmp_path.replace(codecov_file)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)

        raise
