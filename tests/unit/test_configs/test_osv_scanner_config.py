"""Regression tests for findfmt_rs/osv-scanner.toml governance and Scorecard parity (#876)."""

from __future__ import annotations

import re
import tomllib
from datetime import UTC, date, datetime

import yaml

from tests.unit.conftest import REPO_ROOT

ROOT = REPO_ROOT
ADVISORY_ID_RE = re.compile(
    r"^(?:RUSTSEC-\d{4}-\d{4}|GHSA-[0-9a-z]{4}-[0-9a-z]{4}-[0-9a-z]{4}|CVE-\d{4}-\d{4,})$",
)
CARGO_AUDIT_IGNORE_RE = re.compile(r"--ignore(?:=|\s+)([A-Z]+-\d{4}-[0-9A-Za-z-]+)")
MAX_REVIEW_HORIZON_DAYS = 366
MIN_REASON_LENGTH = 32


def test_osv_scanner_toml_schema_expiry_and_cargo_audit_parity() -> None:
    """Verify findfmt_rs/osv-scanner.toml enforces effectiveUntil dates and ci_security_audit.sh parity."""
    osv_path = ROOT / "findfmt_rs" / "osv-scanner.toml"
    lock_path = ROOT / "findfmt_rs" / "Cargo.lock"
    assert osv_path.is_file(), "Missing findfmt_rs/osv-scanner.toml adjacent to findfmt_rs/Cargo.lock"
    assert lock_path.is_file()
    data = tomllib.loads(osv_path.read_text(encoding="utf-8"))
    assert set(data) <= {
        "IgnoredVulns",
    }, f"Unexpected top-level keys in osv-scanner.toml: {set(data)}"
    ignored_entries = data.get("IgnoredVulns", [])
    assert isinstance(ignored_entries, list)
    assert ignored_entries, "Remove findfmt_rs/osv-scanner.toml if no advisories are actively ignored"
    today = datetime.now(tz=UTC).date()
    osv_ids: list[str] = []
    for entry in ignored_entries:
        assert isinstance(entry, dict)
        assert "ignoreUntil" not in entry, "Use canonical effectiveUntil instead of deprecated ignoreUntil"
        assert set(entry) == {"id", "effectiveUntil", "reason"}
        vuln_id = entry["id"]
        assert isinstance(vuln_id, str)
        assert ADVISORY_ID_RE.fullmatch(
            vuln_id,
        ), f"Invalid advisory ID format: {vuln_id!r}"
        osv_ids.append(vuln_id)
        effective_until = entry["effectiveUntil"]
        assert isinstance(effective_until, date)
        assert not isinstance(effective_until, datetime)
        assert effective_until > today, f"Expired osv-scanner.toml exception for {vuln_id}: {effective_until}"
        assert (effective_until - today).days <= MAX_REVIEW_HORIZON_DAYS, (
            f"effectiveUntil for {vuln_id} exceeds {MAX_REVIEW_HORIZON_DAYS}-day review horizon: "
            f"{effective_until}"
        )
        reason = entry["reason"]
        assert isinstance(reason, str)
        assert len(reason.strip()) >= MIN_REASON_LENGTH

    assert len(osv_ids) == len(
        set(osv_ids),
    ), f"Duplicate advisory IDs in osv-scanner.toml: {osv_ids}"
    audit_script = (ROOT / "tools" / "workflows" / "ci_security_audit.sh").read_text(
        encoding="utf-8",
    )
    uncommented_audit = "\n".join(
        line for line in audit_script.splitlines() if not line.lstrip().startswith("#")
    )
    cargo_audit_ignores = set(CARGO_AUDIT_IGNORE_RE.findall(uncommented_audit))
    assert set(osv_ids) == cargo_audit_ignores, (
        "findfmt_rs/osv-scanner.toml [[IgnoredVulns]] IDs must match cargo audit --ignore flags in "
        "tools/workflows/ci_security_audit.sh"
    )
    deny_data = tomllib.loads(
        (ROOT / "findfmt_rs" / "deny.toml").read_text(encoding="utf-8"),
    )
    advisories = deny_data.get("advisories", {})
    assert advisories.get("unmaintained") == "all", (
        "findfmt_rs/deny.toml [advisories] must set unmaintained = 'all' (#926)"
    )
    deny_ignores = {
        entry["id"] if isinstance(entry, dict) else str(entry) for entry in advisories.get("ignore", [])
    }
    assert deny_ignores == set(
        osv_ids,
    ), "findfmt_rs/deny.toml [advisories].ignore IDs must match findfmt_rs/osv-scanner.toml"


def test_scorecard_workflow_monitors_osv_scanner_toml() -> None:
    """Verify .github/workflows/scorecard.yml triggers on findfmt_rs/osv-scanner.toml updates (#876)."""
    workflow_path = ROOT / ".github" / "workflows" / "scorecard.yml"
    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    on_block = workflow.get("on") or workflow.get(True)
    assert isinstance(on_block, dict)
    push_paths = set(on_block["push"]["paths"])
    assert "findfmt_rs/Cargo.lock" in push_paths
    assert "findfmt_rs/osv-scanner.toml" in push_paths
