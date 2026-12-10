"""Schema-aware sorting and header-preservation tests for YAML repository configs (#742)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tools.sync_codecov_components import audit_codecov_components
from tools.sync_labels import sync_labels

from tests.unit.conftest import REPO_ROOT

EXPECTED_LABEL_SECTION_HEADERS: tuple[str, ...] = (
    "__core__",
    "# Subsystem / Component (area:*)",
    "# Operating System (os:*)",
    "# Workflow & Triage State (status:*)",
    "# Priority / Severity (priority:*)",
    "# Effort & Diff Size (size:*)",
    "# Format & Classification Family (format:*)",
    "# Type Enhancements (type:*)",
)
ORDINAL_LABEL_SECTIONS: dict[str, list[str]] = {
    "# Priority / Severity (priority:*)": [
        "priority:critical",
        "priority:high",
        "priority:medium",
        "priority:low",
    ],
    "# Effort & Diff Size (size:*)": ["size:S", "size:M", "size:L", "size:XL"],
}
SIZE_LABEL_RANK: dict[str, int] = {
    name: idx for idx, name in enumerate(ORDINAL_LABEL_SECTIONS["# Effort & Diff Size (size:*)"])
}
ALLOWED_WORKFLOW_MIDDLE_KEYS: frozenset[str] = frozenset(
    {"concurrency", "defaults", "env", "permissions", "run-name"},
)


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def _load_yaml_dict(rel_path: str) -> dict[str, Any]:
    """Load and parse a YAML mapping file relative to repository root."""
    path = _repo_root() / rel_path
    assert path.is_file(), f"Missing YAML file: {rel_path}"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{rel_path} must parse to a YAML mapping"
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


def assert_dependabot_and_labeler_sorting(
    dependabot: dict[str, Any],
    labeler: dict[str, Any],
) -> None:
    """Enforce deterministic sorting across `.github/dependabot.yml` and `.github/labeler.yml`."""
    updates = dependabot["updates"]
    assert isinstance(updates, list)
    eco_keys = [(str(u["package-ecosystem"]), str(u["directory"])) for u in updates]
    assert eco_keys == sorted(eco_keys), f"dependabot.yml updates must be sorted by ecosystem: {eco_keys}"
    for entry in updates:
        eco = str(entry["package-ecosystem"])
        groups = entry.get("groups", {})
        _assert_sorted_dict_keys(groups, f"dependabot.yml {eco}.groups")
        for grp_name, grp_cfg in groups.items():
            if isinstance(grp_cfg, dict):
                for pat_key in ("exclude-patterns", "patterns"):
                    if pat_key in grp_cfg:
                        _assert_sorted_unique_strs(
                            grp_cfg[pat_key],
                            f"dependabot.yml {eco}.groups.{grp_name}.{pat_key}",
                        )

    _assert_sorted_dict_keys(labeler, ".github/labeler.yml")
    for lbl_name, rules in labeler.items():
        assert isinstance(rules, list)
        for rule in rules:
            for cf in rule.get("changed-files", []):
                if isinstance(cf, dict) and "any-glob-to-any-file" in cf:
                    _assert_sorted_unique_strs(
                        cf["any-glob-to-any-file"],
                        f".github/labeler.yml {lbl_name}.any-glob-to-any-file",
                    )


def assert_labels_taxonomy_sorting(raw_text: str, labels_data: list[dict[str, Any]]) -> None:
    """Enforce 8 taxonomy sections, `name->color->description` keys, and per-section sorting."""
    assert isinstance(labels_data, list)
    all_names: list[str] = []
    for item in labels_data:
        assert isinstance(item, dict)
        assert [str(k) for k in item] == ["name", "color", "description"], (
            f"Label {item.get('name')!r} keys must follow ['name', 'color', 'description']"
        )
        all_names.append(str(item["name"]))

    assert len(all_names) == len(set(all_names)), "Duplicate label names in .github/labels.yml"

    sections: list[tuple[str, list[str]]] = []
    current_header = "__core__"
    current_names: list[str] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# ") and current_names:
            sections.append((current_header, current_names))
            current_header = stripped
            current_names = []
        elif line.startswith("- name: "):
            raw_val = line.removeprefix("- name: ").strip().strip("'\"")
            current_names.append(raw_val)

    if current_names:
        sections.append((current_header, current_names))

    headers = tuple(hdr for hdr, _ in sections)
    assert headers == EXPECTED_LABEL_SECTION_HEADERS, f"Unexpected label taxonomy sections: {headers}"

    for hdr, names in sections:
        if hdr in ORDINAL_LABEL_SECTIONS:
            assert names == ORDINAL_LABEL_SECTIONS[hdr], f"Section {hdr!r} must preserve semantic order"
        else:
            assert names == sorted(names), f"Section {hdr!r} labels must be sorted alphabetically: {names}"


def _assert_mergify_condition_list(conds: list[Any], label: str) -> None:
    """Verify structural predicates precede sorted, duplicate-free `check-success = ...` entries."""
    check_indices = [
        idx for idx, c in enumerate(conds) if isinstance(c, str) and c.startswith("check-success = ")
    ]
    non_check_indices = [
        idx for idx, c in enumerate(conds) if not (isinstance(c, str) and c.startswith("check-success = "))
    ]
    if check_indices and non_check_indices:
        assert max(non_check_indices) < min(check_indices), (
            f"{label} must place structural conditions before 'check-success = ...' entries"
        )

    checks = [str(conds[idx]) for idx in check_indices]
    _assert_sorted_unique_strs(checks, f"{label}.check-success")

    for entry in conds:
        if isinstance(entry, dict) and "or" in entry:
            _assert_sorted_unique_strs(entry["or"], f"{label}.or")


def assert_mergify_and_review_yaml_sorting(bundle: dict[str, Any]) -> None:
    """Enforce sorting across `.github/mergify.yml`, `.coderabbit.yaml`, `.gitguardian.yaml`, and Drafter."""
    mergify = bundle["mergify"]
    for q_rule in mergify["queue_rules"]:
        q_name = str(q_rule["name"])
        _assert_mergify_condition_list(q_rule["queue_conditions"], f"queue_rules[{q_name}].queue_conditions")
        _assert_mergify_condition_list(q_rule["merge_conditions"], f"queue_rules[{q_name}].merge_conditions")

    for pr_rule in mergify["pull_request_rules"]:
        r_name = str(pr_rule["name"])
        _assert_mergify_condition_list(pr_rule["conditions"], f"pull_request_rules[{r_name}].conditions")
        remove_lbls = pr_rule.get("actions", {}).get("label", {}).get("remove", [])
        if remove_lbls and set(remove_lbls) <= set(SIZE_LABEL_RANK):
            ranks = [SIZE_LABEL_RANK[str(lbl)] for lbl in remove_lbls]
            assert ranks == sorted(ranks), f"{r_name} size remove list must follow S->M->L->XL order"

    reviews = bundle["coderabbit"]["reviews"]
    _assert_sorted_unique_strs(reviews["path_filters"], ".coderabbit.yaml reviews.path_filters")
    for ar_key in ("base_branches", "ignore_title_keywords", "ignore_usernames"):
        _assert_sorted_unique_strs(reviews["auto_review"][ar_key], f".coderabbit.yaml auto_review.{ar_key}")

    instr_paths = [str(item["path"]) for item in reviews["path_instructions"]]
    assert instr_paths.index("src/findfmt/**/*.py") < instr_paths.index("src/findfmt/traversal/**/*.py"), (
        ".coderabbit.yaml path_instructions must keep general package instructions before submodule overrides"
    )

    _assert_sorted_unique_strs(
        bundle["gitguardian"]["secret"]["ignored_paths"],
        ".gitguardian.yaml secret.ignored_paths",
    )

    drafter = bundle["release_drafter"]
    assert not ({"exclude-labels", "version-resolver"} & set(drafter)), "Deprecated release-drafter keys"
    changelog_cats = [c for c in drafter["categories"] if c.get("type", "changelog") == "changelog"]
    assert [str(c["title"]) for c in changelog_cats[:3]] == ["Breaking Changes", "Features", "Bug Fixes"], (
        "release-drafter.yml categories must preserve intentional release-notes display order"
    )
    for idx, cat in enumerate(drafter["categories"]):
        assert not ({"label", "labels"} & set(cat)), f"Deprecated category label(s) on categories[{idx}]"
        when_cfg = cat.get("when")
        conds = when_cfg if isinstance(when_cfg, list) else ([when_cfg] if isinstance(when_cfg, dict) else [])
        for cond in conds:
            if isinstance(cond, dict) and "labels" in cond:
                cid = str(cat.get("title") or cat.get("type") or idx)
                _assert_sorted_unique_strs(cond["labels"], f"release-drafter.yml category[{cid}].labels")


def assert_lint_coverage_and_workflow_yaml_sorting(bundle: dict[str, Any]) -> None:
    """Enforce sorting on `.semgrep.yml`, `.yamllint.yaml`, `.github/codecov.yml`, and workflow headers."""
    for rule in bundle["semgrep"]["rules"]:
        rid = str(rule["id"])
        _assert_sorted_unique_strs(rule["languages"], f".semgrep.yml {rid}.languages")
        for pkey in ("include", "exclude"):
            if pkey in rule.get("paths", {}):
                _assert_sorted_unique_strs(rule["paths"][pkey], f".semgrep.yml {rid}.paths.{pkey}")

    yamllint_cfg = bundle["yamllint"]
    ignore_lines = [ln.strip() for ln in str(yamllint_cfg["ignore"]).splitlines() if ln.strip()]
    _assert_sorted_unique_strs(ignore_lines, ".yamllint.yaml ignore")
    _assert_sorted_dict_keys(yamllint_cfg["rules"], ".yamllint.yaml rules")

    codecov = bundle["codecov"]
    _assert_sorted_unique_strs(codecov["ignore"], ".github/codecov.yml ignore")
    _assert_sorted_dict_keys(codecov["flags"], ".github/codecov.yml flags")

    for wf_name, wf_data in bundle["workflows"].items():
        raw_keys = list(wf_data.keys())
        assert len(raw_keys) >= 3, f"{wf_name} must define at least name, on, and jobs"
        assert raw_keys[0] == "name", f"{wf_name} must place 'name' first (got {raw_keys[0]!r})"
        assert raw_keys[1] in {"on", True}, f"{wf_name} must place 'on' second (got {raw_keys[1]!r})"
        assert raw_keys[-1] == "jobs", f"{wf_name} must place 'jobs' last (got {raw_keys[-1]!r})"
        middle = {str(k) for k in raw_keys[2:-1]}
        assert middle <= ALLOWED_WORKFLOW_MIDDLE_KEYS, f"Unexpected top-level keys in {wf_name}: {middle}"


def _load_yaml_bundle() -> dict[str, Any]:
    """Load all repository YAML configurations into a mutable dictionary for validation."""
    root = _repo_root()
    labels_path = root / ".github" / "labels.yml"
    labels_raw = labels_path.read_text(encoding="utf-8")
    labels_parsed = yaml.safe_load(labels_raw)
    assert isinstance(labels_parsed, list)
    workflows = {
        wf.name: yaml.safe_load(wf.read_text(encoding="utf-8"))
        for wf in sorted((root / ".github" / "workflows").glob("*.yml"))
    }
    return {
        "dependabot": _load_yaml_dict(".github/dependabot.yml"),
        "labeler": _load_yaml_dict(".github/labeler.yml"),
        "labels_raw": labels_raw,
        "labels_data": labels_parsed,
        "mergify": _load_yaml_dict(".github/mergify.yml"),
        "coderabbit": _load_yaml_dict(".coderabbit.yaml"),
        "gitguardian": _load_yaml_dict(".gitguardian.yaml"),
        "release_drafter": _load_yaml_dict(".github/release-drafter.yml"),
        "semgrep": _load_yaml_dict(".semgrep.yml"),
        "yamllint": _load_yaml_dict(".yamllint.yaml"),
        "codecov": _load_yaml_dict(".github/codecov.yml"),
        "workflows": workflows,
    }


def _validate_yaml_bundle(bundle: dict[str, Any]) -> None:
    """Run all YAML configuration sorting and schema-header validators on `bundle`."""
    assert_dependabot_and_labeler_sorting(bundle["dependabot"], bundle["labeler"])
    assert_labels_taxonomy_sorting(bundle["labels_raw"], bundle["labels_data"])
    assert_mergify_and_review_yaml_sorting(bundle)
    assert_lint_coverage_and_workflow_yaml_sorting(bundle)


def test_yaml_repository_configs_and_labels_sync_are_canonically_sorted(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify all YAML configs, workflow headers, Codecov components, and sync_labels dry-run (#742)."""
    root = _repo_root()
    _validate_yaml_bundle(_load_yaml_bundle())
    assert audit_codecov_components(root) == []

    sync_labels(root / ".github" / "labels.yml", dry_run=True)
    captured = capsys.readouterr()
    assert "[DRY-RUN] Would create/update label: accessibility" in captured.out
    assert "[DRY-RUN] Would create/update label: size:XL" in captured.out


@pytest.mark.parametrize(
    ("mutator", "expected_match"),
    [
        (
            lambda b: b["dependabot"]["updates"][0].update({"groups": {"z": {}, "a": {}}}),
            r"dependabot\.yml cargo\.groups keys must be sorted",
        ),
        (
            lambda b: b.update({"labeler": {"z": [], "a": []}}),
            r"\.github/labeler\.yml keys must be sorted",
        ),
        (
            lambda b: b["labels_data"].append({"color": "fff", "name": "zzz", "description": "bad"}),
            r"follow \['name', 'color', 'description'\]",
        ),
        (
            lambda b: b.update(
                {"labels_raw": b["labels_raw"].replace("- name: bug", "- name: zzz_unsorted", 1)},
            ),
            r"Section '__core__' labels must be sorted",
        ),
        (
            lambda b: b.update(
                {"labels_raw": b["labels_raw"].replace("- name: size:S\n", "") + "- name: size:S\n"},
            ),
            r"preserve semantic order",
        ),
        (
            lambda b: b["mergify"]["queue_rules"][0]["queue_conditions"].reverse(),
            r"place structural conditions before",
        ),
        (
            lambda b: b["coderabbit"]["reviews"]["path_filters"].reverse(),
            r"path_filters must be sorted",
        ),
        (
            lambda b: b["gitguardian"]["secret"].update({"ignored_paths": [1, 2]}),
            r"ignored_paths items must all be strings",
        ),
        (
            lambda b: b["release_drafter"]["categories"].reverse(),
            r"intentional release-notes display order",
        ),
        (
            lambda b: b["workflows"].update({"ci.yml": {"jobs": {}, "name": "CI", "on": {}}}),
            r"ci\.yml must place 'name' first",
        ),
    ],
)
def test_yaml_sorting_rejects_violations(
    mutator: Callable[[dict[str, Any]], object],
    expected_match: str,
) -> None:
    """Verify YAML validators fail when unordered keys/sets drift or schema headers scramble (#742)."""
    broken = copy.deepcopy(_load_yaml_bundle())
    mutator(broken)
    with pytest.raises(AssertionError, match=expected_match):
        _validate_yaml_bundle(broken)
