"""Unit tests for Trivy security workflows, `.trivyignore.yaml`, and SBOM attestation (#818)."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pytest

from tests.unit.conftest import REPO_ROOT, load_repo_yaml

ACTION_SHA_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_trivyignore_policy(cfg: dict[str, Any]) -> None:
    """Enforce `.trivyignore.yaml` schema, justification, path scoping, and CVE expiration rules."""
    expected_keys = {"vulnerabilities", "misconfigurations", "secrets", "licenses"}
    assert set(cfg) == expected_keys, f"Unexpected top-level keys in .trivyignore.yaml: {set(cfg)}"
    for key in expected_keys:
        entries = cfg[key]
        assert isinstance(entries, list), f".trivyignore.yaml {key} must be a list"
        for entry in entries:
            assert isinstance(
                entry,
                dict,
            ), f".trivyignore.yaml {key} entries must be mappings"
            rule_id = str(entry.get("id") or "").strip()
            statement = str(entry.get("statement") or "").strip()
            assert rule_id, f".trivyignore.yaml {key} entry missing non-empty 'id'"
            assert statement, f".trivyignore.yaml {key} entry {rule_id!r} missing 'statement' rationale"

    for vuln in cfg["vulnerabilities"]:
        exp = vuln.get("expired_at")
        valid_exp = isinstance(exp, dt.date) or (isinstance(exp, str) and bool(ISO_DATE_RE.match(exp)))
        assert valid_exp, f"CVE suppression {vuln.get('id')!r} must set expired_at: YYYY-MM-DD"

    for misconfig in cfg["misconfigurations"]:
        paths = misconfig.get("paths")
        assert isinstance(
            paths,
            list,
        ), f"Misconfiguration {misconfig.get('id')!r} must set list 'paths:'"
        assert paths, f"Misconfiguration suppression {misconfig.get('id')!r} must scope 'paths:' narrowly"
        assert "Dockerfile" not in paths, "Never suppress misconfigurations on production root Dockerfile"


def _assert_trivy_action_step(
    step: dict[str, Any],
    *,
    expected_scan_type: str,
) -> dict[str, Any]:
    """Assert `step` invokes SHA-pinned `aquasecurity/trivy-action` with `.trivyignore.yaml`."""
    uses = str(step.get("uses", ""))
    assert uses.startswith("aquasecurity/trivy-action@")
    assert ACTION_SHA_RE.fullmatch(uses) is not None, f"Unpinned trivy-action uses: {uses!r}"
    with_cfg = step.get("with", {})
    assert isinstance(with_cfg, dict)
    assert with_cfg.get("scan-type") == expected_scan_type
    assert with_cfg.get("cache-dir") == "${{ runner.temp }}/trivy-cache"
    assert with_cfg.get("trivyignores") == ".trivyignore.yaml"
    version = str(with_cfg.get("version", ""))
    assert re.fullmatch(r"v\d+\.\d+\.\d+", version) is not None, f"Unpinned Trivy CLI version: {version!r}"
    return with_cfg


def test_trivyignore_yaml_and_dockerignore_guardrails() -> None:
    """Validate `.trivyignore.yaml` rules and `.dockerignore` scan-output exclusions (#751, #818)."""
    cfg = load_repo_yaml(".trivyignore.yaml")
    validate_trivyignore_policy(cfg)
    assert cfg["misconfigurations"] == [
        {
            "id": "AVD-DS-0002",
            "paths": [".clusterfuzzlite/Dockerfile"],
            "statement": (
                "ClusterFuzzLite base-builder-python requires root to write /out and /work "
                "during fuzzer builds."
            ),
        },
    ]
    dockerignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for excluded in (".cache", "**/*.cdx.json", "**/*.sarif"):
        assert excluded in dockerignore

    with pytest.raises(AssertionError, match="expired_at"):
        validate_trivyignore_policy(
            {
                **cfg,
                "vulnerabilities": [
                    {"id": "CVE-2099-0001", "statement": "missing expiry"},
                ],
            },
        )

    validate_trivyignore_policy(
        {
            **cfg,
            "vulnerabilities": [
                {
                    "id": "CVE-2099-0001",
                    "expired_at": "2099-12-31",
                    "statement": "tracked upstream",
                },
            ],
        },
    )
    with pytest.raises(AssertionError, match="production root Dockerfile"):
        validate_trivyignore_policy(
            {
                **cfg,
                "misconfigurations": [
                    {
                        "id": "AVD-DS-0002",
                        "paths": ["Dockerfile"],
                        "statement": "forbidden",
                    },
                ],
            },
        )


def test_trivy_workflow_fs_sarif_sbom_and_mergify_alignment() -> None:
    """Validate `.github/workflows/trivy.yml` permissions, scanners, SARIF, SBOM, and Mergify (#818)."""
    wf = load_repo_yaml(".github/workflows/trivy.yml")
    assert wf.get("name") == "Trivy Security Scan"
    assert wf.get("permissions") == {}
    triggers = wf.get("on", wf.get(True, {}))
    assert triggers["push"] == {"branches": ["main"]}
    assert triggers["pull_request"] == {"branches": ["main"]}
    assert isinstance(triggers.get("schedule"), list)
    assert triggers["schedule"][0].get("cron")
    assert "workflow_dispatch" in triggers
    job = wf["jobs"]["trivy-fs"]
    assert job.get("name") == "Trivy Security Scan"
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 10
    assert job.get("permissions") == {
        "actions": "read",
        "contents": "read",
        "security-events": "write",
    }
    steps = job["steps"]
    assert steps[0]["with"].get("persist-credentials") is False
    fs_with = _assert_trivy_action_step(steps[1], expected_scan_type="fs")
    assert fs_with.get("scan-ref") == "."
    assert fs_with.get("scanners") == "vuln,misconfig,secret,license"
    assert fs_with.get("severity") == "HIGH,CRITICAL"
    assert str(fs_with.get("ignore-unfixed")) == "false"
    assert fs_with.get("limit-severities-for-sarif") is True
    assert fs_with.get("format") == "sarif"
    assert fs_with.get("output") == "trivy-fs-results.sarif"
    assert str(fs_with.get("exit-code")) == "1"
    sarif_step = steps[2]
    assert ACTION_SHA_RE.fullmatch(str(sarif_step.get("uses", ""))) is not None
    assert "github/codeql-action/upload-sarif@" in str(sarif_step.get("uses", ""))
    sarif_if = str(sarif_step.get("if", ""))
    assert "always()" in sarif_if
    assert "github.event.pull_request.head.repo.full_name == github.repository" in sarif_if
    assert sarif_step["with"] == {
        "category": "trivy-fs",
        "sarif_file": "trivy-fs-results.sarif",
    }
    sbom_with = _assert_trivy_action_step(steps[3], expected_scan_type="fs")
    assert sbom_with.get("format") == "cyclonedx"
    assert sbom_with.get("output") == "${{ runner.temp }}/findfmt-repo.cdx.json"
    assert '"$RUNNER_TEMP/findfmt-repo.cdx.json"' in str(steps[4].get("run", ""))
    mergify_rule = load_repo_yaml(".github/mergify.yml")["queue_rules"][0]
    for cond_key in ("queue_conditions", "merge_conditions"):
        assert "check-success = Trivy Security Scan" in mergify_rule[cond_key]


def test_ci_and_release_container_trivy_scans_and_sbom_attestation() -> None:
    """Verify CI and release workflows scan images, verify CycloneDX SBOMs, and attest on GHCR (#818)."""
    ci_job = load_repo_yaml(".github/workflows/_ci-deps-container.yml")["jobs"]["container-smoke-test"]
    ci_steps = {str(s.get("name")): s for s in ci_job["steps"]}
    ci_scan = _assert_trivy_action_step(
        ci_steps["Scan Container Image with Trivy"],
        expected_scan_type="image",
    )
    assert ci_scan.get("image-ref") == "findfmt:ci-scan"
    assert ci_scan.get("scanners") == "vuln,misconfig,secret"
    assert ci_scan.get("severity") == "HIGH,CRITICAL"
    assert str(ci_scan.get("ignore-unfixed")) == "true"
    assert str(ci_scan.get("exit-code")) == "1"
    ci_sbom = _assert_trivy_action_step(
        ci_steps["Generate Container CycloneDX SBOM"],
        expected_scan_type="image",
    )
    assert ci_sbom.get("format") == "cyclonedx"
    assert ci_sbom.get("output") == "${{ runner.temp }}/findfmt-image.cdx.json"
    assert "--require-package findfmt" in str(
        ci_steps["Verify Container CycloneDX SBOM"].get("run", ""),
    )
    rel_steps = load_repo_yaml(".github/workflows/release.yml")["jobs"]["containerize"]["steps"]
    rel_names = [str(s.get("name")) for s in rel_steps]
    meta_idx = rel_names.index("Extract Metadata for Docker")
    build_ver_idx = rel_names.index("Build Image for Verification")
    verify_ver_idx = rel_names.index("Verify Image Version and Contents")
    scan_idx = rel_names.index("Scan Container Image with Trivy")
    login_idx = rel_names.index("Log in to GitHub Container Registry (GHCR)")
    push_idx = rel_names.index("Build and Push Docker Image")
    gen_sbom_idx = rel_names.index("Generate Container CycloneDX SBOM")
    verify_sbom_idx = rel_names.index("Verify Container CycloneDX SBOM")
    attest_sbom_idx = rel_names.index("Attest Container CycloneDX SBOM")
    assert (
        meta_idx
        < build_ver_idx
        < verify_ver_idx
        < scan_idx
        < login_idx
        < push_idx
        < gen_sbom_idx
        < verify_sbom_idx
        < attest_sbom_idx
    )
    assert rel_steps[build_ver_idx]["with"].get("labels") == "${{ steps.meta.outputs.labels }}"
    rel_scan = _assert_trivy_action_step(
        rel_steps[scan_idx],
        expected_scan_type="image",
    )
    assert rel_scan.get("image-ref") == "findfmt:verify"
    assert rel_scan.get("scanners") == "vuln,misconfig,secret"
    assert str(rel_scan.get("exit-code")) == "1"
    rel_sbom = _assert_trivy_action_step(
        rel_steps[gen_sbom_idx],
        expected_scan_type="image",
    )
    assert rel_sbom.get("image-ref") == "ghcr.io/bdperkin/findfmt@${{ steps.push.outputs.digest }}"
    assert rel_sbom.get("output") == "${{ runner.temp }}/findfmt-image.cdx.json"
    attest_sbom = rel_steps[attest_sbom_idx]
    assert ACTION_SHA_RE.fullmatch(str(attest_sbom.get("uses", ""))) is not None
    assert attest_sbom["with"] == {
        "push-to-registry": True,
        "sbom-path": "${{ runner.temp }}/findfmt-image.cdx.json",
        "subject-digest": "${{ steps.push.outputs.digest }}",
        "subject-name": "ghcr.io/bdperkin/findfmt",
    }
    for doc_name in ("SECURITY.md", "CONTRIBUTING.md"):
        doc_text = (REPO_ROOT / doc_name).read_text(encoding="utf-8")
        assert ".trivyignore.yaml" in doc_text
        assert "expired_at" in doc_text
        assert "CycloneDX" in doc_text
