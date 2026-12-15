"""Unit tests for wheel license bundling metadata and Rust license audit documentation (#579)."""

from __future__ import annotations

import shutil
import zipfile
from email.parser import HeaderParser
from pathlib import Path

import pytest
from hatchling.builders.wheel import WheelBuilder

from tests.unit.conftest import REPO_ROOT

ROOT = REPO_ROOT


def test_wheel_metadata_bundles_project_and_third_party_licenses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify built wheels emit PEP 639 License-Expression/License-File headers and bundle both files."""
    monkeypatch.setenv("HATCH_MATURIN_DISABLE", "1")
    proj_dir = tmp_path / "pkg"
    (proj_dir / "src" / "findfmt").mkdir(parents=True)
    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    pyproject_text = pyproject_text.replace(
        'dynamic = [ "version" ]',
        'version = "0.0.0"',
    )
    (proj_dir / "pyproject.toml").write_text(pyproject_text, encoding="utf-8")
    shutil.copy(ROOT / "README.md", proj_dir / "README.md")
    shutil.copy(ROOT / "LICENSE", proj_dir / "LICENSE")
    shutil.copy(ROOT / "THIRD_PARTY_LICENSES.md", proj_dir / "THIRD_PARTY_LICENSES.md")
    shutil.copytree(ROOT / "tools", proj_dir / "tools")
    (proj_dir / "src" / "findfmt" / "__init__.py").write_text(
        '"""Stub."""\n',
        encoding="utf-8",
    )
    (proj_dir / "src" / "findfmt" / "py.typed").write_text("", encoding="utf-8")
    out_dir = tmp_path / "dist"
    built = next(
        WheelBuilder(str(proj_dir)).build(directory=str(out_dir), versions=["standard"]),
    )
    wheel_path = Path(built)
    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
        metadata_entry = next(n for n in names if n.endswith(".dist-info/METADATA"))
        headers = HeaderParser().parsestr(zf.read(metadata_entry).decode("utf-8"))
        assert headers.get("License-Expression") == "MIT"
        assert sorted(headers.get_all("License-File") or []) == [
            "LICENSE",
            "THIRD_PARTY_LICENSES.md",
        ]
        dist_info_prefix = metadata_entry.removesuffix("METADATA")
        bundled_mit = zf.read(f"{dist_info_prefix}licenses/LICENSE")
        bundled_third_party = zf.read(
            f"{dist_info_prefix}licenses/THIRD_PARTY_LICENSES.md",
        )
        assert bundled_mit == (ROOT / "LICENSE").read_bytes()
        assert bundled_third_party == (ROOT / "THIRD_PARTY_LICENSES.md").read_bytes()


def test_security_and_contributing_docs_cover_rust_license_auditing() -> None:
    """Verify SECURITY.md and CONTRIBUTING.md document cargo-deny and cargo-about auditing (#579)."""
    security_md = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    contributing_md = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for doc_name, content in (
        ("SECURITY.md", security_md),
        ("CONTRIBUTING.md", contributing_md),
    ):
        assert "findfmt_rs/deny.toml" in content, f"{doc_name} must reference findfmt_rs/deny.toml"
        assert "cargo deny" in content, f"{doc_name} must document cargo deny command"
        assert "THIRD_PARTY_LICENSES.md" in content, f"{doc_name} must reference THIRD_PARTY_LICENSES.md"
