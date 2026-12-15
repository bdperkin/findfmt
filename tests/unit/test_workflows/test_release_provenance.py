"""Tests for release checksums, Sigstore/SLSA provenance, and immutable release posture (#864)."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import yaml

SHA_PINNED_USES_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_release_workflow() -> dict[str, Any]:
    """Load and parse `.github/workflows/release.yml`."""
    workflow_path = _repo_root() / ".github" / "workflows" / "release.yml"
    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _load_release_provenance_workflow() -> dict[str, Any]:
    """Load and parse `.github/workflows/_release-provenance.yml`."""
    workflow_path = _repo_root() / ".github" / "workflows" / "_release-provenance.yml"
    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _step_by_name(job: dict[str, Any], step_name: str) -> dict[str, Any]:
    """Return the unique step in `job` with `name == step_name`."""
    matches = [step for step in job.get("steps", []) if step.get("name") == step_name]
    assert len(matches) == 1, f"Expected unique step {step_name!r}"
    return matches[0]


def _build_sigstore_bundle(subjects: list[dict[str, Any]], predicate_type: str) -> str:
    """Construct a synthetic single-line JSONL Sigstore v0.3 attestation bundle."""
    statement = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": subjects,
        "predicateType": predicate_type,
        "predicate": {
            "buildDefinition": {
                "buildType": "https://actions.github.io/buildtypes/workflow/v1",
            },
        },
    }
    payload_b64 = base64.b64encode(json.dumps(statement).encode("utf-8")).decode(
        "ascii",
    )
    bundle = {
        "mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
        "verificationMaterial": {
            "certificate": {"rawBytes": "ZHVtbXk="},
            "tlogEntries": [],
        },
        "dsseEnvelope": {
            "payload": payload_b64,
            "payloadType": "application/vnd.in-toto+json",
            "signatures": [{"sig": "ZHVtbXktc2ln"}],
        },
    }
    return json.dumps(bundle) + "\n"


def test_attest_distributions_job_contract() -> None:
    """Validate least-privilege OIDC isolation and SHA-pinned attestation inputs on `attest-distributions`."""
    workflow = _load_release_workflow()
    caller = workflow["jobs"]["attest-distributions"]
    assert caller["needs"] == ["build-distributions", "publish-pypi"]
    assert "environment" not in caller
    assert caller["permissions"] == {
        "contents": "read",
        "id-token": "write",
        "attestations": "write",
    }
    assert caller["uses"] == "./.github/workflows/_release-provenance.yml"
    assert caller["with"] == {
        "ref": "${{ inputs.tag || github.ref }}",
        "release_tag": "${{ inputs.tag || github.ref_name }}",
    }
    sub_wf = _load_release_provenance_workflow()
    assert sub_wf["permissions"] == {"contents": "read"}
    assert sub_wf["env"] == {"RELEASE_TAG": "${{ inputs.release_tag }}"}
    job = sub_wf["jobs"]["attest-distributions"]
    assert job["runs-on"] == "ubuntu-latest"
    assert job["timeout-minutes"] == 10
    assert "environment" not in job
    assert job["permissions"] == {
        "contents": "read",
        "id-token": "write",
        "attestations": "write",
    }
    assert not any("gh-action-pypi-publish" in str(s.get("uses", "")) for s in job["steps"])
    checkout_step = _step_by_name(job, "Checkout Workflow Scripts")
    assert SHA_PINNED_USES_RE.fullmatch(str(checkout_step["uses"]))
    assert checkout_step["with"] == {
        "ref": "${{ inputs.ref }}",
        "fetch-depth": 1,
        "persist-credentials": False,
        "sparse-checkout": "tools/workflows",
    }
    checksum_step = _step_by_name(job, "Generate SHA256SUMS Manifest")
    assert checksum_step["run"] == (
        "./tools/workflows/release_provenance.sh generate-checksums dist release-provenance/SHA256SUMS"
    )
    attest_step = _step_by_name(job, "Attest Distribution Build Provenance")
    assert attest_step["id"] == "attest"
    assert SHA_PINNED_USES_RE.fullmatch(str(attest_step["uses"]))
    assert str(attest_step["uses"]).startswith("actions/attest@")
    subject_lines = [line.strip() for line in str(attest_step["with"]["subject-path"]).splitlines() if line]
    assert subject_lines == ["dist/*", "release-provenance/SHA256SUMS"]
    stage_step = _step_by_name(job, "Stage Release Provenance & Sigstore Bundles")
    assert stage_step["env"] == {
        "ATTESTATION_BUNDLE_PATH": "${{ steps.attest.outputs.bundle-path }}",
    }
    assert "${{" not in str(
        stage_step["run"],
    ), "Avoid template expressions inside shell `run:` blocks"
    assert " ".join(str(stage_step["run"]).split()) == (
        './tools/workflows/release_provenance.sh stage-bundles "$ATTESTATION_BUNDLE_PATH" '
        'release-provenance "$RELEASE_TAG"'
    )
    upload_step = _step_by_name(job, "Upload Release Provenance Artifacts")
    assert SHA_PINNED_USES_RE.fullmatch(str(upload_step["uses"]))
    assert upload_step["with"] == {
        "name": "release-provenance",
        "path": "release-provenance/*",
        "if-no-files-found": "error",
    }


def test_create_github_release_attaches_provenance_atomically() -> None:
    """Validate `create-github-release` attaches `dist/*` and `release-provenance/*` atomically."""
    workflow = _load_release_workflow()
    job = workflow["jobs"]["create-github-release"]
    assert job["needs"] == [
        "build-distributions",
        "publish-pypi",
        "attest-distributions",
    ]
    assert job["permissions"] == {"contents": "write", "issues": "write"}
    step_names = [s.get("name") for s in job["steps"]]
    dl_dist_idx = step_names.index("Download Distribution Artifacts")
    dl_prov_idx = step_names.index("Download Release Provenance Artifacts")
    create_idx = step_names.index("Create GitHub Release")
    assert dl_dist_idx < create_idx
    assert dl_prov_idx < create_idx
    dl_prov = job["steps"][dl_prov_idx]
    assert SHA_PINNED_USES_RE.fullmatch(str(dl_prov["uses"]))
    assert dl_prov["with"] == {
        "name": "release-provenance",
        "path": "release-provenance",
    }
    gh_release = job["steps"][create_idx]
    assert SHA_PINNED_USES_RE.fullmatch(str(gh_release["uses"]))
    assert str(gh_release["uses"]).startswith("softprops/action-gh-release@")
    release_with = gh_release["with"]
    assert release_with["draft"] is False
    assert release_with["prerelease"] is False
    assert release_with["fail_on_unmatched_files"] is True
    file_globs = [line.strip() for line in str(release_with["files"]).splitlines() if line]
    assert file_globs == ["dist/*", "release-provenance/*"]
