"""End-to-end OpenSSF Scorecard and Best Practices Silver invariants (Epic #862)."""

from __future__ import annotations

import re
import tomllib

import yaml

from tests.unit.conftest import REPO_ROOT

_SHA_PIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*@[0-9a-f]{40}$")


def test_scorecard_workflow_hardening_and_triggers() -> None:
    """Verify ``.github/workflows/scorecard.yml`` uses least privilege, SHA pins, and full triggers."""
    workflow_path = REPO_ROOT / ".github" / "workflows" / "scorecard.yml"
    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    assert data["permissions"] == {}

    on_block = data.get("on", data.get(True, {}))
    assert "workflow_dispatch" in on_block
    assert "branch_protection_rule" in on_block
    push_paths = on_block["push"]["paths"]
    for required_path in ("SECURITY.md", "findfmt_rs/osv-scanner.toml", "findfmt_rs/deny.toml"):
        assert required_path in push_paths

    analysis = data["jobs"]["analysis"]
    assert analysis["permissions"] == {
        "security-events": "write",
        "id-token": "write",
        "contents": "read",
        "actions": "read",
    }

    steps = analysis["steps"]
    scorecard_step = next(step for step in steps if "ossf/scorecard-action@" in str(step.get("uses", "")))
    assert scorecard_step["with"]["publish_results"] is True

    for step in steps:
        uses = step.get("uses")
        if uses is not None:
            assert _SHA_PIN_RE.match(uses), f"scorecard.yml action is not 40-char SHA pinned: {uses}"


def test_mergify_and_ruleset_governance_alignment() -> None:
    """Verify ``.github/mergify.yml`` aligns with the ``Protect main`` Repository Ruleset (#865)."""
    mergify = yaml.safe_load((REPO_ROOT / ".github" / "mergify.yml").read_text(encoding="utf-8"))
    default_queue = next(q for q in mergify["queue_rules"] if q["name"] == "default")
    assert default_queue["merge_method"] == "squash"
    assert default_queue["update_method"] == "rebase"
    assert "check-success = CI Gate" in default_queue["queue_conditions"]
    assert "check-success = CI Gate" in default_queue["merge_conditions"]
    assert "#review-threads-unresolved = 0" in default_queue["merge_conditions"]


def test_openssf_best_practices_silver_governance_and_dco_docs() -> None:
    """Verify repository governance, DCO 1.1, and Silver badge documentation invariants (#866)."""
    governance = (REPO_ROOT / "GOVERNANCE.md").read_text(encoding="utf-8")
    for required_section in (
        "## 1. Governance Model",
        "## 2. Roles and Responsibilities",
        "## 3. Access Continuity & Succession Plan",
        "## 4. Bus Factor & Resilience Roadmap",
        "## 5. Contribution Provenance (DCO)",
        "https://developercertificate.org/",
        "within 7 days",
    ):
        assert required_section in governance, f"GOVERNANCE.md missing {required_section!r}"

    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for required_token in (
        "https://developercertificate.org/",
        "git commit -s",
        "PEP 8",
        "PEP 257",
        "PEP 484",
        "Rust Style Guide",
        "100% Python statement and branch coverage",
        "100% Rust line coverage",
    ):
        assert required_token in contributing, f"CONTRIBUTING.md missing {required_token!r}"

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "https://www.bestpractices.dev/projects/15282" in readme
    assert "https://api.securityscorecards.dev/projects/github.com/bdperkin/findfmt/badge" in readme
    assert "https://github.com/bdperkin/findfmt/blob/main/GOVERNANCE.md" in readme


def test_security_md_covers_all_epic_862_scorecard_pillars() -> None:
    """Verify ``SECURITY.md`` documents all four Epic #862 pillars and the Silver assurance case."""
    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    for required_marker in (
        "### 2.1. Vulnerability Response Process",
        "### 2.2. Reporter Credit & Recognition",
        "Protect main",
        "strict_required_status_checks_policy: true",
        "Project 15282",
        "**Silver** badge",
        "CII-Best-Practices: 7/10",
        "Immutable Releases",
        "SLSA v1.0",
        "findfmt_rs/osv-scanner.toml",
        "### 3.7. Security Requirements, Trust Boundaries & Assurance Case",
        "#### 3.7.1. Security Requirements & Non-Goals",
        "#### 3.7.2. Trust Boundaries",
        "#### 3.7.3. Secure Design Principles & Countered Weaknesses",
    ):
        assert required_marker in security, f"SECURITY.md missing {required_marker!r}"


def test_release_provenance_and_osv_scanner_supply_chain_gates() -> None:
    """Verify signed-release provenance workflow (#864) and osv-scanner config (#876) remain wired."""
    provenance_wf = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "_release-provenance.yml").read_text(encoding="utf-8"),
    )
    attest_job = provenance_wf["jobs"]["attest-distributions"]
    assert attest_job["permissions"]["id-token"] == "write"
    assert attest_job["permissions"]["attestations"] == "write"
    assert attest_job["permissions"]["contents"] == "read"

    osv_data = tomllib.loads((REPO_ROOT / "findfmt_rs" / "osv-scanner.toml").read_text(encoding="utf-8"))
    for entry in osv_data["IgnoredVulns"]:
        assert entry["id"]
        assert entry["effectiveUntil"]
        assert entry["reason"].strip()
