"""End-to-end script and documentation tests for release provenance bundling (#864)."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.test_workflows.test_release_provenance import (
    _build_sigstore_bundle,
    _repo_root,
)


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("jq") is None,
    reason="POSIX sh and jq required for release_provenance.sh",
)
def test_release_provenance_script_end_to_end(tmp_path: Path) -> None:
    """Execute `tools/workflows/release_provenance.sh` across valid and invalid inputs."""
    script_path = _repo_root() / "tools" / "workflows" / "release_provenance.sh"
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    sample_payloads = {
        "findfmt-1.5.1.tar.gz": b"sdist-bytes",
        "findfmt-1.5.1-cp311-abi3-manylinux_2_17_x86_64.whl": b"native-wheel-bytes",
        "findfmt-1.5.1-py3-none-any.whl": b"pure-wheel-bytes",
    }
    for filename, payload in sample_payloads.items():
        (dist_dir / filename).write_bytes(payload)

    sha256sums_path = tmp_path / "release-provenance" / "SHA256SUMS"
    checksum_run = subprocess.run(
        [
            "sh",
            str(script_path),
            "generate-checksums",
            str(dist_dir),
            str(sha256sums_path),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert checksum_run.returncode == 0, checksum_run.stderr
    manifest_lines = sha256sums_path.read_text(encoding="utf-8").splitlines()
    expected_order = sorted(sample_payloads)
    assert [line.split("  ", 1)[1] for line in manifest_lines] == expected_order
    for name in expected_order:
        digest = hashlib.sha256(sample_payloads[name]).hexdigest()
        assert f"{digest}  {name}" in manifest_lines

    subjects = [
        {
            "name": name,
            "digest": {"sha256": hashlib.sha256(sample_payloads[name]).hexdigest()},
        }
        for name in expected_order
    ]
    subjects.append(
        {
            "name": "SHA256SUMS",
            "digest": {
                "sha256": hashlib.sha256(sha256sums_path.read_bytes()).hexdigest(),
            },
        },
    )
    bundle_file = tmp_path / "attestation.json"
    valid_bundle = _build_sigstore_bundle(subjects, "https://slsa.dev/provenance/v1")
    bundle_file.write_text(valid_bundle, encoding="utf-8")
    prov_dir = tmp_path / "release-provenance"
    ok_stage = subprocess.run(
        [
            "sh",
            str(script_path),
            "stage-bundles",
            str(bundle_file),
            str(prov_dir),
            "v1.5.1",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_stage.returncode == 0, ok_stage.stderr
    sigstore_asset = prov_dir / "findfmt-1.5.1-provenance.sigstore.json"
    intoto_asset = prov_dir / "findfmt-1.5.1.intoto.jsonl"
    assert sigstore_asset.read_text(encoding="utf-8") == valid_bundle
    assert intoto_asset.read_text(encoding="utf-8") == valid_bundle
    bad_count_bundle = tmp_path / "bad_count.json"
    bad_count_bundle.write_text(
        _build_sigstore_bundle(subjects[:-1], "https://slsa.dev/provenance/v1"),
        encoding="utf-8",
    )
    bad_count = subprocess.run(
        [
            "sh",
            str(script_path),
            "stage-bundles",
            str(bad_count_bundle),
            str(prov_dir),
            "v1.5.1",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_count.returncode != 0
    bad_pred_bundle = tmp_path / "bad_predicate.json"
    bad_pred_bundle.write_text(
        _build_sigstore_bundle(subjects, "https://cyclonedx.org/bom"),
        encoding="utf-8",
    )
    bad_pred = subprocess.run(
        [
            "sh",
            str(script_path),
            "stage-bundles",
            str(bad_pred_bundle),
            str(prov_dir),
            "v1.5.1",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_pred.returncode != 0
    for invalid_tag in ("1.5.1", "vfoo", "v1.5.1/../evil"):
        bad_tag = subprocess.run(
            [
                "sh",
                str(script_path),
                "stage-bundles",
                str(bundle_file),
                str(prov_dir),
                invalid_tag,
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert bad_tag.returncode == 1

    bad_mode = subprocess.run(
        ["sh", str(script_path), "unknown"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_mode.returncode == 2


def test_immutable_release_and_attestation_docs() -> None:
    """Verify `SECURITY.md` and `CONTRIBUTING.md` document immutable releases and bundle verification."""
    repo = _repo_root()
    security_md = (repo / "SECURITY.md").read_text(encoding="utf-8")
    contributing_md = (repo / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for token in (
        "Immutable Releases",
        "attest-distributions",
        "SHA256SUMS",
        "-provenance.sigstore.json",
        ".intoto.jsonl",
        "gh attestation trusted-root",
        "gh attestation verify",
        "--bundle",
        "--custom-trusted-root",
        "sha256sum --ignore-missing -c SHA256SUMS",
        "workflow_dispatch",
    ):
        assert token in security_md, f"SECURITY.md missing {token!r}"

    for token in (
        "Immutable Releases",
        "Re-run failed jobs",
        "workflow_dispatch",
        "gh attestation verify",
        "sha256sum --ignore-missing -c SHA256SUMS",
    ):
        assert token in contributing_md, f"CONTRIBUTING.md missing {token!r}"
