"""Unit tests for Release Drafter, PR title lint, and Conventional Commit automation (#632)."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tools.workflows import validate_pr_title

from tests.unit.conftest import assert_sparse_workflow_scripts_checkout


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_yaml(rel_path: str) -> dict[str, Any]:
    """Load and parse a YAML mapping relative to repository root."""
    path = _repo_root() / rel_path
    assert path.is_file(), f"Missing YAML file at {path}"
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict), f"{rel_path} must parse to a YAML mapping"
    return data


def _defined_label_names() -> set[str]:
    """Return the set of label names declared in .github/labels.yml."""
    labels_path = _repo_root() / ".github" / "labels.yml"
    with labels_path.open(encoding="utf-8") as f:
        labels_data = yaml.safe_load(f)

    assert isinstance(labels_data, list)
    return {str(item.get("name")) for item in labels_data if isinstance(item, dict) and item.get("name")}


EXPECTED_CHANGELOG_CATEGORIES: tuple[tuple[str, str, list[str]], ...] = (
    ("Breaking Changes", "major", ["breaking change"]),
    ("Features", "minor", ["enhancement"]),
    ("Bug Fixes", "patch", ["bug"]),
    ("Performance", "patch", ["performance"]),
    ("Security", "patch", ["security"]),
    ("Documentation", "patch", ["documentation"]),
    ("Refactoring", "patch", ["refactor"]),
    ("Testing", "patch", ["testing"]),
    ("CI/CD & Maintenance", "patch", ["ci/cd", "pre-commit", "type:chore"]),
    ("Dependencies", "patch", ["dependencies", "github_actions"]),
)
EXPECTED_PRE_EXCLUDE_LABELS: list[str] = ["duplicate", "invalid", "release", "wontfix"]
DEPRECATED_TOP_LEVEL_KEYS: tuple[str, ...] = (
    "exclude-labels",
    "exclude-paths",
    "include-labels",
    "include-paths",
    "version-resolver",
)


LEGACY_CHANGE_VAR_RE: re.Pattern[str] = re.compile(
    r"\$(?:TITLE|NUMBER|NUMBERS|AUTHOR|AUTHORS|BODY|URL)\b",
)


def _validate_release_drafter_config(
    cfg: dict[str, Any],
    defined_labels: set[str],
) -> None:
    """Validate Release Drafter v8 category schema, template variables, sorting, and label taxonomy."""
    assert cfg.get("name-template") == "v$RESOLVED_VERSION"
    assert cfg.get("tag-template") == "v$RESOLVED_VERSION"
    change_template = str(cfg.get("change-template", ""))
    assert "$CHANGE_TITLE" in change_template
    assert "$CHANGE_REFERENCE" in change_template
    assert "$CHANGE_AUTHORS" in change_template
    legacy_match = LEGACY_CHANGE_VAR_RE.search(change_template)
    assert legacy_match is None, (
        f"Legacy v7 change-template variable {legacy_match.group(0)!r} removed in Release Drafter v8"
    )
    assert "$CHANGES" in str(cfg.get("template", ""))
    assert "$PREVIOUS_TAG...v$RESOLVED_VERSION" in str(cfg.get("template", ""))
    for deprecated_key in DEPRECATED_TOP_LEVEL_KEYS:
        assert deprecated_key not in cfg, f"Deprecated top-level key {deprecated_key!r} must be removed"

    categories = cfg.get("categories")
    assert isinstance(categories, list)
    for cat in categories:
        assert isinstance(cat, dict)
        assert "label" not in cat, "Deprecated category 'label' key must move to 'when.labels'"
        assert "labels" not in cat, "Deprecated category 'labels' key must move to 'when.labels'"

    pre_excludes = [c for c in categories if c.get("type") == "pre-exclude"]
    assert len(pre_excludes) == 1
    pre_exclude = pre_excludes[0]
    assert set(pre_exclude) == {
        "type",
        "when",
    }, "pre-exclude must not set title or semver-increment"
    pre_exclude_labels = list(pre_exclude["when"]["labels"])
    assert pre_exclude_labels == sorted(
        pre_exclude_labels,
    ), "pre-exclude labels must be sorted"
    assert pre_exclude_labels == EXPECTED_PRE_EXCLUDE_LABELS
    assert set(pre_exclude_labels) <= defined_labels
    fallback_resolvers = [c for c in categories if c.get("type") == "version-resolver"]
    assert fallback_resolvers == [
        {"type": "version-resolver", "semver-increment": "patch"},
    ]
    changelog_cats = [c for c in categories if c.get("type", "changelog") == "changelog"]
    for cat in changelog_cats:
        cat_labels = list(cat["when"]["labels"])
        assert cat_labels == sorted(
            cat_labels,
        ), f"Category {cat['title']!r} labels must be sorted"
        assert set(cat_labels) <= defined_labels, f"Category {cat['title']!r} references undefined labels"

    actual_changelog = tuple(
        (str(c["title"]), str(c["semver-increment"]), list(c["when"]["labels"])) for c in changelog_cats
    )
    assert actual_changelog == EXPECTED_CHANGELOG_CATEGORIES


def test_release_drafter_template_and_categories() -> None:
    """Validate .github/release-drafter.yml v8 category schema, semver-increment, and labels (#632, #821)."""
    _validate_release_drafter_config(
        _load_yaml(".github/release-drafter.yml"),
        _defined_label_names(),
    )


@pytest.mark.parametrize(
    ("mutator", "expected_match"),
    [
        (
            lambda c: c.update(
                {"change-template": "- $CHANGE_TITLE ($CHANGE_REFERENCE) $CHANGE_AUTHORS $TITLE"},
            ),
            r"Legacy v7 change-template variable '\$TITLE' removed in Release Drafter v8",
        ),
        (
            lambda c: c.update({"exclude-labels": ["release"]}),
            r"Deprecated top-level key 'exclude-labels'",
        ),
        (
            lambda c: c.update({"version-resolver": {"default": "patch"}}),
            r"Deprecated top-level key",
        ),
        (
            lambda c: c["categories"][0].update({"labels": ["breaking change"]}),
            r"Deprecated category",
        ),
        (
            lambda c: c["categories"][8]["when"]["labels"].reverse(),
            r"labels must be sorted",
        ),
        (
            lambda c: c["categories"][0]["when"]["labels"].append("undefined-lbl"),
            r"undefined labels",
        ),
        (
            lambda c: c["categories"][10].update({"title": "Ignored"}),
            r"pre-exclude must not set title",
        ),
    ],
)
def test_release_drafter_validator_rejects_deprecated_or_invalid_schema(
    mutator: Callable[[dict[str, Any]], object],
    expected_match: str,
) -> None:
    """Verify Release Drafter validator rejects deprecated v7 fields, unsorted lists, or unknown labels."""
    cfg = copy.deepcopy(_load_yaml(".github/release-drafter.yml"))
    mutator(cfg)
    with pytest.raises(AssertionError, match=expected_match):
        _validate_release_drafter_config(cfg, _defined_label_names())


def test_release_drafter_workflow_security_and_triggers() -> None:
    """Validate .github/workflows/release-drafter.yml triggers, SHA pinning, and permissions (#632)."""
    wf = _load_yaml(".github/workflows/release-drafter.yml")
    triggers = wf.get("on", wf.get(True))
    assert isinstance(triggers, dict)
    assert triggers.get("push") == {"branches": ["main"]}
    assert "workflow_dispatch" in triggers
    assert "pull_request_target" not in triggers
    assert wf.get("permissions") == {}
    job = wf["jobs"]["update-release-draft"]
    assert job.get("timeout-minutes") == 5
    assert job.get("permissions") == {"contents": "write", "pull-requests": "read"}
    steps = job.get("steps", [])
    assert len(steps) == 1
    step = steps[0]
    uses = str(step.get("uses", ""))
    assert re.fullmatch(r"release-drafter/release-drafter@[0-9a-f]{40}", uses)
    assert step.get("with", {}).get("config-name") == "release-drafter.yml"


@pytest.mark.parametrize(
    ("pr_title", "expected_rc"),
    [
        ("feat(cli): add new output flag (#632)", 0),
        ("feat(api)!: make TraversalConfig keyword-only", 0),
        ("fix(traversal): handle nested gitignore rules", 0),
        ("chore(deps): update dependency typer to v0.29.0", 0),
        ("chore(release): prepare v1.3.3", 0),
        ("ci(mergify): configure automated PR queue (#630)", 0),
        ("sec(audit): harden terminal control-sequence sanitizer", 0),
        ("Update README.md", 1),
        ("feat:missing space after colon", 1),
        ("unknown(cli): invalid commit type", 1),
        ("", 1),
    ],
)
def test_pr_title_workflow_script_execution(
    pr_title: str,
    expected_rc: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Execute `tools.workflows.validate_pr_title` configured in pr-title.yml (#632, #771)."""
    wf = _load_yaml(".github/workflows/pr-title.yml")
    triggers = wf.get("on", wf.get(True))
    assert isinstance(triggers, dict)
    pr_trigger = triggers.get("pull_request", {})
    assert pr_trigger.get("branches") == ["main"]
    assert set(pr_trigger.get("types", [])) == {
        "opened",
        "edited",
        "synchronize",
        "reopened",
    }
    assert wf.get("permissions") == {}
    script_step = assert_sparse_workflow_scripts_checkout(
        wf["jobs"]["validate-pr-title"],
        "tools.workflows.validate_pr_title",
    )
    assert script_step.get("env") == {
        "PR_TITLE": "${{ github.event.pull_request.title }}",
    }
    monkeypatch.setenv("PR_TITLE", pr_title)
    assert validate_pr_title.main() == expected_rc


def test_release_workflow_deletes_superseded_drafts() -> None:
    """Validate release.yml removes superseded draft releases before closing milestone (#632)."""
    release_wf = _load_yaml(".github/workflows/release.yml")
    rel_steps = release_wf["jobs"]["create-github-release"]["steps"]
    step_names = [s.get("name") for s in rel_steps]
    assert step_names.index("Create GitHub Release") < step_names.index(
        "Delete Superseded Draft Releases",
    )
    assert step_names.index("Delete Superseded Draft Releases") < step_names.index(
        "Close Release Milestone",
    )
