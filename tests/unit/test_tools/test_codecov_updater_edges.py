"""Edge-case unit tests for `tools/codecov_*` rules, AST updater, and CLI branches (#767)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from tools import codecov_yaml_updater as upd_mod
from tools import sync_codecov_components as sync_mod
from tools.codecov_component_rules import (
    build_expected_components,
    matches_codecov_path,
)
from tools.codecov_yaml_updater import (
    format_yaml_error,
    update_individual_components_yaml,
    write_validated_codecov_yaml,
)
from tools.sync_codecov_components import (
    audit_codecov_components,
    sync_codecov_components,
)

from tests.unit.conftest import REPO_ROOT


def _seed_repo(tmp_path: Path) -> Path:
    """Copy repository `.github/codecov.yml`, Python package, and Rust crate into `tmp_path`."""
    root = REPO_ROOT
    gh_dir = tmp_path / ".github"
    gh_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / ".github" / "codecov.yml", gh_dir / "codecov.yml")
    shutil.copytree(root / "src" / "findfmt", tmp_path / "src" / "findfmt")
    shutil.copytree(root / "findfmt_rs" / "src", tmp_path / "findfmt_rs" / "src")
    return gh_dir / "codecov.yml"


def test_rules_subpackage_unmapped_and_wildcard_matching(tmp_path: Path) -> None:
    """Cover unmapped Python subpackage discovery and single-segment wildcard matching."""
    _seed_repo(tmp_path)
    unknown_pkg_file = tmp_path / "src" / "findfmt" / "experimental_pkg" / "mod.py"
    unknown_pkg_file.parent.mkdir(parents=True)
    unknown_pkg_file.write_text('"""Unmapped subpackage."""\n', encoding="utf-8")
    _, unmapped = build_expected_components(tmp_path)
    assert "src/findfmt/experimental_pkg/mod.py" in unmapped
    assert matches_codecov_path(
        "findfmt_rs/src/walker_step.rs",
        "findfmt_rs/src/walker_*.rs",
    )
    assert not matches_codecov_path(
        "findfmt_rs/src/lib.rs",
        "findfmt_rs/src/walker_*.rs",
    )


def test_updater_layouts_and_error_formatting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover flow root, missing component_management, block without list, flow list, and markless error."""
    codecov_path = _seed_repo(tmp_path)
    expected, unmapped = build_expected_components(tmp_path)
    assert unmapped == []
    # 1. Plain YAMLError without problem_mark formats cleanly.
    plain_err = format_yaml_error(codecov_path, yaml.YAMLError("plain failure"))
    assert plain_err == f"YAML syntax error in {codecov_path}: plain failure"
    # 2. Flow-style root mapping expands to valid block YAML.
    flow_root = "{codecov: {require_ci_to_pass: true}}\n"
    out_flow_root = update_individual_components_yaml(
        flow_root,
        yaml.safe_load(flow_root),
        expected,
    )
    assert yaml.safe_load(out_flow_root)["component_management"]["individual_components"] == expected
    # 3. Missing component_management section appends canonical block after trimming trailing blanks.
    no_cm = "codecov:\n  require_ci_to_pass: true\n\n\n"
    codecov_path.write_text(no_cm, encoding="utf-8")
    assert sync_codecov_components(tmp_path, write=True) == 0
    # Idempotent second --write when already canonical hits no-op branch.
    assert sync_codecov_components(tmp_path, write=True) == 0
    # 4. Block component_management without individual_components inserts individual_components cleanly.
    cm_only_siblings = "component_management:\n  default_rules:\n    statuses: []\n"
    codecov_path.write_text(cm_only_siblings, encoding="utf-8")
    assert "Missing component_management.individual_components list" in audit_codecov_components(tmp_path)[0]
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    # 5. Block component_management with flow `individual_components: []` expands cleanly.
    cm_flow_ic = "component_management:\n  individual_components: []\n"
    codecov_path.write_text(cm_flow_ic, encoding="utf-8")
    assert any("Missing required components" in e for e in audit_codecov_components(tmp_path))
    assert sync_codecov_components(tmp_path, write=True) == 0

    # 6. NamedTemporaryFile failure before tmp_path assignment cleans up without AttributeError.

    def _boom_ntf(*_args: object, **_kwargs: object) -> object:
        msg = "cannot open temp file"
        raise OSError(msg)

    with monkeypatch.context() as mp:
        mp.setattr(upd_mod.tempfile, "NamedTemporaryFile", _boom_ntf)
        with pytest.raises(OSError, match="cannot open temp file"):
            write_validated_codecov_yaml(
                codecov_path,
                "codecov:\n  require_ci_to_pass: true\n",
            )


def test_audit_schema_errors_canonical_order_and_write_yaml_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover non-mapping entries, invalid component entries, canonical order mismatch, and write error."""
    codecov_path = _seed_repo(tmp_path)
    # Non-mapping entry inside individual_components.
    codecov_path.write_text(
        "component_management:\n  individual_components:\n    - bad\n",
        encoding="utf-8",
    )
    assert audit_codecov_components(tmp_path) == [
        "Non-mapping entry found in component_management.individual_components",
    ]
    # Invalid component dict (missing id/paths).
    codecov_path.write_text(
        "component_management:\n  individual_components:\n    - component_id: ''\n      paths: []\n",
        encoding="utf-8",
    )
    assert any("Invalid component entry" in e for e in audit_codecov_components(tmp_path))
    # Reversed component order triggers canonical order diagnostic and fails write=False.
    expected, _ = build_expected_components(tmp_path)
    reversed_cfg = {
        "component_management": {"individual_components": list(reversed(expected))},
    }
    codecov_path.write_text(
        yaml.safe_dump(reversed_cfg, sort_keys=False),
        encoding="utf-8",
    )
    assert audit_codecov_components(tmp_path) == [
        "component_management.individual_components in .github/codecov.yml is not canonical",
    ]
    assert sync_codecov_components(tmp_path, write=False) == 1

    # YAMLError raised during write_validated_codecov_yaml returns exit code 2.

    class _SyntheticYAMLError(yaml.YAMLError):
        pass

    def _bad_writer(_path: Path, _text: str) -> None:
        raise _SyntheticYAMLError

    with monkeypatch.context() as mp:
        mp.setattr(sync_mod, "write_validated_codecov_yaml", _bad_writer)
        assert sync_codecov_components(tmp_path, write=True) == 2
