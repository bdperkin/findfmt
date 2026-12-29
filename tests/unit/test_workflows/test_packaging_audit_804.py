"""Regression tests for Issue #804 packaging, fuzz lockfile, and maturin pin hygiene."""

from __future__ import annotations

import re
import shutil
import tomllib
from typing import TYPE_CHECKING

import yaml
from tools.sync_pre_commit_deps import _sync_maturin_pins, sync_deps

from tests.unit.conftest import REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_maturin_version_parity_check_and_write_roundtrip(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify sync_pre_commit_deps enforces and repairs maturin versions and hashes."""
    shutil.copy2(REPO_ROOT / "uv.lock", tmp_path / "uv.lock")
    shutil.copy2(REPO_ROOT / ".pre-commit-config.yaml", tmp_path / ".pre-commit-config.yaml")
    cfl_dir = tmp_path / ".clusterfuzzlite"
    cfl_dir.mkdir()
    orig_cfl = (REPO_ROOT / ".clusterfuzzlite" / "build-requirements.txt").read_text(encoding="utf-8")
    cfl_file = cfl_dir / "build-requirements.txt"
    cfl_file.write_text(orig_cfl, encoding="utf-8")

    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    orig_wf = (REPO_ROOT / ".github" / "workflows" / "_release-wheels.yml").read_text(encoding="utf-8")
    wf_file = wf_dir / "_release-wheels.yml"
    wf_file.write_text(orig_wf, encoding="utf-8")

    # Clean repository copies pass without drift.
    assert sync_deps(tmp_path, write=False) == 0
    assert _sync_maturin_pins(tmp_path, {}, write=False) == []

    # Introduce both version and hash drift in ClusterFuzzLite requirements and release workflow.
    locked_maturin = next(
        pkg["version"]
        for pkg in tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
        if pkg.get("name") == "maturin"
    )
    cfl_file.write_text(
        "# Header comment\nmaturin==0.0.1 \\\n    --hash=sha256:" + ("0" * 64) + "\n",
        encoding="utf-8",
    )
    wf_file.write_text(
        orig_wf.replace(f"maturin-version: v{locked_maturin}", "maturin-version: v0.0.1", 1),
        encoding="utf-8",
    )
    assert sync_deps(tmp_path, write=False) == 1
    assert sync_deps(tmp_path, write=True) == 0
    assert sync_deps(tmp_path, write=False) == 0
    assert cfl_file.read_text(encoding="utf-8") == (
        "# Header comment\n" + orig_cfl[orig_cfl.index("maturin==") :]
    )
    assert wf_file.read_text(encoding="utf-8") == orig_wf

    # Restore exact repo file, then introduce hash-only drift (matching version, stale hashes).
    cfl_file.write_text(
        orig_cfl.replace("--hash=sha256:", "--hash=sha256:0", 1),
        encoding="utf-8",
    )
    capsys.readouterr()
    assert sync_deps(tmp_path, write=False) == 1
    assert f"{locked_maturin} (hashes)" in capsys.readouterr().err
    assert sync_deps(tmp_path, write=True) == 0
    assert cfl_file.read_text(encoding="utf-8") == orig_cfl
    assert sync_deps(tmp_path, write=False) == 0

    # Calling _sync_maturin_pins without locked_hashes updates version while preserving existing hashes.
    drifted_ver_only = orig_cfl.replace(f"maturin=={locked_maturin}", "maturin==0.0.1", 1)
    cfl_file.write_text(drifted_ver_only, encoding="utf-8")
    assert _sync_maturin_pins(tmp_path, {"maturin": locked_maturin}, write=True) == [
        (".clusterfuzzlite/build-requirements.txt", "0.0.1", locked_maturin),
    ]
    assert cfl_file.read_text(encoding="utf-8") == orig_cfl


def test_dependabot_monitors_fuzz_cargo_directory_and_security_policy() -> None:
    """Verify .github/dependabot.yml covers both /findfmt_rs and /findfmt_rs/fuzz Cargo lockfiles."""
    dependabot = yaml.safe_load((REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    cargo_entries = {
        entry["directory"]: entry
        for entry in dependabot["updates"]
        if entry.get("package-ecosystem") == "cargo"
    }
    assert "/findfmt_rs" in cargo_entries
    assert "/findfmt_rs/fuzz" in cargo_entries
    fuzz_entry = cargo_entries["/findfmt_rs/fuzz"]
    assert fuzz_entry["open-pull-requests-limit"] == 0
    assert fuzz_entry["cooldown"]["default-days"] == 7


def test_about_hbs_unescaped_names_and_third_party_licenses_sync() -> None:
    """Verify about.hbs avoids HTML quote escaping and THIRD_PARTY_LICENSES.md tracks Cargo.toml."""
    about_hbs = (REPO_ROOT / "findfmt_rs" / "about.hbs").read_text(encoding="utf-8")
    assert "{{{name}}}" in about_hbs
    assert re.search(r"(?<!\{)\{\{name\}\}(?!\})", about_hbs) is None

    cargo_ver = tomllib.loads((REPO_ROOT / "findfmt_rs" / "Cargo.toml").read_text(encoding="utf-8"))[
        "package"
    ]["version"]
    tpl_text = (REPO_ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    assert "&quot;" not in tpl_text
    found_versions = re.findall(r"\[`findfmt_rs` `([^`]+)`\]", tpl_text)
    assert found_versions
    assert set(found_versions) == {cargo_ver}


def test_dependency_matrix_workflow_provisions_rust_toolchain_and_cache() -> None:
    """Verify dependency-matrix.yml installs stable Rust toolchain and caches findfmt_rs builds."""
    wf = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "dependency-matrix.yml").read_text("utf-8"))
    steps = wf["jobs"]["dependency-matrix"]["steps"]
    uses_list = [str(step.get("uses", "")) for step in steps]
    assert any(u.startswith("dtolnay/rust-toolchain@") for u in uses_list)
    assert any(u.startswith("Swatinem/rust-cache@") for u in uses_list)
