"""Unit tests for Rust toolchain, formatting, lint, and dependency hygiene configuration (#761)."""

from __future__ import annotations

import re
import tomllib
from typing import Any

import yaml
from tools.quality_parity import QUALITY_ONLY_STEPS
from tools.quality_steps import QUALITY_STEPS
from tools.quality_targets import RUST_TOML_FILES

from tests.unit.conftest import REPO_ROOT, load_ci_suite_jobs


def _load_toml(relative_path: str) -> dict[str, Any]:
    """Parse a repository-relative TOML configuration file."""
    path = REPO_ROOT / relative_path
    assert path.is_file(), f"Missing TOML file: {relative_path}"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_rust_toolchain_toml_pins_stable_and_required_components() -> None:
    """Confirm rust-toolchain.toml provisions stable Rust with lint and coverage components."""
    config = _load_toml("rust-toolchain.toml")
    toolchain = config["toolchain"]
    assert toolchain["channel"] == "stable"
    assert toolchain["profile"] == "minimal"
    components = toolchain["components"]
    assert {"clippy", "llvm-tools-preview", "rustfmt"} <= set(components)


def test_rustfmt_toml_uses_stable_2024_rules_only() -> None:
    """Confirm findfmt_rs/rustfmt.toml enforces stable 2024 style rules without nightly options."""
    config = _load_toml("findfmt_rs/rustfmt.toml")
    assert config["edition"] == "2024"
    assert config["style_edition"] == "2024"
    assert config["max_width"] == 100
    assert config["newline_style"] == "Unix"
    assert config["reorder_imports"] is True
    assert config["reorder_modules"] is True
    assert config["use_field_init_shorthand"] is True
    assert config["use_try_shorthand"] is True
    nightly_only_keys = {
        "group_imports",
        "imports_granularity",
        "trailing_comma",
        "unstable_features",
    }
    assert nightly_only_keys.isdisjoint(config.keys())


def test_clippy_toml_enforces_cognitive_complexity_ceiling() -> None:
    """Confirm findfmt_rs/clippy.toml caps per-function cognitive complexity at 15."""
    config = _load_toml("findfmt_rs/clippy.toml")
    assert config["cognitive-complexity-threshold"] == 15


def test_cargo_toml_enforces_rustc_and_clippy_lint_policy() -> None:
    """Confirm findfmt_rs/Cargo.toml enforces MSRV, rustc lints, and clippy lint groups."""
    cargo_toml = _load_toml("findfmt_rs/Cargo.toml")
    package = cargo_toml["package"]
    assert package["rust-version"] == "1.93"
    assert package["publish"] is False
    lints = cargo_toml["lints"]
    rust_lints = lints["rust"]
    assert rust_lints["missing_docs"] == "deny"
    assert rust_lints["unreachable_pub"] == "deny"
    assert rust_lints["unsafe_code"] == "deny"
    assert rust_lints["unused_qualifications"] == "deny"
    assert rust_lints["unused"] == {"level": "deny", "priority": -1}
    clippy_lints = lints["clippy"]
    assert clippy_lints["all"] == {"level": "warn", "priority": -1}
    assert clippy_lints["cargo"] == {"level": "warn", "priority": -1}
    assert clippy_lints["pedantic"] == {"level": "warn", "priority": -1}
    assert clippy_lints["cognitive_complexity"] == "warn"
    assert clippy_lints["dbg_macro"] == "deny"
    assert clippy_lints["expect_used"] == "deny"
    assert clippy_lints["unwrap_used"] == "deny"


def test_rust_toml_targets_and_pre_commit_taplo_scope() -> None:
    """Confirm Taplo targets cover rust-toolchain.toml and all findfmt_rs TOML configs."""
    expected_toml_paths = (
        "rust-toolchain.toml",
        "findfmt_rs/Cargo.toml",
        "findfmt_rs/clippy.toml",
        "findfmt_rs/deny.toml",
        "findfmt_rs/osv-scanner.toml",
        "findfmt_rs/rustfmt.toml",
    )
    assert set(expected_toml_paths) <= set(RUST_TOML_FILES)
    pre_commit = yaml.safe_load(
        (REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    taplo_hooks = [
        hook
        for repo in pre_commit["repos"]
        for hook in repo["hooks"]
        if hook["id"] in {"taplo-format", "taplo-lint"}
    ]
    assert len(taplo_hooks) == 2
    for hook in taplo_hooks:
        pattern = re.compile(hook["files"])
        for rel_path in expected_toml_paths:
            assert pattern.search(rel_path) is not None


def test_quality_steps_and_ci_wire_cargo_hygiene_checks() -> None:
    """Confirm verify_quality.py and CI quality-gate wire cargo-deny, cargo-machete, and cargo package."""
    step_names = [name for name, _ in QUALITY_STEPS]
    step_commands = dict(QUALITY_STEPS)
    expected_steps = {
        "Cargo Fetch Dependencies",
        "Cargo Deny Policy",
        "Cargo Machete Dependencies",
        "Cargo Package Manifest",
    }
    assert expected_steps <= set(step_commands)
    assert expected_steps <= set(QUALITY_ONLY_STEPS)
    assert step_names.index("Cargo Fetch Dependencies") < step_names.index(
        "Cargo Deny Policy",
    )
    assert step_commands["Cargo Fetch Dependencies"] == (
        "cargo",
        "fetch",
        "--manifest-path",
        "findfmt_rs/Cargo.toml",
        "--locked",
    )
    assert step_commands["Cargo Deny Policy"] == (
        "cargo",
        "deny",
        "--manifest-path",
        "findfmt_rs/Cargo.toml",
        "--offline",
        "check",
        "licenses",
        "bans",
        "sources",
    )
    assert step_commands["Cargo Machete Dependencies"] == (
        "cargo",
        "machete",
        "findfmt_rs",
    )
    assert step_commands["Cargo Package Manifest"] == (
        "cargo",
        "package",
        "--list",
        "--manifest-path",
        "findfmt_rs/Cargo.toml",
        "--allow-dirty",
    )
    jobs = load_ci_suite_jobs()
    install_jobs = [
        job_name
        for job_name, job_cfg in jobs.items()
        for step in job_cfg.get("steps", [])
        if step.get("name") == "Install Rust Quality Tools"
    ]
    assert install_jobs == ["quality-gate"]
    install_steps = [
        step for step in jobs["quality-gate"]["steps"] if step.get("name") == "Install Rust Quality Tools"
    ]
    assert len(install_steps) == 1
    install_step = install_steps[0]
    assert re.fullmatch(r"taiki-e/install-action@[0-9a-f]{40}", install_step["uses"]) is not None
    assert install_step["with"]["tool"] == "cargo-audit,cargo-deny,cargo-machete"
    qg_runs = [str(s.get("run", "")) for s in jobs["quality-gate"]["steps"]]
    assert qg_runs.index("uv run python tools/verify_quality.py") < qg_runs.index(
        "./tools/workflows/ci_security_audit.sh",
    )


def test_security_audit_lint_dep_and_rust_labeler_globs() -> None:
    """Confirm pyproject.toml and uv.lock pin pip-audit and labeler tags findfmt_rs/** (#597)."""
    pyproject = _load_toml("pyproject.toml")
    lint_specs = [str(s) for s in pyproject["dependency-groups"]["lint"]]
    assert any(spec.startswith("pip-audit>=") for spec in lint_specs)
    uv_lock = _load_toml("uv.lock")
    pip_audit_pkgs = [pkg for pkg in uv_lock.get("package", []) if pkg.get("name") == "pip-audit"]
    assert len(pip_audit_pkgs) == 1
    assert "hash" in pip_audit_pkgs[0]["sdist"]
    assert pip_audit_pkgs[0]["wheels"]
    assert all("hash" in whl for whl in pip_audit_pkgs[0]["wheels"])
    labeler = yaml.safe_load(
        (REPO_ROOT / ".github/labeler.yml").read_text(encoding="utf-8"),
    )
    rust_globs = labeler["area:rust"][0]["changed-files"][0]["any-glob-to-any-file"]
    assert "findfmt_rs/**" in rust_globs
    assert "rust-toolchain.toml" in rust_globs


def test_unused_ignore_crate_and_exclusive_transitives_pruned() -> None:
    """Confirm #773 removed unused ignore dependency across Cargo manifests, lockfiles, and licenses."""
    pruned_crates = {
        "crossbeam-deque",
        "crossbeam-epoch",
        "crossbeam-utils",
        "ignore",
        "same-file",
        "walkdir",
    }
    cargo_toml = _load_toml("findfmt_rs/Cargo.toml")
    assert "ignore" not in cargo_toml.get("dependencies", {})
    lib_rs = (REPO_ROOT / "findfmt_rs/src/lib.rs").read_text(encoding="utf-8")
    assert "use ignore" not in lib_rs
    main_lock_names = {str(pkg["name"]) for pkg in _load_toml("findfmt_rs/Cargo.lock")["package"]}
    assert "ignore" not in main_lock_names
    fuzz_lock_names = {str(pkg["name"]) for pkg in _load_toml("findfmt_rs/fuzz/Cargo.lock")["package"]}
    assert pruned_crates.isdisjoint(fuzz_lock_names)
    third_party_text = (REPO_ROOT / "THIRD_PARTY_LICENSES.md").read_text(
        encoding="utf-8",
    )
    attributed_names = {
        match.group(1) for match in re.finditer(r"- \[`([^`]+)` `([^`]+)`\]\(", third_party_text)
    }
    assert "ignore" not in attributed_names
