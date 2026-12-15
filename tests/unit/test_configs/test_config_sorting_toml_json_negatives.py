"""Negative violation and config-consolidation tests for TOML/JSON repository configs (#742, #751)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest

from tests.unit.test_configs.test_config_sorting_toml_json import (
    _load_all_bundles,
    _load_toml,
    _repo_root,
    _validate_bundle,
)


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

    for relocated_file in (
        ".github/codecov.yml",
        ".github/mergify.yml",
        ".github/renovate.json",
    ):
        assert (root / relocated_file).is_file(), f"Missing relocated config: {relocated_file}"

    for retained_root_file in (
        ".coderabbit.yaml",
        ".gitguardian.yaml",
        ".mdformat.toml",
        ".trivyignore.yaml",
        "cliff.toml",
    ):
        assert (root / retained_root_file).is_file(), f"Expected standalone config: {retained_root_file}"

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
            lambda b: b["pyproject"]["tool"]["codespell"].update(
                {"skip": "./dist,./build"},
            ),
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
