"""Negative violation tests for repository YAML configuration sorting validators (#742)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest

from tests.unit.test_configs.test_config_sorting_yaml import (
    _load_yaml_bundle,
    _validate_yaml_bundle,
)


@pytest.mark.parametrize(
    ("mutator", "expected_match"),
    [
        (
            lambda b: b["dependabot"]["updates"][0].update(
                {"groups": {"z": {}, "a": {}}},
            ),
            r"dependabot\.yml cargo\.groups keys must be sorted",
        ),
        (
            lambda b: b.update({"labeler": {"z": [], "a": []}}),
            r"\.github/labeler\.yml keys must be sorted",
        ),
        (
            lambda b: b["labels_data"].append(
                {"color": "fff", "name": "zzz", "description": "bad"},
            ),
            r"follow \['name', 'color', 'description'\]",
        ),
        (
            lambda b: b.update(
                {
                    "labels_raw": b["labels_raw"].replace(
                        "- name: bug",
                        "- name: zzz_unsorted",
                        1,
                    ),
                },
            ),
            r"Section '__core__' labels must be sorted",
        ),
        (
            lambda b: b.update(
                {
                    "labels_raw": b["labels_raw"].replace("- name: size:S\n", "") + "- name: size:S\n",
                },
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
            lambda b: b["workflows"].update(
                {"ci.yml": {"jobs": {}, "name": "CI", "on": {}}},
            ),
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
