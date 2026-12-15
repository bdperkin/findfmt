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
    from tools.codecov_yaml_updater import (
        format_yaml_error,
        safe_load_unique,
        update_individual_components_yaml,
        write_validated_codecov_yaml,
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
    from tools.codecov_yaml_updater import (
        format_yaml_error,
        safe_load_unique,
        update_individual_components_yaml,
        write_validated_codecov_yaml,
    )

__all__ = [
    "CODECOV_REL_PATH",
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
CODECOV_REL_PATH = Path(".github") / "codecov.yml"


def _find_stale_patterns(
    cid: str,
    str_paths: list[str],
    all_coverable: list[str],
) -> list[str]:
    """Return error diagnostics for component path patterns that match zero coverable files."""
    return [
        f"Stale path pattern {pat!r} in component {cid!r} matches no source files"
        for pat in str_paths
        if not any(matches_codecov_path(f, pat) for f in all_coverable)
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
            errors.append(
                f"Invalid component entry (missing id or non-empty paths): {entry!r}",
            )
            continue

        if cid in seen_ids:
            errors.append(f"Duplicate component_id in .github/codecov.yml: {cid!r}")

        seen_ids.add(cid)
        if cname != cid:
            errors.append(f"Component {cid!r} name {cname!r} must match component_id")

        str_paths = [str(p) for p in raw_paths]
        normalized_entries.append((cid, str_paths))
        errors.extend(_find_stale_patterns(cid, str_paths, all_coverable))

    return normalized_entries, seen_ids, errors


def _audit_partition_and_patterns(
    configured: list[dict[str, Any]],
    all_coverable: list[str],
) -> list[str]:
    """Verify configured components form an exhaustive, non-overlapping partition of coverable files."""
    normalized_entries, seen_ids, errors = _validate_component_entries(
        configured,
        all_coverable,
    )
    if "findfmt_rs" in seen_ids:
        errors.append(
            "Monolithic component 'findfmt_rs' must be replaced by rs_* subsystem components",
        )

    missing_required = sorted(set(REQUIRED_COMPONENTS) - seen_ids)
    if missing_required:
        errors.append(
            f"Missing required components in .github/codecov.yml: {missing_required}",
        )

    for src_file in all_coverable:
        matched = [
            cid
            for cid, patterns in normalized_entries
            if any(matches_codecov_path(src_file, p) for p in patterns)
        ]
        if not matched:
            errors.append(
                f"Orphaned source module not covered by any .github/codecov.yml component: {src_file}",
            )
        elif len(matched) > 1:
            errors.append(
                f"Source module {src_file} matches multiple components: {matched}",
            )

    return errors


def _extract_individual_components(
    data: object,
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Extract `component_management.individual_components` mapping list or return an error."""
    if not isinstance(data, dict):
        return None, "Invalid .github/codecov.yml root (expected YAML mapping)"

    comp_mgmt = data.get("component_management")
    raw_components = comp_mgmt.get("individual_components") if isinstance(comp_mgmt, dict) else None
    if not isinstance(raw_components, list):
        return (
            None,
            "Missing component_management.individual_components list in .github/codecov.yml",
        )

    configured: list[dict[str, Any]] = [
        {str(k): v for k, v in c.items()} for c in raw_components if isinstance(c, dict)
    ]
    if len(configured) != len(raw_components):
        return (
            None,
            "Non-mapping entry found in component_management.individual_components",
        )

    return configured, None


def audit_codecov_components(repo_root: Path) -> list[str]:
    """Audit `.github/codecov.yml` component completeness, mutual exclusivity, and canonical ordering."""
    codecov_file = repo_root / CODECOV_REL_PATH
    if not codecov_file.is_file():
        return [f"Missing .github/codecov.yml at {codecov_file}"]

    try:
        data = safe_load_unique(codecov_file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [format_yaml_error(codecov_file, exc)]

    configured, schema_err = _extract_individual_components(data)
    if schema_err is not None or configured is None:
        return [schema_err or "Invalid component_management configuration"]

    py_files, rs_files = discover_coverable_modules(repo_root)
    expected_components, unmapped = build_expected_components(repo_root)
    errors = [f"Unclassified module (add rule in codecov_component_rules.py): {m}" for m in unmapped]
    errors.extend(_audit_partition_and_patterns(configured, [*py_files, *rs_files]))
    if not errors and configured != expected_components:
        errors.append(
            "component_management.individual_components in .github/codecov.yml is not canonical",
        )

    return errors


def _load_codecov_mapping(codecov_file: Path) -> tuple[str, dict[str, Any]] | None:
    """Read and parse `.github/codecov.yml` as a root mapping, emitting diagnostics to stderr on error."""
    if not codecov_file.is_file():
        sys.stderr.write(f"Missing .github/codecov.yml at {codecov_file}\n")
        return None

    raw_text = codecov_file.read_text(encoding="utf-8")
    try:
        parsed_root = safe_load_unique(raw_text)
    except yaml.YAMLError as exc:
        sys.stderr.write(f"{format_yaml_error(codecov_file, exc)}\n")
        return None

    if not isinstance(parsed_root, dict):
        sys.stderr.write(
            f"Invalid .github/codecov.yml root in {codecov_file} (expected YAML mapping)\n",
        )
        return None

    return raw_text, parsed_root


def sync_codecov_components(repo_root: Path, *, write: bool = False) -> int:
    """Check or synchronize `component_management` in `.github/codecov.yml` against repository modules."""
    codecov_file = repo_root / CODECOV_REL_PATH
    loaded = _load_codecov_mapping(codecov_file)
    if loaded is None:
        return 2

    raw_text, parsed_root = loaded
    expected_components, unmapped = build_expected_components(repo_root)
    if unmapped:
        for mod in unmapped:
            sys.stderr.write(
                f"Unclassified module (update codecov_component_rules.py): {mod}\n",
            )

        return 1

    if write:
        try:
            updated_text = update_individual_components_yaml(
                raw_text,
                parsed_root,
                expected_components,
            )
            if updated_text != raw_text:
                write_validated_codecov_yaml(codecov_file, updated_text)
                sys.stdout.write(
                    "Synchronized component_management in .github/codecov.yml.\n",
                )
        except yaml.YAMLError as exc:
            sys.stderr.write(f"{format_yaml_error(codecov_file, exc)}\n")
            return 2

    errors = audit_codecov_components(repo_root)
    if errors:
        for err in errors:
            sys.stderr.write(f"{err}\n")

        if not write:
            sys.stderr.write(
                "Run 'uv run python tools/sync_codecov_components.py --write' to fix.\n",
            )

        return 1

    sys.stdout.write(
        "All Python and Rust modules match .github/codecov.yml components.\n",
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for verifying or synchronizing `.github/codecov.yml` components."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        "--sync",
        action="store_true",
        dest="write",
        help="Rewrite component_management in .github/codecov.yml to match current Python and Rust modules.",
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
