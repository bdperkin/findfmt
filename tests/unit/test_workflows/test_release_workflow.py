"""Tests for release workflow, version-sensitive checkouts, and tooling alignment."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tests.unit.conftest import load_repo_yaml

RELEASE_TAG_EXPR = "${{ inputs.tag || github.ref_name }}"
RELEASE_REF_EXPR = "${{ inputs.tag || github.ref }}"


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_release_workflow() -> dict[str, Any]:
    """Load and parse .github/workflows/release.yml."""
    with (_repo_root() / ".github" / "workflows" / "release.yml").open(
        encoding="utf-8",
    ) as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict), "Release workflow must be a YAML mapping"
    return data


def _load_release_wheels_workflow() -> dict[str, Any]:
    """Load and parse .github/workflows/_release-wheels.yml."""
    with (_repo_root() / ".github" / "workflows" / "_release-wheels.yml").open(
        encoding="utf-8",
    ) as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict), "Release wheels workflow must be a YAML mapping"
    return data


def _step(job: dict[str, Any], uses: str) -> dict[str, Any]:
    """Return the single step in ``job`` that uses the given action."""
    steps = [s for s in job.get("steps", []) if uses in str(s.get("uses", ""))]
    assert len(steps) == 1, f"expected exactly one {uses} step"
    return steps[0]


def test_release_checkout_uses_tag_input() -> None:
    """Validate every release checkout builds the requested tag, not the branch (#327, #598, #864)."""
    workflow = _load_release_workflow()
    assert workflow["env"]["RELEASE_TAG"] == RELEASE_TAG_EXPR
    checkouts = {
        name: _step(job, "actions/checkout")
        for name, job in workflow["jobs"].items()
        if any("actions/checkout" in str(s.get("uses", "")) for s in job.get("steps", []))
    }
    assert set(checkouts) == {"verify-release", "create-github-release", "containerize"}
    for name, step in checkouts.items():
        assert step["with"].get("ref") == RELEASE_REF_EXPR, f"{name} must check out the tag"

    for full_checkout_job in ("verify-release", "containerize"):
        assert checkouts[full_checkout_job]["with"].get("fetch-depth") == 0

    assert checkouts["create-github-release"]["with"].get("fetch-depth") == 1
    assert checkouts["create-github-release"]["with"].get("sparse-checkout") == "tools/workflows"
    for caller_name, rel_wf in (
        ("build-distributions", "./.github/workflows/_release-wheels.yml"),
        ("attest-distributions", "./.github/workflows/_release-provenance.yml"),
    ):
        caller = workflow["jobs"][caller_name]
        assert caller["uses"] == rel_wf
        assert caller["with"] == {
            "ref": RELEASE_REF_EXPR,
            "release_tag": RELEASE_TAG_EXPR,
        }

    wheels_wf = _load_release_wheels_workflow()
    for sub_name, sub_job in wheels_wf["jobs"].items():
        sub_checkout = _step(sub_job, "actions/checkout")
        assert sub_checkout["with"].get("ref") == "${{ inputs.ref }}", f"{sub_name} must check out inputs.ref"
        assert sub_checkout["with"].get("fetch-depth") == 0, f"{sub_name} needs full history for hatch-vcs"


def test_release_validates_tag_before_quality_gate() -> None:
    """Validate the release fails fast unless the checkout is the requested vX.Y.Z tag (#546, #807)."""
    steps = _load_release_workflow()["jobs"]["verify-release"]["steps"]
    names = [s.get("name") for s in steps]
    check = steps[names.index("Verify Release Tag")]
    assert check.get("env", {}).get("GH_TOKEN") == "${{ github.token }}"
    assert check["run"] == './tools/workflows/verify_release_tag.sh "$RELEASE_TAG"'
    script_text = (_repo_root() / "tools" / "workflows" / "verify_release_tag.sh").read_text(encoding="utf-8")
    assert 'verify_release_version.py" --tag "$tag" --repo "$repo_root"' in script_text
    assert "rev-parse HEAD" in script_text, "the checked-out commit must be the tag's commit"
    # The publishing environments only deploy v*.*.* tags, so a dispatch must run on the tag (#495).
    assert 'expected_ref="refs/tags/${tag}"' in script_text
    assert "repos/${GITHUB_REPOSITORY}/milestones?state=all" in script_text
    assert '[ "$open_issues" -ne 0 ]' in script_text
    assert names.index("Verify Release Tag") < names.index(
        "Verify Complete Quality Suite",
    )


def test_release_closes_matching_milestone() -> None:
    """Validate create-github-release idempotently closes the matching release milestone (#546, #864)."""
    job = _load_release_workflow()["jobs"]["create-github-release"]
    assert job["permissions"] == {"contents": "write", "issues": "write"}
    names = [s.get("name") for s in job["steps"]]
    assert names.index("Create GitHub Release") < names.index("Close Release Milestone")
    close_step = job["steps"][names.index("Close Release Milestone")]
    assert close_step.get("env", {}).get("GH_TOKEN") == "${{ github.token }}"
    assert close_step["run"] == './tools/workflows/finalize_github_release.sh close-milestone "$RELEASE_TAG"'
    script_text = (_repo_root() / "tools" / "workflows" / "finalize_github_release.sh").read_text("utf-8")
    assert 'if [ "$state" = "closed" ]; then' in script_text
    assert 'api -X PATCH "repos/${GITHUB_REPOSITORY}/milestones/${milestone_num}" -f state=closed' in (
        script_text
    )


def test_release_verifies_built_version_before_publishing() -> None:
    """Validate the built wheels and sdist versions are checked against the tag before upload (#598)."""
    steps = _load_release_wheels_workflow()["jobs"]["assemble-distributions"]["steps"]
    names = [s.get("name") for s in steps]
    check = steps[names.index("Verify Built Version Matches Release Tag")]
    assert (
        'tools/verify_release_version.py --tag "$RELEASE_TAG" --dist dist --expect-wheels 9' in check["run"]
    )
    assert names.index(
        "Build Pure-Python Fallback Wheel and Source Distribution",
    ) < names.index(
        "Verify Built Version Matches Release Tag",
    )
    assert names.index("Verify Built Version Matches Release Tag") < names.index(
        "Upload Distribution Artifacts",
    )


def test_release_pypi_step_has_no_skip_existing() -> None:
    """Validate a duplicate production PyPI upload fails loudly instead of being skipped."""
    publish = _step(
        _load_release_workflow()["jobs"]["publish-pypi"],
        "pypa/gh-action-pypi-publish",
    )
    assert not publish.get("with", {}).get("skip-existing", False)


def test_release_container_semver_tags_use_release_tag() -> None:
    """Validate container semver tags come from the release tag (not only ``latest``)."""
    meta = _step(
        _load_release_workflow()["jobs"]["containerize"],
        "docker/metadata-action",
    )
    semver = [line for line in meta["with"]["tags"].splitlines() if "type=semver" in line]
    assert len(semver) == 2
    for line in semver:
        assert "value=${{ env.RELEASE_TAG }}" in line, line


def test_release_oidc_is_confined_to_tag_publish_jobs() -> None:
    """Validate which release jobs can mint OIDC tokens (#495, #328, #864).

    The two PyPI publish jobs each run in their tag-scoped environment. The distribution-attestation
    and container jobs need tokens only to sign provenance/SBOM attestations, and never run PyPI
    publish steps.
    """
    workflow = _load_release_workflow()
    # PyYAML loads a bare `on:` key as True
    triggers = workflow.get("on", workflow.get(True))
    assert triggers["push"] == {"tags": ["v*.*.*"]}
    assert workflow["permissions"] == {"contents": "read"}
    minting = {
        name: job.get("environment", {}).get("name")
        for name, job in workflow["jobs"].items()
        if job.get("permissions", {}).get("id-token") == "write"
    }
    assert minting == {
        "publish-testpypi": "testpypi",
        "publish-pypi": "pypi",
        "attest-distributions": None,
        "containerize": None,
    }
    for attest_job in ("attest-distributions", "containerize"):
        assert "publish-pypi" in workflow["jobs"][attest_job]["needs"]

    prov_jobs = load_repo_yaml(".github/workflows/_release-provenance.yml")["jobs"].values()
    for steps in (
        workflow["jobs"]["containerize"]["steps"],
        *(j["steps"] for j in prov_jobs),
    ):
        assert not any("gh-action-pypi-publish" in str(s.get("uses")) for s in steps)

    needs = workflow["jobs"]["publish-pypi"]["needs"]
    assert "publish-testpypi" in needs, "TestPyPI must be published before production PyPI"


def test_release_notes_come_from_the_changelog() -> None:
    """Validate the GitHub Release uses the curated CHANGELOG.md section, checked early (#498, #598, #807)."""
    jobs = _load_release_workflow()["jobs"]
    verify = next(s for s in jobs["verify-release"]["steps"] if s.get("name") == "Verify Release Tag")
    assert verify["run"] == './tools/workflows/verify_release_tag.sh "$RELEASE_TAG"'
    script_text = (_repo_root() / "tools" / "workflows" / "verify_release_tag.sh").read_text(encoding="utf-8")
    assert 'release_notes.py" --tag "$tag"' in script_text
    wheels_wf = _load_release_wheels_workflow()
    wf_call = wheels_wf.get("on", wheels_wf.get(True))["workflow_call"]
    assert wf_call["outputs"]["release_body"]["value"] == (
        "${{ jobs.assemble-distributions.outputs.release_body }}"
    )
    assemble = wheels_wf["jobs"]["assemble-distributions"]
    notes = next(s for s in assemble["steps"] if s.get("id") == "notes")
    assert 'python tools/release_notes.py --tag "$RELEASE_TAG"' in notes["run"]
    assert assemble["outputs"]["release_body"] == "${{ steps.notes.outputs.content }}"
    assert not any("git-cliff" in str(s.get("uses")) for s in assemble["steps"])
    release = _step(jobs["create-github-release"], "softprops/action-gh-release")
    assert release["with"]["body"] == "${{ needs.build-distributions.outputs.release_body }}"


def test_version_sensitive_checkouts_fetch_full_history() -> None:
    """Validate that version-sensitive workflows configure fetch-depth: 0 on actions/checkout."""
    workflows_dir = _repo_root() / ".github" / "workflows"
    version_sensitive_jobs = [
        (workflows_dir / "_ci-packaging.yml", "package-check"),
        (workflows_dir / "_ci-packaging.yml", "packaging-smoke-test"),
        (workflows_dir / "_ci-deps-container.yml", "container-smoke-test"),
        (workflows_dir / "_release-wheels.yml", "build-wheels"),
        (workflows_dir / "_release-wheels.yml", "assemble-distributions"),
        (workflows_dir / "docs.yml", "build"),
        (workflows_dir / "release.yml", "verify-release"),
    ]
    for wf_path, job_name in version_sensitive_jobs:
        assert wf_path.is_file(), f"Missing workflow file: {wf_path}"
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        job = data.get("jobs", {}).get(job_name)
        assert job is not None, f"Job {job_name} not found in {wf_path.name}"
        checkout_step = next(
            (s for s in job.get("steps", []) if "actions/checkout" in s.get("uses", "")),
            None,
        )
        assert checkout_step is not None, f"Checkout step missing in {wf_path.name}:{job_name}"
        assert checkout_step.get("with", {}).get("fetch-depth") == 0
