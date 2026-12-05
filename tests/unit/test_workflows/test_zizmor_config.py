"""Tests for zizmor CI/CD security static analysis and package checks (#468, #475)."""

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from tools import sync_pre_commit_deps


def _repo_root() -> Path:
    """Return repository root directory."""
    return Path(__file__).resolve().parents[3]


def _step(job: dict[str, Any], uses: str) -> dict[str, Any]:
    """Return the single step in ``job`` that uses the given action."""
    steps = [s for s in job["steps"] if uses in str(s.get("uses", ""))]
    assert len(steps) == 1, f"expected exactly one {uses} step"
    return steps[0]


def test_dependabot_cooldown_configured() -> None:
    """Validate that Dependabot ecosystems configure a default cooldown (#468)."""
    config_path = _repo_root() / ".github" / "dependabot.yml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    for entry in config["updates"]:
        cooldown = entry.get("cooldown")
        assert isinstance(cooldown, dict), (
            f"Ecosystem {entry.get('package-ecosystem')} must configure cooldown"
        )
        assert cooldown.get("default-days", 0) >= 7


def test_pre_commit_includes_zizmor_hook() -> None:
    """Validate that .pre-commit-config.yaml configures a pinned zizmor hook (#468)."""
    pre_commit_path = _repo_root() / ".pre-commit-config.yaml"
    data = yaml.safe_load(pre_commit_path.read_text(encoding="utf-8"))
    repos = data.get("repos", [])
    zizmor_repo = next(
        (r for r in repos if r.get("repo") == "https://github.com/zizmorcore/zizmor-pre-commit"),
        None,
    )
    assert zizmor_repo is not None, "zizmor-pre-commit must be configured in .pre-commit-config.yaml"
    rev = str(zizmor_repo.get("rev", ""))
    assert rev.startswith("v"), "zizmor-pre-commit must have a pinned vX.Y.Z rev"
    assert len(rev) > 1, "zizmor-pre-commit rev must not be empty"
    hook_ids = [h.get("id") for h in zizmor_repo.get("hooks", [])]
    assert "zizmor" in hook_ids


def test_zizmor_workflow_configuration() -> None:
    """Validate dedicated .github/workflows/zizmor.yml security workflow (#468)."""
    wf_path = _repo_root() / ".github" / "workflows" / "zizmor.yml"
    assert wf_path.is_file(), f"Missing zizmor workflow at {wf_path}"
    data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)

    assert data.get("permissions") == {}, "Top-level permissions must be empty ({})"
    triggers = data.get("on", data.get(True, {}))
    assert "push" in triggers
    assert "pull_request" in triggers
    assert "workflow_dispatch" in triggers
    for event in ("push", "pull_request"):
        assert triggers[event].get("branches") == ["main"]
        paths = triggers[event].get("paths", [])
        assert ".github/**" in paths
        assert ".pre-commit-config.yaml" in paths

    jobs = data.get("jobs", {})
    assert "zizmor" in jobs
    job = jobs["zizmor"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("permissions") == {
        "security-events": "write",
        "contents": "read",
        "actions": "read",
    }

    checkout = _step(job, "actions/checkout")
    assert checkout.get("with", {}).get("persist-credentials") is False

    zizmor_step = _step(job, "zizmorcore/zizmor-action")
    uses = str(zizmor_step.get("uses", ""))
    assert re.fullmatch(r"zizmorcore/zizmor-action@[0-9a-f]{40}", uses), (
        f"zizmor-action must be pinned to a 40-char commit SHA, got {uses}"
    )


def test_all_workflow_checkouts_disable_persist_credentials() -> None:
    """Validate every actions/checkout step sets persist-credentials: false (#468)."""
    workflows_dir = _repo_root() / ".github" / "workflows"
    workflow_files = sorted(workflows_dir.glob("*.yml"))
    assert workflow_files, "Expected workflow files in .github/workflows"

    checkout_count = 0
    for wf_path in workflow_files:
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        for job_name, job_data in data.get("jobs", {}).items():
            for step in job_data.get("steps", []):
                if "actions/checkout" in str(step.get("uses", "")):
                    checkout_count += 1
                    assert step.get("with", {}).get("persist-credentials") is False, (
                        f"{wf_path.name}:{job_name} checkout must set persist-credentials: false"
                    )

    assert checkout_count >= 15


def test_zizmor_suppressions_include_justification() -> None:
    """Validate every inline zizmor ignore comment includes a justification reason (#468)."""
    repo = _repo_root()
    targets = [
        repo / ".pre-commit-config.yaml",
        repo / ".github" / "dependabot.yml",
        *sorted((repo / ".github" / "workflows").glob("*.yml")),
    ]
    ignore_pattern = re.compile(r"#\s*zizmor:\s*ignore\[[^\]]+\](.*)$")
    found_ignores = 0
    for path in targets:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = ignore_pattern.search(line)
            if match is not None:
                found_ignores += 1
                suffix = match.group(1).strip()
                assert suffix.startswith("--"), (
                    f"{path.name}:{lineno} zizmor suppression missing '-- <reason>' comment"
                )
                assert len(suffix[2:].strip()) > 0, (
                    f"{path.name}:{lineno} zizmor suppression reason must not be empty"
                )

    assert found_ignores >= 3


def test_contributing_docs_mention_zizmor() -> None:
    """Validate contributor docs describe running zizmor and the suppression policy (#468)."""
    text = (_repo_root() / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "zizmor" in text
    assert "zizmor: ignore[" in text


def test_lint_group_includes_packaging_verifiers() -> None:
    """Validate that [dependency-groups].lint pins check-wheel-contents and twine (#475)."""
    with (_repo_root() / "pyproject.toml").open("rb") as f:
        data = tomllib.load(f)

    lint_deps = data.get("dependency-groups", {}).get("lint", [])
    assert "check-wheel-contents>=0.6.3" in lint_deps
    assert "twine>=6" in lint_deps


def test_ci_package_check_job() -> None:
    """Validate package-check job in .github/workflows/_ci-packaging.yml (#475, #771)."""
    orchestrator = yaml.safe_load(
        (_repo_root() / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"),
    )
    assert orchestrator["jobs"]["packaging"]["needs"] == "quality-gate"

    ci_path = _repo_root() / ".github" / "workflows" / "_ci-packaging.yml"
    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    jobs = ci.get("jobs", {})
    assert "package-check" in jobs, "package-check job must be present in _ci-packaging.yml"

    job = jobs["package-check"]
    assert job.get("name") == "Package Metadata & Wheel Contents"
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 10

    checkout = _step(job, "actions/checkout")
    assert checkout.get("with", {}).get("fetch-depth") == 0
    assert checkout.get("with", {}).get("persist-credentials") is False

    uv_step = _step(job, "astral-sh/setup-uv")
    assert uv_step.get("with", {}).get("enable-cache") is True

    py_step = _step(job, "actions/setup-python")
    assert str(py_step.get("with", {}).get("python-version")) == "3.15"

    runs = [str(s.get("run", "")) for s in job.get("steps", []) if "run" in s]
    assert "uv sync --locked --only-group lint" in runs
    assert 'uv build --out-dir "$RUNNER_TEMP/dist"' in runs
    assert 'uv run twine check --strict "$RUNNER_TEMP"/dist/*' in runs
    assert 'uv run check-wheel-contents --no-config "$RUNNER_TEMP/dist"' in runs


def test_release_build_distributions_verifies_wheel_contents() -> None:
    """Validate release workflow and contributor docs run check-wheel-contents (#475, #598)."""
    rel = yaml.safe_load((_repo_root() / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    assert rel["jobs"]["build-distributions"]["uses"] == "./.github/workflows/_release-wheels.yml"

    sub = yaml.safe_load(
        (_repo_root() / ".github" / "workflows" / "_release-wheels.yml").read_text(encoding="utf-8"),
    )
    steps = sub["jobs"]["assemble-distributions"]["steps"]
    names = [s.get("name") for s in steps]
    assert "Verify Distribution Packages with Twine" in names
    assert "Verify Wheel Contents" in names

    twine_idx = names.index("Verify Distribution Packages with Twine")
    wheel_idx = names.index("Verify Wheel Contents")
    upload_idx = names.index("Upload Distribution Artifacts")
    assert twine_idx < wheel_idx < upload_idx
    assert steps[wheel_idx].get("run") == "uv run python tools/workflows/verify_wheel_contents.py dist"

    contrib = (_repo_root() / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "uv run check-wheel-contents --no-config dist" in contrib


def test_ci_packaging_smoke_test_includes_sdist_on_linux() -> None:
    """Validate packaging-smoke-test installs and smoke-tests the sdist on Linux (#358, #771)."""
    ci_path = _repo_root() / ".github" / "workflows" / "_ci-packaging.yml"
    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    job = ci["jobs"]["packaging-smoke-test"]
    steps = job.get("steps", [])

    sdist_step = next(
        (s for s in steps if "Source Distribution" in str(s.get("name", ""))),
        None,
    )
    assert sdist_step is not None, "packaging-smoke-test must include an sdist smoke-test step"
    assert sdist_step.get("if") == "runner.os == 'Linux'"
    sdist_run = str(sdist_step.get("run", ""))
    assert sdist_run == (
        "./tools/workflows/ci_packaging_smoke.sh sdist"
        ' --python "$PYTHON_VERSION" --env sdist_env dist/*.tar.gz'
    )
    helper_text = (_repo_root() / "tools" / "workflows" / "ci_packaging_smoke.sh").read_text(encoding="utf-8")
    assert '"$venv_py" "$smoke_script" --sdist "$OPT_ARCHIVE" --expect-rust' in helper_text

    contrib = (_repo_root() / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "tools/smoke_wheel.py --sdist dist/*.tar.gz" in contrib


def test_codecov_action_sha_aligned() -> None:
    """Validate all codecov/codecov-action references use a single SHA and comment (#360)."""
    workflows_dir = _repo_root() / ".github" / "workflows"
    codecov_lines: set[str] = set()
    for wf in sorted(workflows_dir.glob("*.yml")):
        for line in wf.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("uses:") and "codecov/codecov-action@" in stripped:
                codecov_lines.add(stripped)

    assert len(codecov_lines) == 1, f"Expected identical codecov-action uses, got {codecov_lines}"


def test_docs_linkcheck_scheduled_not_on_prs() -> None:
    """Validate Sphinx linkcheck runs on schedule/workflow_dispatch without gating PRs (#360)."""
    docs_path = _repo_root() / ".github" / "workflows" / "docs.yml"
    docs = yaml.safe_load(docs_path.read_text(encoding="utf-8"))
    triggers = docs.get("on", docs.get(True))
    assert "schedule" in triggers, "docs.yml must include a schedule trigger"
    assert isinstance(triggers["schedule"], list)
    assert triggers["schedule"][0].get("cron")

    steps = docs["jobs"]["build"]["steps"]
    strict_build = next(s for s in steps if s.get("name") == "Build All Sphinx Formats (Strict)")
    assert "linkcheck" not in str(strict_build.get("run", ""))

    linkcheck_step = next(
        (s for s in steps if "make -C docs linkcheck" in str(s.get("run", ""))),
        None,
    )
    assert linkcheck_step is not None, "docs.yml must include a linkcheck step"
    cond = str(linkcheck_step.get("if", ""))
    assert "schedule" in cond
    assert "workflow_dispatch" in cond
    assert "pull_request" not in cond

    conf_text = (_repo_root() / "docs" / "source" / "conf.py").read_text(encoding="utf-8")
    assert r"https://github\.com/.*/stargazers" in conf_text


def test_sync_pre_commit_deps_modes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate sync_pre_commit_deps detects drift and rewrites rev in --write mode (#360)."""
    assert sync_pre_commit_deps.sync_deps(tmp_path) == 1

    lock_file = tmp_path / "uv.lock"
    pre_commit_file = tmp_path / ".pre-commit-config.yaml"
    lock_file.write_text(
        '[[package]]\nname = "pre-commit"\nversion = "4.7.0"\n'
        '[[package]]\nname = "ruff"\nversion = "0.17.3"\n'
        '[[package]]\nname = "deptry"\nversion = "0.25.1"\n',
        encoding="utf-8",
    )
    pre_commit_file.write_text("- invalid-root-list\n", encoding="utf-8")
    assert sync_pre_commit_deps.sync_deps(tmp_path) == 1

    pre_commit_file.write_text(
        "repos:\n"
        "  - repo: meta\n"
        "  - repo: https://github.com/semgrep/pre-commit\n"
        "    rev: v1.187.0\n"
        "  - repo: https://github.com/astral-sh/ruff-pre-commit\n"
        "    rev: v0.16.10  # comment\n"
        "  - repo: https://github.com/osprey-oss/deptry\n"
        "    rev: 0.25.0\n"
        "  - repo: https://github.com/hukkin/mdformat\n"
        "    rev: 1.0.0\n"
        "    hooks:\n"
        "      - id: mdformat\n"
        "        additional_dependencies:\n"
        "          - ruff==0.16.10  # keep in sync\n",
        encoding="utf-8",
    )
    assert sync_pre_commit_deps.sync_deps(tmp_path) == 1
    err = capsys.readouterr().err
    assert "Version mismatch for ruff" in err
    assert "Version mismatch for deptry" in err
    assert "Version mismatch for pre-commit" not in err

    assert sync_pre_commit_deps.sync_deps(tmp_path, write=True) == 0
    updated = pre_commit_file.read_text(encoding="utf-8")
    assert "rev: v1.187.0" in updated
    assert "rev: v0.17.3  # comment" in updated
    assert "rev: 0.25.1" in updated
    assert "- ruff==0.17.3  # keep in sync" in updated
    assert sync_pre_commit_deps.sync_deps(tmp_path) == 0

    monkeypatch.setattr(sync_pre_commit_deps, "__file__", str(tmp_path / "tools" / "sync.py"))
    assert sync_pre_commit_deps.main([]) == 0


def test_ty_strict_rules_and_pre_commit_sync() -> None:
    """Validate [tool.ty] enforces truthiness-test-of-none-union and syncs with uv.lock (#292)."""
    repo = _repo_root()
    with (repo / "pyproject.toml").open("rb") as f:
        data = tomllib.load(f)

    ty_cfg = data.get("tool", {}).get("ty", {})
    rules = ty_cfg.get("rules", {})
    assert rules.get("all") == "error"
    assert "truthiness-test-of-none-union" not in rules
    assert ty_cfg.get("terminal", {}).get("error-on-warning") is True

    lint_deps = data.get("dependency-groups", {}).get("lint", [])
    assert any(dep.startswith("ty>=0.0.104") for dep in lint_deps)
    assert sync_pre_commit_deps.sync_deps(repo) == 0


def test_mdformat_config_and_plugins() -> None:
    """Validate shared .mdformat.toml, lint group plugins, and pinned hook deps (#472)."""
    repo = _repo_root()
    with (repo / ".mdformat.toml").open("rb") as f:
        mdformat_cfg = tomllib.load(f)

    assert mdformat_cfg == {"wrap": 110, "number": True, "end_of_line": "lf"}

    with (repo / "pyproject.toml").open("rb") as f:
        pyproject_data = tomllib.load(f)

    lint_deps = [str(d) for d in pyproject_data.get("dependency-groups", {}).get("lint", [])]
    for pkg in ("mdformat>=", "mdformat-frontmatter>=", "mdformat-gfm>=", "mdformat-ruff>="):
        assert any(d.startswith(pkg) for d in lint_deps), f"Missing {pkg} in [dependency-groups].lint"

    pc_raw = (repo / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "mdformat-tables is archived and merged here" in pc_raw
    pc_data = yaml.safe_load(pc_raw)
    mdformat_repo = next(r for r in pc_data["repos"] if "hukkin/mdformat" in str(r.get("repo")))
    mdformat_hook = mdformat_repo["hooks"][0]
    assert "args" not in mdformat_hook
    add_deps = [str(d) for d in mdformat_hook.get("additional_dependencies", [])]
    pinned_names = {d.split("==", 1)[0] for d in add_deps if "==" in d}
    assert pinned_names == {"mdformat-frontmatter", "mdformat-gfm", "mdformat-ruff", "ruff"}
    assert not any("mdformat-tables" in d for d in add_deps)
