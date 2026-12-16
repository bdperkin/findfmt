"""Module-to-component mapping rules and path matching for `.github/codecov.yml` (#767, #751)."""

from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Any

REQUIRED_PY_COMPONENTS: tuple[str, ...] = (
    "py_classifier",
    "py_cli",
    "py_core",
    "py_formatters",
    "py_models",
    "py_parsers",
    "py_traversal",
    "py_utils",
)
REQUIRED_RS_COMPONENTS: tuple[str, ...] = (
    "rs_classifier",
    "rs_core",
    "rs_glob",
    "rs_walker",
)
REQUIRED_COMPONENTS: tuple[str, ...] = (
    *REQUIRED_PY_COMPONENTS,
    *REQUIRED_RS_COMPONENTS,
)
_PY_SUBPACKAGE_TO_COMPONENT: dict[str, str] = {
    "classifiers": "py_classifier",
    "cli": "py_cli",
    "formatters": "py_formatters",
    "parsers": "py_parsers",
    "traversal": "py_traversal",
    "utils": "py_utils",
}
_TOP_LEVEL_PY_TO_COMPONENT: dict[str, str] = {
    "__init__.py": "py_core",
    "__main__.py": "py_cli",
    "_fallback.py": "py_core",
    "_i18n_locale.py": "py_core",
    "_i18n_numbers.py": "py_core",
    "_models_validation.py": "py_models",
    "_native_hooks.py": "py_core",
    "_panic_replay.py": "py_core",
    "classifier.py": "py_classifier",
    "core.py": "py_core",
    "diagnostics.py": "py_cli",
    "entrypoints.py": "py_cli",
    "exceptions.py": "py_core",
    "i18n.py": "py_core",
    "ignore_registry.py": "py_traversal",
    "ignore_sources.py": "py_traversal",
    "metadata.py": "py_classifier",
    "models.py": "py_models",
    "sizes.py": "py_classifier",
    "summary.py": "py_cli",
    "terminal.py": "py_cli",
}
_RS_PREFIX_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        (
            "classifier",
            "file_format",
            "header",
            "magika",
            "metadata",
            "mime",
            "mimetype_detector",
            "shebang",
            "tags",
            "tree_magic",
            "zip_safety",
        ),
        "rs_classifier",
    ),
    (
        (
            "fuzz_entrypoints",
            "lib",
            "py_bridge",
            "py_classifiers",
            "py_mime_cache",
            "py_paths",
        ),
        "rs_core",
    ),
    (("dockerignore", "gitignore", "glob_", "ignore_", "npm_", "patterns"), "rs_glob"),
    (("py_walker", "sorting", "walker"), "rs_walker"),
)
_TOP_LEVEL_PY_PARTS = 3


def _classify_rust_stem(stem: str) -> str | None:
    """Return the target `rs_*` component ID for a non-test Rust module stem, or None if unknown."""
    for prefixes, component_id in _RS_PREFIX_RULES:
        for prefix in prefixes:
            if prefix.endswith("_"):
                if stem.startswith(prefix):
                    return component_id
            elif stem == prefix or stem.startswith(f"{prefix}_"):
                return component_id

    return None


def discover_coverable_modules(repo_root: Path) -> tuple[list[str], list[str]]:
    """Return sorted repo-relative POSIX paths for coverable Python and non-test Rust modules."""
    py_dir = repo_root / "src" / "findfmt"
    rs_dir = repo_root / "findfmt_rs" / "src"
    py_files = (
        sorted(
            p.relative_to(repo_root).as_posix() for p in py_dir.rglob("*.py") if "__pycache__" not in p.parts
        )
        if py_dir.is_dir()
        else []
    )
    rs_files = (
        sorted(
            p.relative_to(repo_root).as_posix()
            for p in rs_dir.rglob("*.rs")
            if not p.name.endswith("_tests.rs")
        )
        if rs_dir.is_dir()
        else []
    )
    return py_files, rs_files


def build_expected_components(
    repo_root: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Derive canonical sorted `individual_components` entries and any unmapped source module paths."""
    py_files, rs_files = discover_coverable_modules(repo_root)
    paths_by_component: dict[str, set[str]] = {cid: set() for cid in REQUIRED_COMPONENTS}
    unmapped: list[str] = []
    for rel_py in py_files:
        rel_parts = Path(rel_py).parts
        if len(rel_parts) == _TOP_LEVEL_PY_PARTS:
            comp = _TOP_LEVEL_PY_TO_COMPONENT.get(rel_parts[2])
            if comp is None:
                unmapped.append(rel_py)
            else:
                paths_by_component[comp].add(rel_py)
        else:
            subpkg = rel_parts[2]
            comp = _PY_SUBPACKAGE_TO_COMPONENT.get(subpkg)
            if comp is None:
                unmapped.append(rel_py)
            else:
                paths_by_component[comp].add(f"src/findfmt/{subpkg}/**")

    for rel_rs in rs_files:
        rs_rel = Path(rel_rs).relative_to("findfmt_rs/src")
        comp = _classify_rust_stem(rs_rel.stem) if len(rs_rel.parts) == 1 else None
        if comp is None:
            unmapped.append(rel_rs)
        else:
            paths_by_component[comp].add(rel_rs)

    components = [
        {
            "component_id": cid,
            "name": cid,
            "paths": sorted(paths_by_component[cid]),
        }
        for cid in sorted(paths_by_component)
    ]
    return components, unmapped


def matches_codecov_path(rel_file: str, pattern: str) -> bool:
    """Evaluate whether a repo-relative POSIX path matches a Codecov component path/glob."""
    if pattern.endswith("/**"):
        return rel_file.startswith(pattern[:-2])

    if "*" in pattern or "?" in pattern or "[" in pattern:
        return fnmatch.fnmatchcase(rel_file, pattern)

    normalized = pattern.rstrip("/")
    return rel_file == normalized or rel_file.startswith(f"{normalized}/")
