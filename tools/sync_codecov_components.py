"""Verify and synchronize Codecov component definitions against Python and Rust modules (#767)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

try:
    from tools.codecov_component_rules import (
        REQUIRED_COMPONENTS,
        REQUIRED_PY_COMPONENTS,
        REQUIRED_RS_COMPONENTS,
        build_expected_components,
        discover_coverable_modules,
        matches_codecov_path,
    )
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.codecov_component_rules import (
        REQUIRED_COMPONENTS,
        REQUIRED_PY_COMPONENTS,
        REQUIRED_RS_COMPONENTS,
        build_expected_components,
        discover_coverable_modules,
        matches_codecov_path,
    )

__all__ = [
    "REQUIRED_COMPONENTS",
    "REQUIRED_PY_COMPONENTS",
    "REQUIRED_RS_COMPONENTS",
    "audit_codecov_components",
    "build_expected_components",
    "discover_coverable_modules",
    "main",
    "matches_codecov_path",
    "sync_codecov_components",
]


def _validate_component_entries(
    configured: list[dict[str, Any]],
    all_coverable: list[str],
) -> tuple[list[tuple[str, list[str]]], set[str], list[str]]:
    """Validate individual component entries, uniqueness, naming, and non-stale path globs."""
    errors: list[str] = []
    seen_ids: set[str] = set()
    normalized_entries: list[tuple[str, list[str]]] = []

    for entry in configured:
        cid = str(entry.get("component_id", ""))
        cname = str(entry.get("name", ""))
        raw_paths = entry.get("paths")
        if not cid or not isinstance(raw_paths, list) or not raw_paths:
            errors.append(f"Invalid component entry (missing id or non-empty paths): {entry!r}")
            continue

        if cid in seen_ids:
            errors.append(f"Duplicate component_id in codecov.yml: {cid!r}")

        seen_ids.add(cid)
        if cname != cid:
            errors.append(f"Component {cid!r} name {cname!r} must match component_id")

        str_paths = [str(p) for p in raw_paths]
        normalized_entries.append((cid, str_paths))
        errors.extend(
            f"Stale path pattern {pat!r} in component {cid!r} matches no source files"
            for pat in str_paths
            if not any(matches_codecov_path(f, pat) for f in all_coverable)
        )

    return normalized_entries, seen_ids, errors


def _audit_partition_and_patterns(
    configured: list[dict[str, Any]],
    all_coverable: list[str],
) -> list[str]:
    """Verify configured components form an exhaustive, non-overlapping partition of coverable files."""
    normalized_entries, seen_ids, errors = _validate_component_entries(configured, all_coverable)
    if "findfmt_rs" in seen_ids:
        errors.append("Monolithic component 'findfmt_rs' must be replaced by rs_* subsystem components")

    missing_required = sorted(set(REQUIRED_COMPONENTS) - seen_ids)
    if missing_required:
        errors.append(f"Missing required components in codecov.yml: {missing_required}")

    for src_file in all_coverable:
        matched = [
            cid
            for cid, patterns in normalized_entries
            if any(matches_codecov_path(src_file, p) for p in patterns)
        ]
        if not matched:
            errors.append(f"Orphaned source module not covered by any codecov.yml component: {src_file}")
        elif len(matched) > 1:
            errors.append(f"Source module {src_file} matches multiple components: {matched}")

    return errors


def audit_codecov_components(repo_root: Path) -> list[str]:
    """Audit `codecov.yml` component completeness, mutual exclusivity, and canonical ordering."""
    codecov_file = repo_root / "codecov.yml"
    if not codecov_file.is_file():
        return [f"Missing codecov.yml at {codecov_file}"]

    with codecov_file.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    if not isinstance(data, dict):
        return ["Invalid codecov.yml root (expected YAML mapping)"]

    comp_mgmt = data.get("component_management")
    raw_components = comp_mgmt.get("individual_components") if isinstance(comp_mgmt, dict) else None
    if not isinstance(raw_components, list):
        return ["Missing component_management.individual_components list in codecov.yml"]

    configured = [c for c in raw_components if isinstance(c, dict)]
    if len(configured) != len(raw_components):
        return ["Non-mapping entry found in component_management.individual_components"]

    py_files, rs_files = discover_coverable_modules(repo_root)
    expected_components, unmapped = build_expected_components(repo_root)
    errors = [f"Unclassified module (add rule in codecov_component_rules.py): {m}" for m in unmapped]
    errors.extend(_audit_partition_and_patterns(configured, [*py_files, *rs_files]))
    if not errors and configured != expected_components:
        errors.append(
            "component_management.individual_components in codecov.yml differs from canonical order/paths",
        )

    return errors


def _render_individual_components_lines(components: list[dict[str, Any]], indent: int = 2) -> list[str]:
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


def _update_individual_components_yaml(raw_text: str, components: list[dict[str, Any]]) -> str:
    """Surgically replace or insert `component_management.individual_components` while preserving siblings."""
    lines = raw_text.splitlines()
    cm_idx = next((i for i, ln in enumerate(lines) if ln.startswith("component_management:")), None)
    if cm_idx is None:
        while lines and not lines[-1].strip():
            lines.pop()

        rendered = _render_individual_components_lines(components, indent=2)
        return "\n".join([*lines, "", "component_management:", *rendered]) + "\n"

    cm_end = _find_yaml_block_end(lines, cm_idx, header_indent=0)
    for idx in range(cm_idx + 1, cm_end):
        stripped = lines[idx].lstrip(" \t")
        if stripped.startswith("individual_components:"):
            ic_indent = len(lines[idx]) - len(stripped)
            ic_end = _find_yaml_block_end(
                lines,
                idx,
                header_indent=ic_indent,
                allow_indentless_seq=True,
            )
            rendered = _render_individual_components_lines(components, indent=ic_indent)
            return "\n".join([*lines[:idx], *rendered, *lines[ic_end:]]) + "\n"

    rendered = _render_individual_components_lines(components, indent=2)
    return "\n".join([*lines[:cm_end], *rendered, *lines[cm_end:]]) + "\n"


def sync_codecov_components(repo_root: Path, *, write: bool = False) -> int:
    """Check or synchronize `component_management` in `codecov.yml` against repository modules."""
    codecov_file = repo_root / "codecov.yml"
    if not codecov_file.is_file():
        sys.stderr.write(f"Missing codecov.yml at {codecov_file}\n")
        return 1

    expected_components, unmapped = build_expected_components(repo_root)
    if unmapped:
        for mod in unmapped:
            sys.stderr.write(f"Unclassified module (update codecov_component_rules.py): {mod}\n")

        return 1

    if write:
        raw_text = codecov_file.read_text(encoding="utf-8")
        updated_text = _update_individual_components_yaml(raw_text, expected_components)
        if updated_text != raw_text:
            codecov_file.write_text(updated_text, encoding="utf-8")
            sys.stdout.write("Synchronized component_management in codecov.yml.\n")

    errors = audit_codecov_components(repo_root)
    if errors:
        for err in errors:
            sys.stderr.write(f"{err}\n")

        if not write:
            sys.stderr.write("Run 'uv run python tools/sync_codecov_components.py --write' to fix.\n")

        return 1

    sys.stdout.write("All Python and Rust modules match codecov.yml components.\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for verifying or synchronizing `codecov.yml` components."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        "--sync",
        action="store_true",
        dest="write",
        help="Rewrite component_management in codecov.yml to match current Python and Rust modules.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory.",
    )
    args = parser.parse_args(argv)
    return sync_codecov_components(args.root, write=args.write)


if __name__ == "__main__":
    sys.exit(main())
