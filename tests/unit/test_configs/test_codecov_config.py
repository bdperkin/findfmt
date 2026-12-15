"""Tests for Codecov py_*/rs_* component partition and tools/sync_codecov_components.py (#767)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Self

import pytest
import yaml
from tools import codecov_yaml_updater
from tools.codecov_yaml_updater import write_validated_codecov_yaml
from tools.sync_codecov_components import (
    REQUIRED_PY_COMPONENTS,
    REQUIRED_RS_COMPONENTS,
    audit_codecov_components,
    discover_coverable_modules,
    main,
    matches_codecov_path,
    sync_codecov_components,
)

from tests.unit.conftest import REPO_ROOT


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def _seed_minimal_repo(tmp_path: Path) -> None:
    """Create a minimal synthetic repository tree with all 12 required py_*/rs_* subsystems."""
    root = _repo_root()
    gh_dir = tmp_path / ".github"
    gh_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / ".github" / "codecov.yml", gh_dir / "codecov.yml")
    shutil.copytree(root / "src" / "findfmt", tmp_path / "src" / "findfmt")
    shutil.copytree(root / "findfmt_rs" / "src", tmp_path / "findfmt_rs" / "src")


def test_live_codecov_components_form_exhaustive_disjoint_partition() -> None:
    """Verify repository .github/codecov.yml covers every Python and non-test Rust module once (#767)."""
    root = _repo_root()
    assert audit_codecov_components(root) == []
    assert sync_codecov_components(root, write=False) == 0
    py_files, rs_files = discover_coverable_modules(root)
    assert py_files
    assert rs_files
    assert not any(f.endswith("_tests.rs") for f in rs_files)
    with (root / ".github" / "codecov.yml").open(encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    comps = cfg["component_management"]["individual_components"]
    comp_ids = {c["component_id"] for c in comps}
    assert set(REQUIRED_PY_COMPONENTS) <= comp_ids
    assert set(REQUIRED_RS_COMPONENTS) <= comp_ids
    assert "findfmt_rs" not in comp_ids
    for src_file in [*py_files, *rs_files]:
        owners = [
            c["component_id"]
            for c in comps
            if any(matches_codecov_path(src_file, str(p)) for p in c["paths"])
        ]
        assert len(owners) == 1, f"{src_file} matched {owners}"


def test_sync_codecov_components_detects_unmapped_orphaned_stale_and_overlapping_paths(
    tmp_path: Path,
) -> None:
    """Verify audit catches unmapped modules, stale patterns, overlapping paths, and monolithic IDs (#767)."""
    assert sync_codecov_components(tmp_path, write=False) == 2
    assert audit_codecov_components(tmp_path) == [
        f"Missing .github/codecov.yml at {tmp_path / '.github' / 'codecov.yml'}",
    ]
    _seed_minimal_repo(tmp_path)
    assert sync_codecov_components(tmp_path, write=False) == 0
    # 1. Unclassified top-level Python module and unclassified Rust module fail check and --write.
    rogue_py = tmp_path / "src" / "findfmt" / "unclassified_mod.py"
    rogue_rs = tmp_path / "findfmt_rs" / "src" / "unclassified_mod.rs"
    rogue_py.write_text('"""Unmapped module."""\n', encoding="utf-8")
    rogue_rs.write_text("//! Unmapped Rust module.\n", encoding="utf-8")
    assert sync_codecov_components(tmp_path, write=False) == 1
    assert sync_codecov_components(tmp_path, write=True) == 1
    errs = audit_codecov_components(tmp_path)
    assert any("unclassified_mod.py" in e for e in errs)
    assert any("unclassified_mod.rs" in e for e in errs)
    rogue_py.unlink()
    rogue_rs.unlink()
    # 2. New Rust helper under a known prefix (e.g. walker_metrics.rs) is flagged until --sync updates YAML.
    new_walker_rs = tmp_path / "findfmt_rs" / "src" / "walker_metrics.rs"
    new_walker_rs.write_text("//! New walker helper.\n", encoding="utf-8")
    orphan_errs = audit_codecov_components(tmp_path)
    assert any("Orphaned source module" in e and "walker_metrics.rs" in e for e in orphan_errs)
    assert main(["--sync", "--root", str(tmp_path)]) == 0
    assert main(["--root", str(tmp_path)]) == 0
    assert "findfmt_rs/src/walker_metrics.rs" in (tmp_path / ".github" / "codecov.yml").read_text(
        encoding="utf-8",
    )
    # 3. Deleting that file leaves a stale path in .github/codecov.yml until --write repairs it.
    new_walker_rs.unlink()
    stale_errs = audit_codecov_components(tmp_path)
    assert any("Stale path pattern" in e and "walker_metrics.rs" in e for e in stale_errs)
    assert main(["--write", "--root", str(tmp_path)]) == 0
    assert audit_codecov_components(tmp_path) == []
    # 4. Overlapping component patterns and monolithic findfmt_rs are rejected.
    codecov_path = tmp_path / ".github" / "codecov.yml"
    with codecov_path.open(encoding="utf-8") as fh:
        mutated = yaml.safe_load(fh)

    mutated["component_management"]["individual_components"].append(
        {
            "component_id": "findfmt_rs",
            "name": "mismatch_name",
            "paths": ["findfmt_rs/src/lib.rs"],
        },
    )
    codecov_path.write_text(yaml.safe_dump(mutated, sort_keys=False), encoding="utf-8")
    overlap_errs = audit_codecov_components(tmp_path)
    assert any("Monolithic component 'findfmt_rs'" in e for e in overlap_errs)
    assert any("name 'mismatch_name' must match component_id" in e for e in overlap_errs)
    assert any("matches multiple components" in e for e in overlap_errs)
    # Repair via --write restores canonical YAML cleanly, even if EOF lacks a trailing newline.
    codecov_path.write_text(
        yaml.safe_dump(mutated, sort_keys=False).rstrip("\n"),
        encoding="utf-8",
    )
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    # 5. Column-zero comments inside individual_components and sibling default_rules are handled cleanly.
    commented_yaml = (
        "codecov:\n"
        "  require_ci_to_pass: true\n\n"
        "component_management:\n"
        "  default_rules:\n"
        "    statuses:\n"
        "      - type: project\n"
        "        target: 100%\n"
        "  individual_components:\n"
        "# column-zero comment before entries\n"
        "    - component_id: py_core\n"
        "      name: py_core\n"
        "      paths:\n"
        "        - src/findfmt/stale_removed.py\n\n"
        "# top-level comment before flags\n"
        "flags:\n"
        "  unittests:\n"
        "    carryforward: true\n"
    )
    codecov_path.write_text(commented_yaml, encoding="utf-8")
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    repaired_text = codecov_path.read_text(encoding="utf-8")
    assert "# top-level comment before flags" in repaired_text
    assert "stale_removed.py" not in repaired_text
    repaired_data = yaml.safe_load(repaired_text)
    assert repaired_data["component_management"]["default_rules"] == {
        "statuses": [{"type": "project", "target": "100%"}],
    }


def test_codecov_sync_error_branches_and_flow_mappings(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify non-mapping root, duplicate IDs, malformed YAML exit code 2, and flow-style expansion."""
    _seed_minimal_repo(tmp_path)
    codecov_path = tmp_path / ".github" / "codecov.yml"
    # 1. Duplicate component_id in individual_components is reported by audit_codecov_components.
    with codecov_path.open(encoding="utf-8") as fh:
        dup_cfg = yaml.safe_load(fh)

    dup_cfg["component_management"]["individual_components"].append(
        dict(dup_cfg["component_management"]["individual_components"][0]),
    )
    codecov_path.write_text(yaml.safe_dump(dup_cfg, sort_keys=False), encoding="utf-8")
    dup_errs = audit_codecov_components(tmp_path)
    assert any("Duplicate component_id in .github/codecov.yml: 'py_classifier'" in e for e in dup_errs)
    # 2. Non-mapping YAML root returns validation error and exit code 2 without corrupting the file.
    codecov_path.write_text("- not\n- a mapping\n", encoding="utf-8")
    assert audit_codecov_components(tmp_path) == [
        "Invalid .github/codecov.yml root (expected YAML mapping)",
    ]
    assert main(["--write", "--root", str(tmp_path)]) == 2
    assert codecov_path.read_text(encoding="utf-8") == "- not\n- a mapping\n"
    # 3. Malformed YAML reports file + line/column to stderr and returns exit code 2 without traceback.
    codecov_path.write_text("component_management: [\n", encoding="utf-8")
    assert any("YAML syntax error" in e for e in audit_codecov_components(tmp_path))
    assert main(["--root", str(tmp_path)]) == 2
    assert main(["--write", "--root", str(tmp_path)]) == 2
    err_out = capsys.readouterr().err
    assert str(codecov_path) in err_out
    assert "YAML syntax error" in err_out
    # 4. Flow-style component_management mappings expand cleanly while preserving sibling settings.
    codecov_path.write_text(
        "codecov:\n  require_ci_to_pass: true\ncomponent_management: {}\n",
        encoding="utf-8",
    )
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    flow_with_siblings = (
        "codecov:\n"
        "  require_ci_to_pass: true\n"
        "component_management: {default_rules: {statuses: [{type: project, target: 100%}]}}\n"
    )
    codecov_path.write_text(flow_with_siblings, encoding="utf-8")
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    expanded = yaml.safe_load(codecov_path.read_text(encoding="utf-8"))
    assert expanded["component_management"]["default_rules"] == {
        "statuses": [{"type": "project", "target": "100%"}],
    }


def test_duplicate_yaml_keys_aliased_mappings_and_atomic_writer_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify duplicate keys fail with exit 2, aliases expand in place, and atomic writes clean up."""
    _seed_minimal_repo(tmp_path)
    codecov_path = tmp_path / ".github" / "codecov.yml"
    # 1. Duplicate mapping keys return exit code 2 and leave .github/codecov.yml completely unchanged.
    dup_key_yaml = "component_management:\n  individual_components: []\n  individual_components: []\n"
    codecov_path.write_text(dup_key_yaml, encoding="utf-8")
    assert any("duplicate key" in e for e in audit_codecov_components(tmp_path))
    assert main(["--root", str(tmp_path)]) == 2
    assert main(["--write", "--root", str(tmp_path)]) == 2
    assert codecov_path.read_text(encoding="utf-8") == dup_key_yaml
    # 2. Aliased component_management (*cm) expands at component_management without mutating shared (&cm).
    aliased_yaml = (
        "shared: &cm\n"
        "  default_rules:\n"
        "    statuses: []\n"
        "  individual_components: []\n\n"
        "component_management: *cm\n"
    )
    codecov_path.write_text(aliased_yaml, encoding="utf-8")
    assert sync_codecov_components(tmp_path, write=True) == 0
    assert audit_codecov_components(tmp_path) == []
    aliased_after = codecov_path.read_text(encoding="utf-8")
    assert "shared: &cm\n  default_rules:\n    statuses: []\n  individual_components: []\n" in aliased_after
    parsed_after = yaml.safe_load(aliased_after)
    assert parsed_after["shared"]["individual_components"] == []
    assert parsed_after["component_management"]["default_rules"] == {"statuses": []}
    # 3. Direct tests for write_validated_codecov_yaml failure branches and temp-file cleanup.
    baseline = codecov_path.read_text(encoding="utf-8")
    with pytest.raises(yaml.YAMLError, match="not a YAML mapping"):
        write_validated_codecov_yaml(codecov_path, "- not\n- a mapping\n")

    assert codecov_path.read_text(encoding="utf-8") == baseline
    assert list((tmp_path / ".github").glob(".codecov.yml.*")) == []

    class _FailingWriteTempFile:
        def __init__(self, _mode: str, **kwargs) -> None:
            path = Path(kwargs["dir"]) / f"{kwargs['prefix']}simulated"
            path.write_text("", encoding="utf-8")
            self.name = str(path)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc_info) -> None:
            return None

        def write(self, _data: str) -> int:
            msg = "simulated disk full"
            raise OSError(msg)

    with monkeypatch.context() as mp:
        mp.setattr(
            codecov_yaml_updater.tempfile,
            "NamedTemporaryFile",
            _FailingWriteTempFile,
        )
        with pytest.raises(OSError, match="simulated disk full"):
            write_validated_codecov_yaml(
                codecov_path,
                "codecov:\n  require_ci_to_pass: true\n",
            )

    assert codecov_path.read_text(encoding="utf-8") == baseline
    assert list((tmp_path / ".github").glob(".codecov.yml.*")) == []

    def _failing_replace(_self: Path, _target: Path) -> Path:
        msg = "simulated replace failure"
        raise OSError(msg)

    with monkeypatch.context() as mp:
        mp.setattr(Path, "replace", _failing_replace)
        with pytest.raises(OSError, match="simulated replace failure"):
            write_validated_codecov_yaml(
                codecov_path,
                "codecov:\n  require_ci_to_pass: true\n",
            )

    assert codecov_path.read_text(encoding="utf-8") == baseline
    assert list((tmp_path / ".github").glob(".codecov.yml.*")) == []
