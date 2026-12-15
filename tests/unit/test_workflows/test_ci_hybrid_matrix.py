"""Tests for hybrid Rust + pure-Python fallback CI matrix and toolchain SHA pinning (#596, #729)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import yaml
from tools.quality_parity import QUALITY_ONLY_STEPS
from tools.quality_steps import QUALITY_STEPS

from tests.unit.test_tools import test_rust_coverage_edges

RUST_TOOLCHAIN_SHA_RE = re.compile(r"^dtolnay/rust-toolchain@[0-9a-f]{40}$")
RUST_CACHE_SHA_RE = re.compile(r"^Swatinem/rust-cache@[0-9a-f]{40}$")
EXPECTED_TOOLCHAIN_COMPONENTS = {"clippy", "llvm-tools-preview", "rustfmt"}
RUST_CI_WORKFLOW_JOBS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (".github/workflows/ci.yml", ("quality-gate",)),
    (".github/workflows/_ci-packaging.yml", ("package-check", "packaging-smoke-test")),
    (
        ".github/workflows/_ci-deps-container.yml",
        ("container-smoke-test", "dependency-smoke-matrix"),
    ),
    (".github/workflows/_ci-tests.yml", ("test-matrix",)),
    (".github/workflows/perf-and-fuzz.yml", ("perf-tests", "rust-proptest-fuzz")),
)


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _load_yaml_mapping(rel_path: str) -> dict[str, Any]:
    """Load and parse a repository YAML mapping file."""
    full_path = _repo_root() / rel_path
    assert full_path.is_file(), f"Missing YAML file at {full_path}"
    with full_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)

    assert isinstance(data, dict), f"Expected YAML mapping in {full_path}"
    return data


def test_ci_rust_toolchain_and_cache_pinned_by_sha_across_rust_jobs() -> None:
    """Verify every Rust-compiling CI job runs SHA-pinned dtolnay/rust-toolchain before rust-cache (#596)."""
    seen_toolchain_refs: set[str] = set()
    seen_cache_refs: set[str] = set()
    for wf_rel_path, job_names in RUST_CI_WORKFLOW_JOBS:
        wf_jobs = _load_yaml_mapping(wf_rel_path)["jobs"]
        for job_name in job_names:
            steps = wf_jobs[job_name]["steps"]
            checkout_idx = next(
                i for i, s in enumerate(steps) if "actions/checkout@" in str(s.get("uses", ""))
            )
            toolchain_indices = [
                i for i, s in enumerate(steps) if "dtolnay/rust-toolchain@" in str(s.get("uses", ""))
            ]
            cache_indices = [
                i for i, s in enumerate(steps) if "Swatinem/rust-cache@" in str(s.get("uses", ""))
            ]
            assert len(toolchain_indices) == 1, f"Expected dtolnay/rust-toolchain in {wf_rel_path}:{job_name}"
            assert len(cache_indices) == 1, f"Expected Swatinem/rust-cache in {wf_rel_path}:{job_name}"
            toolchain_idx = toolchain_indices[0]
            cache_idx = cache_indices[0]
            assert checkout_idx < toolchain_idx < cache_idx
            first_run_idx = next(
                i
                for i, s in enumerate(steps)
                if i > checkout_idx and ("uv " in str(s.get("run", "")) or "cargo " in str(s.get("run", "")))
            )
            assert cache_idx < first_run_idx
            toolchain_step = steps[toolchain_idx]
            toolchain_uses = str(toolchain_step["uses"])
            assert RUST_TOOLCHAIN_SHA_RE.match(toolchain_uses)
            seen_toolchain_refs.add(toolchain_uses)
            components = set(
                str(toolchain_step.get("with", {}).get("components", "")).split(","),
            )
            assert components >= EXPECTED_TOOLCHAIN_COMPONENTS
            cache_step = steps[cache_idx]
            cache_uses = str(cache_step["uses"])
            assert RUST_CACHE_SHA_RE.match(cache_uses)
            seen_cache_refs.add(cache_uses)
            workspaces = str(
                cache_step.get("with", {}).get("workspaces", ""),
            ).splitlines()
            assert "findfmt_rs" in workspaces
            if job_name == "rust-proptest-fuzz":
                assert "findfmt_rs/fuzz" in workspaces
            elif job_name == "test-matrix":
                for step in (toolchain_step, cache_step):
                    assert step.get("if") == "${{ steps.setup-python.outcome == 'success' }}"
                    assert step.get("continue-on-error") == "${{ matrix.experimental || false }}"

    assert len(seen_toolchain_refs) == 1, (
        f"Expected uniform dtolnay/rust-toolchain SHA: {seen_toolchain_refs}"
    )
    assert len(seen_cache_refs) == 1, f"Expected uniform Swatinem/rust-cache SHA: {seen_cache_refs}"


def test_cargo_test_and_native_backend_verification_wired_in_ci() -> None:
    """Verify cargo test runs in quality-gate and native test-matrix asserts Backend: rust (#596)."""
    step_commands = dict(QUALITY_STEPS)
    assert step_commands["Cargo Test"] == (
        "cargo",
        "test",
        "--manifest-path",
        "findfmt_rs/Cargo.toml",
        "--locked",
        "--no-default-features",
    )
    assert "Cargo Test" in QUALITY_ONLY_STEPS
    ci_jobs = _load_yaml_mapping(".github/workflows/_ci-tests.yml")["jobs"]
    test_steps = ci_jobs["test-matrix"]["steps"]
    install_idx = next(i for i, s in enumerate(test_steps) if s.get("name") == "Install Dependencies")
    verify_idx = next(
        i for i, s in enumerate(test_steps) if s.get("name") == "Verify Active Native Rust Backend"
    )
    pytest_idx = next(
        i for i, s in enumerate(test_steps) if s.get("name") == "Run Pytest with 100% Coverage Enforcement"
    )
    assert install_idx < verify_idx < pytest_idx
    verify_step = test_steps[verify_idx]
    assert verify_step["run"] == "uv run --no-sync python tools/smoke_wheel.py --allow-source --expect-rust"
    assert verify_step["if"] == "${{ steps.setup-python.outcome == 'success' }}"
    assert verify_step["continue-on-error"] == "${{ matrix.experimental || false }}"


def test_fallback_test_matrix_runs_cargo_free_across_ubuntu_macos_and_windows() -> None:
    """Verify fallback-test-matrix tests HATCH_MATURIN_DISABLE=1 & FINDFMT_NO_EXTENSIONS=1 cross-OS (#596)."""
    orchestrator_jobs = _load_yaml_mapping(".github/workflows/ci.yml")["jobs"]
    assert orchestrator_jobs["tests"]["needs"] == "quality-gate"
    ci_jobs = _load_yaml_mapping(".github/workflows/_ci-tests.yml")["jobs"]
    assert "fallback-test-matrix" in ci_jobs
    job = ci_jobs["fallback-test-matrix"]
    assert job["runs-on"] == "${{ matrix.os }}"
    assert job["timeout-minutes"] == 15
    matrix = job["strategy"]["matrix"]
    for os_name in ("ubuntu-latest", "macos-latest", "windows-latest"):
        assert os_name in str(matrix["os"])

    assert [str(v) for v in matrix["python-version"]] == ["3.15"]
    job_env = job["env"]
    assert job_env["HATCH_MATURIN_DISABLE"] == "1"
    assert job_env["FINDFMT_NO_EXTENSIONS"] == "1"
    steps = job["steps"]
    uses_list = [str(s.get("uses", "")) for s in steps if "uses" in s]
    assert not any("dtolnay/rust-toolchain" in u for u in uses_list)
    assert not any("Swatinem/rust-cache" in u for u in uses_list)
    assert not any("taiki-e/install-action" in u for u in uses_list)
    step_by_name = {str(s.get("name", "")): s for s in steps}
    install_step = step_by_name["Install Dependencies"]
    assert install_step["env"]["UV_PYTHON"] == "${{ steps.setup-python.outputs.python-path }}"
    assert install_step["run"] == "uv sync --locked --all-groups --reinstall-package findfmt"
    verify_step = step_by_name["Verify Pure-Python Fallback Backend"]
    assert verify_step["run"] == "uv run --no-sync python tools/smoke_wheel.py --allow-source --pure-python"
    pytest_step = step_by_name["Run Pytest with 100% Coverage Enforcement"]
    assert pytest_step["run"] == "uv run --no-sync pytest"
    names_in_order = [str(s.get("name", "")) for s in steps]
    assert (
        names_in_order.index("Install Dependencies")
        < names_in_order.index("Verify Pure-Python Fallback Backend")
        < names_in_order.index("Populate Global Gitignore to Verify Hermeticity")
        < names_in_order.index("Run Pytest with 100% Coverage Enforcement")
    )
    py_upload = step_by_name["Upload Coverage to Codecov"]
    assert py_upload["with"]["files"] == "./coverage.xml"
    assert py_upload["with"]["flags"] == "unittests"
    assert py_upload["with"]["name"] == "${{ matrix.os }}-py${{ matrix.python-version }}-fallback"
    assert "Upload Rust Coverage to Codecov" not in step_by_name
    tr_upload = step_by_name["Upload Test Results to Codecov (Test Analytics)"]
    assert tr_upload["with"]["files"] == "./junit.xml"
    assert tr_upload["with"]["report_type"] == "test_results"
    assert tr_upload["if"] == "${{ !cancelled() }}"


def test_rust_coverage_edges_skips_only_for_intentional_pure_python_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify test_rust_coverage_edges skips only when pure-Python mode is active and re-raises otherwise."""
    missing_err = ModuleNotFoundError(
        "No module named 'findfmt._rust_ext'",
        name="findfmt._rust_ext",
    )
    monkeypatch.setenv("HATCH_MATURIN_DISABLE", "1")
    with (
        patch.object(
            test_rust_coverage_edges.importlib,
            "import_module",
            side_effect=missing_err,
        ),
        pytest.raises(pytest.skip.Exception, match="not compiled"),
    ):
        test_rust_coverage_edges.test_rust_file_iterator_gc_traverse_clear_and_exhaustion(
            tmp_path,
        )

    dep_err = ModuleNotFoundError("No module named 'broken_dep'", name="broken_dep")
    with (
        patch.object(
            test_rust_coverage_edges.importlib,
            "import_module",
            side_effect=dep_err,
        ),
        pytest.raises(ModuleNotFoundError, match="broken_dep"),
    ):
        test_rust_coverage_edges.test_rust_file_iterator_gc_traverse_clear_and_exhaustion(
            tmp_path,
        )

    monkeypatch.delenv("HATCH_MATURIN_DISABLE", raising=False)
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    with (
        patch.object(
            test_rust_coverage_edges.importlib,
            "import_module",
            side_effect=missing_err,
        ),
        pytest.raises(ModuleNotFoundError, match="_rust_ext"),
    ):
        test_rust_coverage_edges.test_rust_file_iterator_gc_traverse_clear_and_exhaustion(
            tmp_path,
        )
