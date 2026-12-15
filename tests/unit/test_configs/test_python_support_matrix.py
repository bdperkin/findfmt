"""Python version support policy tests for CI platform matrix, docs, and smoke matrices."""

from __future__ import annotations

import json
import re

from tests.unit.conftest import load_ci_suite_jobs, load_repo_yaml
from tests.unit.test_configs.test_python_support_policy import (
    _classifier_versions,
    _load_pyproject,
    _minor_version,
    _repo_root,
    _test_matrix_job,
)

ALL_PLATFORMS = {"ubuntu-latest", "macos-latest", "windows-latest"}
EN_DASH = "\u2013"  # the docs write ranges as "3.11\u20133.15"


def _supported_range() -> tuple[str, str]:
    """Return the supported ``(minimum, maximum)`` versions from requires-python and classifiers."""
    minimum = str(_load_pyproject()["project"]["requires-python"]).removeprefix(">=")
    return minimum, max(_classifier_versions(), key=_minor_version)


def test_classifiers_are_exactly_the_supported_range() -> None:
    """Validate the classifiers cover every minor from requires-python to the maximum (#442)."""
    minimum, maximum = _supported_range()
    expected = [f"3.{m}" for m in range(_minor_version(minimum)[1], _minor_version(maximum)[1] + 1)]
    assert sorted(_classifier_versions(), key=_minor_version) == expected


def _full_matrix_platforms(os_spec: object) -> set[str]:
    """Extract the full gating OS set from a list or fromJSON(...) matrix expression (#730)."""
    if isinstance(os_spec, list):
        return {str(item) for item in os_spec}

    matches = re.findall(r"'(\[[^']+\])'", str(os_spec))
    assert matches, f"Expected JSON OS list literal in {os_spec!r}"
    return {str(item) for item in json.loads(matches[-1])}


def test_supported_versions_run_on_ubuntu_and_extremes_on_all_platforms() -> None:
    """Validate Ubuntu runs every supported Python while macOS/Windows gate min + max (#729)."""
    minimum, maximum = _supported_range()
    matrix = _test_matrix_job()["strategy"]["matrix"]
    assert _full_matrix_platforms(matrix["os"]) == ALL_PLATFORMS
    advertised = set(_classifier_versions())
    assert advertised == {str(v) for v in matrix["python-version"]}
    excluded = {(str(e["os"]), str(e["python-version"])) for e in matrix.get("exclude", [])}
    active_by_os = {
        os_name: {v for v in advertised if (os_name, v) not in excluded} for os_name in ALL_PLATFORMS
    }
    assert active_by_os["ubuntu-latest"] == advertised
    assert active_by_os["macos-latest"] == {minimum, maximum}
    assert active_by_os["windows-latest"] == {minimum, maximum}


def test_test_matrix_runs_on_every_pull_request() -> None:
    """Validate the matrix, including the 3.16-dev preview, runs on every pull request to main."""
    workflow = load_repo_yaml(".github/workflows/ci.yml")
    triggers = workflow.get("on", workflow.get(True))
    assert "main" in triggers["pull_request"]["branches"]
    caller = workflow["jobs"]["tests"]
    assert "if" not in caller, "tests workflow caller must not be conditional"
    assert caller.get("needs") == "quality-gate"
    assert "if" not in _test_matrix_job(), "test-matrix must not be conditional"


def test_docs_state_the_supported_range() -> None:
    """Validate user-facing docs and the social preview card state the supported range."""
    minimum, maximum = _supported_range()
    expected = {
        "docs/source/quality/index.md": f"Python {minimum} through {maximum}",
        "docs/source/quality/compatibility.md": f'requires-python = ">={minimum}"',
        "CONTRIBUTING.md": f"Python {minimum}{EN_DASH}{maximum}",
        "SECURITY.md": f"{minimum}{EN_DASH}{maximum} on Linux",
        "assets/social-preview.svg": f"Python {minimum}+",
        "README.md": f"Python {minimum} through {maximum}",
        "docs/source/guides/installation.md": f"Python {minimum} through {maximum}",
        "docs/source/guides/quickstart.md": f"Python {minimum} through {maximum}",
    }
    stale = {
        path: text
        for path, text in expected.items()
        if text not in " ".join((_repo_root() / path).read_text(encoding="utf-8").split())
    }
    assert not stale, f"Docs do not state the supported range: {stale}"


def test_wheel_smoke_test_covers_minimum_and_maximum_python() -> None:
    """Validate the installed wheel is smoke-tested on the supported extremes on every OS (#496)."""
    minimum, maximum = _supported_range()
    job = load_ci_suite_jobs()["packaging-smoke-test"]
    matrix = job["strategy"]["matrix"]
    assert _full_matrix_platforms(matrix["os"]) == ALL_PLATFORMS
    assert [str(v) for v in matrix["python-version"]] == [minimum, maximum]
    runs = "\n".join(str(step.get("run", "")) for step in job["steps"])
    assert (
        './tools/workflows/ci_packaging_smoke.sh wheel --python "$PYTHON_VERSION" --env smoke_env dist/*.whl'
        in runs
    )
    below = f"3.{_minor_version(minimum)[1] - 1}"
    assert f"--python {below}" in runs, "the job must check pip refuses the unsupported Python"


def test_dependency_smoke_matrix_uses_minimum_python() -> None:
    """Validate dependency-smoke-matrix verifies dependency floors on the minimum Python (#325)."""
    minimum, _ = _supported_range()
    job = load_ci_suite_jobs()["dependency-smoke-matrix"]
    versions = [
        str(step["with"]["python-version"])
        for step in job["steps"]
        if "actions/setup-python" in str(step.get("uses", ""))
    ]
    assert versions == [
        minimum,
    ], f"dependency-smoke-matrix runs Python {versions}, expected {minimum}"
