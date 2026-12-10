"""Schema-aware sorting, relocation, and order-sensitivity tests for TOML and JSON configs (#742, #751).

Tooling & consolidation evaluation summary (#742, #751):
- Retain/Adopt: `tox-dev/pyproject-fmt` (PEP 621 & `[tool.*]` normalization), `ComPWA/taplo` (Rust TOML),
  `lyz-code/yamlfix` + `yamllint`, and `tools/sync_codecov_components.py` (`.github/codecov.yml`).
- Relocate to `.github/`: `renovate.json`, `.mergify.yml` (`mergify.yml`), and `codecov.yml`.
- Keep standalone: `cliff.toml` (`radon`/`xenon` feed `pyproject["tool"]` into `ConfigParser` with
  `BasicInterpolation`, crashing on `%` in Tera templates), `.mdformat.toml` (`mdformat-pyproject`
  monkeypatches private `mdformat._cli.read_toml_opts`), `.coderabbit.yaml` & `.gitguardian.yaml`
  (CLI root discovery), and `.trivyignore.yaml` (tracked for Trivy CI integration in #818).
"""

from __future__ import annotations

import copy
import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.unit.conftest import REPO_ROOT

_GROUP_INDEX_RE = re.compile(r"<!--\s*(\d+)\s*-->")


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def _load_toml(rel_path: str) -> dict[str, Any]:
    """Load and parse a repository TOML file."""
    path = _repo_root() / rel_path
    assert path.is_file(), f"Missing TOML file: {rel_path}"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _load_json(rel_path: str) -> dict[str, Any]:
    """Load and parse a repository JSON object file."""
    path = _repo_root() / rel_path
    assert path.is_file(), f"Missing JSON file: {rel_path}"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{rel_path} must parse to a JSON object"
    return data


def _assert_sorted_unique_strs(values: object, label: str) -> None:
    """Assert `values` is a list of unique, lexicographically sorted strings."""
    assert isinstance(values, list), f"{label} must be a list"
    assert all(isinstance(v, str) for v in values), f"{label} items must all be strings"
    items = [str(v) for v in values]
    assert items == sorted(items), f"{label} must be sorted alphabetically: {items}"
    assert len(items) == len(set(items)), f"{label} must not contain duplicates: {items}"


def _assert_sorted_dict_keys(mapping: object, label: str) -> None:
    """Assert `mapping` is a dict whose string keys appear in sorted order."""
    assert isinstance(mapping, dict), f"{label} must be a mapping"
    assert all(isinstance(k, str) for k in mapping), f"{label} keys must all be strings"
    keys = [str(k) for k in mapping]
    assert keys == sorted(keys), f"{label} keys must be sorted alphabetically: {keys}"


def assert_pyproject_tool_sorting(pyproject: dict[str, Any]) -> None:
    """Enforce deterministic sorting on unordered `[tool.*]` tables in `pyproject.toml` (#742)."""
    tool = pyproject["tool"]
    sdist_include = tool["hatch"]["build"]["targets"]["sdist"]["include"]
    _assert_sorted_unique_strs(sdist_include, "tool.hatch.build.targets.sdist.include")

    for csv_key in ("ignore-words-list", "skip"):
        raw_csv = str(tool["codespell"][csv_key])
        parts = [part.strip() for part in raw_csv.split(",") if part.strip()]
        _assert_sorted_unique_strs(parts, f"tool.codespell.{csv_key}")

    _assert_sorted_unique_strs(tool["interrogate"]["exclude"], "tool.interrogate.exclude")
    _assert_sorted_unique_strs(tool["deptry"]["extend_exclude"], "tool.deptry.extend_exclude")
    _assert_sorted_unique_strs(tool["vulture"]["exclude"], "tool.vulture.exclude")
    _assert_sorted_unique_strs(tool["vulture"]["ignore_names"], "tool.vulture.ignore_names")
    exclude_lines = [str(v) for v in tool["coverage"]["report"]["exclude_lines"]]
    assert exclude_lines == sorted(exclude_lines, key=lambda s: (s.casefold(), s)), (
        "tool.coverage.report.exclude_lines must match pyproject-fmt case-insensitive sort order"
    )
    assert len(exclude_lines) == len(set(exclude_lines)), "Duplicate coverage report.exclude_lines"
    _assert_sorted_dict_keys(tool["yamlfix"], "tool.yamlfix")

    line_linter = tool["line-linter"]
    _assert_sorted_unique_strs(line_linter["include"], "tool.line-linter.include")
    _assert_sorted_unique_strs(line_linter["exclude"], "tool.line-linter.exclude")
    _assert_sorted_dict_keys(line_linter["overrides"], "tool.line-linter.overrides")
    _assert_sorted_dict_keys(line_linter["file_line_overrides"], "tool.line-linter.file_line_overrides")

    auditor = tool["suppression-auditor"]
    _assert_sorted_unique_strs(auditor["include"], "tool.suppression-auditor.include")
    _assert_sorted_unique_strs(auditor["ignore_paths"], "tool.suppression-auditor.ignore_paths")

    allowed = auditor["allowed"]
    assert isinstance(allowed, list)
    sort_keys = [(str(item["file"]), int(item["line"]), str(item["code"])) for item in allowed]
    assert sort_keys == sorted(sort_keys), (
        "tool.suppression-auditor.allowed must be sorted by (file, line, code)"
    )
    assert len(sort_keys) == len(set(sort_keys)), (
        "tool.suppression-auditor.allowed contains duplicate entries"
    )


def assert_rust_and_cliff_toml_sorting(bundle: dict[str, Any]) -> None:
    """Enforce sorting on Rust TOML configs while guarding `cliff.toml` parser precedence (#742)."""
    deny = bundle["deny"]
    about = bundle["about"]
    cargo = bundle["cargo"]
    fuzz_cargo = bundle["fuzz_cargo"]
    rustfmt = bundle["rustfmt"]
    cliff = bundle["cliff"]

    _assert_sorted_unique_strs(deny["licenses"]["allow"], "findfmt_rs/deny.toml licenses.allow")
    _assert_sorted_unique_strs(
        deny["sources"]["allow-registry"],
        "findfmt_rs/deny.toml sources.allow-registry",
    )
    _assert_sorted_unique_strs(deny["sources"]["allow-git"], "findfmt_rs/deny.toml sources.allow-git")

    _assert_sorted_unique_strs(about["accepted"], "findfmt_rs/about.toml accepted")
    assert deny["licenses"]["allow"] == about["accepted"], "deny.toml and about.toml license lists must match"
    clarify_crates = [str(k) for k, v in about.items() if isinstance(v, dict) and "clarify" in v]
    assert clarify_crates == sorted(clarify_crates), f"about.toml clarify sections unsorted: {clarify_crates}"

    _assert_sorted_unique_strs(cargo["lib"]["crate-type"], "findfmt_rs/Cargo.toml lib.crate-type")
    for section in ("dependencies", "dev-dependencies"):
        if section in cargo:
            _assert_sorted_dict_keys(cargo[section], f"findfmt_rs/Cargo.toml {section}")

    for target_expr, target_tbl in cargo.get("target", {}).items():
        if isinstance(target_tbl, dict) and "dependencies" in target_tbl:
            _assert_sorted_dict_keys(
                target_tbl["dependencies"],
                f"findfmt_rs/Cargo.toml target.{target_expr}.dependencies",
            )

    _assert_sorted_dict_keys(cargo["lints"]["rust"], "findfmt_rs/Cargo.toml lints.rust")
    _assert_sorted_dict_keys(cargo["lints"]["clippy"], "findfmt_rs/Cargo.toml lints.clippy")

    _assert_sorted_dict_keys(fuzz_cargo["dependencies"], "findfmt_rs/fuzz/Cargo.toml dependencies")
    bin_names = [str(entry["name"]) for entry in fuzz_cargo["bin"]]
    _assert_sorted_unique_strs(bin_names, "findfmt_rs/fuzz/Cargo.toml [[bin]].name")

    _assert_sorted_dict_keys(rustfmt, "findfmt_rs/rustfmt.toml")

    # [tool.git-cliff.git] commit_parsers is order-sensitive: specific chore(...) rules must precede ^chore.
    parsers = cliff["git"]["commit_parsers"]
    assert isinstance(parsers, list)
    messages = [str(p["message"]) for p in parsers]
    assert messages.index(r"^chore\(release\)") < messages.index("^chore"), (
        "tool.git-cliff specific chore parsers must precede catch-all ^chore"
    )
    assert messages.index(r"^chore\(deps\)") < messages.index("^chore"), (
        "tool.git-cliff specific chore parsers must precede catch-all ^chore"
    )
    group_labels = [str(p["group"]) for p in parsers if "group" in p]
    group_nums = [
        int(m.group(1)) for label in group_labels if (m := _GROUP_INDEX_RE.search(label)) is not None
    ]
    assert group_nums == sorted(group_nums), (
        f"tool.git-cliff group indices must ascend monotonically: {group_nums}"
    )
    assert group_labels == sorted(group_labels), (
        f"tool.git-cliff group prefixes must be zero-padded for lexicographical Tera group_by: {group_labels}"
    )


def assert_renovate_json_sorting(renovate: dict[str, Any]) -> None:
    """Enforce `$schema` placement, rule precedence, and sorted `match*` sets in `.github/renovate.json`."""
    top_keys = [str(k) for k in renovate]
    assert top_keys, ".github/renovate.json must not be empty"
    assert top_keys[0] == "$schema", ".github/renovate.json must keep '$schema' as first top-level key"

    extends = renovate["extends"]
    assert isinstance(extends, list)
    assert extends, ".github/renovate.json 'extends' must not be empty"
    assert extends[0] == "config:recommended", (
        ".github/renovate.json 'extends' must keep 'config:recommended' first so later presets override it"
    )

    _assert_sorted_unique_strs(renovate["labels"], ".github/renovate.json labels")
    _assert_sorted_unique_strs(renovate["ignorePaths"], ".github/renovate.json ignorePaths")

    rules = renovate["packageRules"]
    assert isinstance(rules, list)
    assert rules
    # Renovate evaluates packageRules in array order (later rules override earlier grouping rules).
    enabled_flags = [bool(r.get("enabled", True)) for r in rules]
    first_disabled = next((idx for idx, flag in enumerate(enabled_flags) if not flag), len(enabled_flags))
    assert all(not flag for flag in enabled_flags[first_disabled:]), (
        "Disabled override rules in .github/renovate.json packageRules must follow broad grouping rules"
    )

    unordered_match_fields = ("matchDepTypes", "matchManagers", "matchPackageNames", "matchUpdateTypes")
    for idx, rule in enumerate(rules):
        assert isinstance(rule, dict)
        rule_map = {str(k): v for k, v in rule.items()}
        for field in unordered_match_fields:
            if field in rule_map:
                _assert_sorted_unique_strs(
                    rule_map[field],
                    f".github/renovate.json packageRules[{idx}].{field}",
                )


def _load_all_bundles() -> dict[str, Any]:
    """Load all TOML and JSON configuration payloads into a mutable bundle for verification."""
    return {
        "pyproject": _load_toml("pyproject.toml"),
        "deny": _load_toml("findfmt_rs/deny.toml"),
        "about": _load_toml("findfmt_rs/about.toml"),
        "cargo": _load_toml("findfmt_rs/Cargo.toml"),
        "fuzz_cargo": _load_toml("findfmt_rs/fuzz/Cargo.toml"),
        "rustfmt": _load_toml("findfmt_rs/rustfmt.toml"),
        "cliff": _load_toml("cliff.toml"),
        "renovate": _load_json(".github/renovate.json"),
    }


def _validate_bundle(bundle: dict[str, Any]) -> None:
    """Run all TOML and JSON schema-aware sorting assertions on `bundle`."""
    assert_pyproject_tool_sorting(bundle["pyproject"])
    assert_rust_and_cliff_toml_sorting(bundle)
    assert_renovate_json_sorting(bundle["renovate"])


def test_toml_and_json_repository_configs_are_canonically_sorted() -> None:
    """Verify all repository TOML and JSON configuration files satisfy sorting invariants (#742)."""
    _validate_bundle(_load_all_bundles())


def test_standalone_config_consolidation_and_github_relocations() -> None:
    """Verify SaaS configs live in `.github/` with no higher-priority root shadows (#751)."""
    root = _repo_root()
    forbidden_shadow_paths = (
        ".codecov.yaml",
        ".codecov.yml",
        ".mergify.yaml",
        ".mergify.yml",
        ".mergify/config.yaml",
        ".mergify/config.yml",
        ".renovaterc",
        ".renovaterc.json",
        ".renovaterc.json5",
        "codecov.yaml",
        "codecov.yml",
        "renovate.json",
        "renovate.json5",
    )
    for shadow_rel in forbidden_shadow_paths:
        assert not (root / shadow_rel).exists(), f"{shadow_rel} would shadow .github/ config"

    for relocated_file in (".github/codecov.yml", ".github/mergify.yml", ".github/renovate.json"):
        assert (root / relocated_file).is_file(), f"Missing relocated config: {relocated_file}"

    for retained_root_file in (
        ".coderabbit.yaml",
        ".gitguardian.yaml",
        ".mdformat.toml",
        ".trivyignore.yaml",
        "cliff.toml",
    ):
        assert (root / retained_root_file).is_file(), f"Expected standalone config: {retained_root_file}"

    # radon/xenon load the full pyproject["tool"] dict into configparser.ConfigParser(), which
    # crashes on '%' Tera template tokens if cliff.toml is inlined as [tool.git-cliff].
    assert "%" in (root / "cliff.toml").read_text(encoding="utf-8")
    assert "git-cliff" not in _load_toml("pyproject.toml")["tool"]


@pytest.mark.parametrize(
    ("mutator", "expected_match"),
    [
        (
            lambda b: b["pyproject"]["tool"]["line-linter"]["include"].reverse(),
            r"tool\.line-linter\.include must be sorted",
        ),
        (
            lambda b: b["pyproject"]["tool"]["codespell"].update({"skip": "./dist,./build"}),
            r"tool\.codespell\.skip must be sorted",
        ),
        (
            lambda b: b["pyproject"]["tool"]["suppression-auditor"]["allowed"].extend(
                [
                    {"file": "b.py", "line": 2, "code": "noqa"},
                    {"file": "a.py", "line": 1, "code": "noqa"},
                ],
            ),
            r"tool\.suppression-auditor\.allowed must be sorted",
        ),
        (
            lambda b: b["deny"]["licenses"]["allow"].reverse(),
            r"deny\.toml licenses\.allow must be sorted",
        ),
        (
            lambda b: b["fuzz_cargo"]["bin"].reverse(),
            r"fuzz/Cargo\.toml \[\[bin\]\]\.name must be sorted",
        ),
        (
            lambda b: b["cliff"]["git"]["commit_parsers"].reverse(),
            r"specific chore parsers must precede",
        ),
        (
            lambda b: b.update({"renovate": {"timezone": "UTC", "$schema": "x"}}),
            r"first top-level key",
        ),
        (
            lambda b: b["renovate"]["extends"].reverse(),
            r"config:recommended",
        ),
        (
            lambda b: b["renovate"]["packageRules"].reverse(),
            r"Disabled override rules",
        ),
        (
            lambda b: b["renovate"]["packageRules"][0]["matchDepTypes"].reverse(),
            r"matchDepTypes must be sorted",
        ),
    ],
)
def test_toml_and_json_sorting_rejects_violations(
    mutator: Callable[[dict[str, Any]], object],
    expected_match: str,
) -> None:
    """Verify TOML and JSON validators fail when unordered sets drift or precedence breaks (#742)."""
    broken = copy.deepcopy(_load_all_bundles())
    mutator(broken)
    with pytest.raises(AssertionError, match=expected_match):
        _validate_bundle(broken)
