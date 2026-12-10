"""Tests for bidirectional parity between .pre-commit-config.yaml and tools/quality_steps.py (#749)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import yaml
from tools.benchmark_models import BenchmarkMetric, BenchmarkReport, save_baseline_report
from tools.check_public_identity import check_file as check_identity_file
from tools.check_public_identity import main as check_identity_main
from tools.i18n_sync import check_catalog_completeness, check_relative_po_locations
from tools.quality_parity import (
    PRE_COMMIT_ONLY_HOOKS,
    PRE_COMMIT_TO_QUALITY_STEPS,
    QUALITY_ONLY_STEPS,
    UVX_PACKAGE_TO_PRE_COMMIT_REPO,
    hook_registry_key,
)
from tools.quality_steps import QUALITY_STEPS
from tools.sync_pre_commit_deps import main as sync_main
from tools.sync_pre_commit_deps import sync_deps

from tests.unit.conftest import REPO_ROOT

_WORKFLOW_REF_RE = re.compile(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml")
_FORBIDDEN_MUTATING_FLAGS: frozenset[str] = frozenset(
    {
        "--fix",
        "--in-place",
        "--reformat",
        "--write",
        "-w",
    },
)
_FORMATTERS_REQUIRING_CHECK_FLAG: frozenset[str] = frozenset(
    {
        "Cargo Formatter",
        "DjLint Jinja Format Check",
        "Markdown Format Check",
        "Pyproject TOML Format Check",
        "Ruff Formatter",
        "Ssort Statement Order Check",
        "Taplo Rust TOML Format Check",
        "UV Lockfile Check",
        "YAML Formatter Check",
    },
)


def _repo_root() -> Path:
    """Return repository root directory."""
    return REPO_ROOT


def _load_pre_commit_config() -> dict[str, Any]:
    """Load and parse .pre-commit-config.yaml."""
    cfg_path = _repo_root() / ".pre-commit-config.yaml"
    assert cfg_path.is_file()
    with cfg_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert isinstance(data, dict)
    return data


def test_pre_commit_hooks_exhaustively_partitioned_into_registries() -> None:
    """Verify every .pre-commit-config.yaml hook appears in exactly one parity registry (#749)."""
    config = _load_pre_commit_config()
    configured_keys = [
        hook_registry_key(str(repo_entry["repo"]), hook)
        for repo_entry in config["repos"]
        for hook in repo_entry["hooks"]
    ]

    assert len(configured_keys) == len(set(configured_keys)), "Duplicate (repo, alias_or_id) hook keys"
    configured_set = set(configured_keys)

    mapped_keys = set(PRE_COMMIT_TO_QUALITY_STEPS)
    skip_keys = set(PRE_COMMIT_ONLY_HOOKS)
    overlap = mapped_keys & skip_keys
    assert not overlap, f"Hooks appear in both mapped and pre-commit-only registries: {sorted(overlap)}"

    unmapped = configured_set - (mapped_keys | skip_keys)
    assert not unmapped, f"Unmapped hooks in .pre-commit-config.yaml: {sorted(unmapped)}"

    stale = (mapped_keys | skip_keys) - configured_set
    assert not stale, f"Stale hook entries in parity registries: {sorted(stale)}"

    for key, step_names in PRE_COMMIT_TO_QUALITY_STEPS.items():
        assert step_names, f"{key} must map to at least one QUALITY_STEPS entry"
        assert all(isinstance(s, str) and s.strip() for s in step_names)

    for key, rationale in PRE_COMMIT_ONLY_HOOKS.items():
        assert isinstance(rationale, str)
        assert len(rationale.strip()) >= 15, f"{key} must provide a descriptive rationale"


def test_bidirectional_quality_steps_coverage_and_read_only_commands() -> None:
    """Verify every QUALITY_STEPS entry is mapped or allowlisted and runs in read-only mode (#749)."""
    step_names = [name for name, _ in QUALITY_STEPS]
    assert len(step_names) == len(set(step_names)), "Duplicate step names in QUALITY_STEPS"
    steps_by_name = dict(QUALITY_STEPS)

    referenced_steps = {
        step_name for mapped_tuple in PRE_COMMIT_TO_QUALITY_STEPS.values() for step_name in mapped_tuple
    }
    missing_targets = referenced_steps - set(steps_by_name)
    assert not missing_targets, f"PRE_COMMIT_TO_QUALITY_STEPS references unknown steps: {missing_targets}"

    quality_only = set(QUALITY_ONLY_STEPS)
    overlap = referenced_steps & quality_only
    assert not overlap, f"Steps appear in both PRE_COMMIT_TO_QUALITY_STEPS and QUALITY_ONLY_STEPS: {overlap}"

    unaccounted_steps = set(steps_by_name) - (referenced_steps | quality_only)
    assert not unaccounted_steps, f"Orphan QUALITY_STEPS entries: {sorted(unaccounted_steps)}"

    stale_quality_only = quality_only - set(steps_by_name)
    assert not stale_quality_only, f"Stale QUALITY_ONLY_STEPS entries: {sorted(stale_quality_only)}"

    for step_name, rationale in QUALITY_ONLY_STEPS.items():
        assert isinstance(rationale, str)
        assert len(rationale.strip()) >= 15, f"{step_name} must provide a descriptive rationale"

    assert set(steps_by_name) >= _FORMATTERS_REQUIRING_CHECK_FLAG
    for step_name, cmd in QUALITY_STEPS:
        assert cmd, f"{step_name} must define a non-empty command tuple"
        bad_flags = set(cmd) & _FORBIDDEN_MUTATING_FLAGS
        assert not bad_flags, f"{step_name} contains mutating flag(s) {sorted(bad_flags)}: {cmd}"
        if step_name in _FORMATTERS_REQUIRING_CHECK_FLAG:
            assert "--check" in cmd, f"Formatter step {step_name} must pass --check: {cmd}"


def test_ci_skip_hooks_have_zero_ci_blind_spots() -> None:
    """Verify every ci.skip hook maps to QUALITY_STEPS or an existing .github/workflows/*.yml file (#749)."""
    root = _repo_root()
    config = _load_pre_commit_config()
    ci_skip_ids = set(config["ci"]["skip"])
    assert ci_skip_ids

    hooks_by_id: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for repo_entry in config["repos"]:
        repo_url = str(repo_entry["repo"])
        for hook in repo_entry["hooks"]:
            hooks_by_id.setdefault(str(hook["id"]), []).append((repo_url, hook))

    for skip_id in sorted(ci_skip_ids):
        matching_hooks = hooks_by_id.get(skip_id, [])
        assert matching_hooks, f"ci.skip entry {skip_id!r} matches no hook in .pre-commit-config.yaml"
        non_manual = [
            (repo_url, hook) for repo_url, hook in matching_hooks if hook.get("stages") != ["manual"]
        ]
        assert non_manual, f"ci.skip entry {skip_id!r} only matched manual-stage hooks"

        for repo_url, hook in non_manual:
            key = hook_registry_key(repo_url, hook)
            if key in PRE_COMMIT_TO_QUALITY_STEPS:
                continue

            rationale = PRE_COMMIT_ONLY_HOOKS[key]
            workflow_refs = _WORKFLOW_REF_RE.findall(rationale)
            assert workflow_refs, (
                f"ci.skip hook {key} is excluded from QUALITY_STEPS without referencing a CI workflow"
            )
            for wf_rel in workflow_refs:
                assert (root / wf_rel).is_file(), f"Missing workflow {wf_rel} referenced by {key}"


def test_uvx_pinned_versions_match_pre_commit_revs_and_sync_round_trip(tmp_path: Path) -> None:
    """Verify uvx --from <pkg>==<ver> pins match .pre-commit-config.yaml revs and sync cleanly (#749)."""
    root = _repo_root()
    config = _load_pre_commit_config()
    revs_by_repo = {str(entry["repo"]): str(entry["rev"]) for entry in config["repos"] if "rev" in entry}

    seen_uvx_pkgs: set[str] = set()
    for step_name, cmd in QUALITY_STEPS:
        if cmd[0] != "uvx":
            continue

        assert "--from" in cmd, f"uvx step {step_name} must pin package via --from <pkg>==<ver>"
        from_idx = cmd.index("--from")
        spec = cmd[from_idx + 1]
        assert "==" in spec, f"uvx step {step_name} --from spec must pin exact == version: {spec}"
        pkg_name, pinned_ver = spec.split("==", 1)
        seen_uvx_pkgs.add(pkg_name)

        assert pkg_name in UVX_PACKAGE_TO_PRE_COMMIT_REPO, (
            f"uvx package {pkg_name!r} in {step_name} missing from UVX_PACKAGE_TO_PRE_COMMIT_REPO"
        )
        repo_url = UVX_PACKAGE_TO_PRE_COMMIT_REPO[pkg_name]
        assert repo_url in revs_by_repo, f"Unknown pre-commit repo {repo_url} for uvx package {pkg_name}"
        expected_ver = revs_by_repo[repo_url].lstrip("v")
        assert pinned_ver == expected_ver, (
            f"{step_name} pins {pkg_name}=={pinned_ver}, expected {expected_ver} from {repo_url}"
        )

    assert seen_uvx_pkgs == set(UVX_PACKAGE_TO_PRE_COMMIT_REPO)

    # Verify sync_pre_commit_deps.py detects and repairs drifted uvx pins in tools/quality_steps.py.
    shutil.copy2(root / "uv.lock", tmp_path / "uv.lock")
    shutil.copy2(root / ".pre-commit-config.yaml", tmp_path / ".pre-commit-config.yaml")
    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    orig_qs = (root / "tools" / "quality_steps.py").read_text(encoding="utf-8")
    drifted_qs = orig_qs.replace("taplo==0.9.3", "taplo==0.0.1").replace(
        "semgrep==1.187.0",
        "semgrep==0.0.1",
    )
    assert drifted_qs != orig_qs
    target_qs = tools_dir / "quality_steps.py"
    target_qs.write_text(drifted_qs, encoding="utf-8")

    assert sync_deps(tmp_path, write=False) == 1
    assert sync_main(["--sync", "--root", str(tmp_path)]) == 0
    assert target_qs.read_text(encoding="utf-8") == orig_qs
    assert sync_deps(tmp_path, write=False) == 0

    # Verify non-PEP-440 revisions (e.g. commit SHAs) fail and leave quality_steps.py intact.
    pc_copy = tmp_path / ".pre-commit-config.yaml"
    orig_pc = pc_copy.read_text(encoding="utf-8")
    pc_copy.write_text(
        orig_pc.replace("rev: v0.9.3", "rev: 5b347735947a217678618f756aeee4ab9f3d1ee9", 1),
        encoding="utf-8",
    )
    assert sync_deps(tmp_path, write=False) == 1
    assert sync_deps(tmp_path, write=True) == 1
    assert target_qs.read_text(encoding="utf-8") == orig_qs

    # Verify falsy non-dict YAML roots (e.g. [], false) fail while an empty YAML file succeeds.
    target_qs.unlink()
    for invalid_yaml in ("[]\n", "false\n", "0\n", '""\n'):
        pc_copy.write_text(invalid_yaml, encoding="utf-8")
        assert sync_deps(tmp_path, write=False) == 1

    pc_copy.write_text("# empty yaml document\n", encoding="utf-8")
    assert sync_deps(tmp_path, write=False) == 0


def test_i18n_validate_enforces_no_absolute_locale_paths(tmp_path: Path) -> None:
    """Verify tools.i18n validate rejects POSIX, Windows drive, and UNC paths in #: comments (#749)."""
    assert check_relative_po_locations(tmp_path / "missing.po") == []

    locale_dir = tmp_path / "locale"
    en_dir = locale_dir / "en" / "LC_MESSAGES"
    en_dir.mkdir(parents=True)

    pot_file = locale_dir / "findfmt.pot"
    po_file = en_dir / "findfmt.po"

    clean_catalog = (
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        "#: src/findfmt/cli/main.py:12\n"
        "#: \u2068src/findfmt/my dir/helper.py\u2069:4\n"
        "#:   \n"
        'msgid "Hello"\nmsgstr "Hello"\n'
    )
    pot_file.write_text(clean_catalog, encoding="utf-8")
    po_file.write_text(clean_catalog, encoding="utf-8")
    assert check_catalog_completeness(locale_dir, "findfmt", complete_locales=("en",)) == []

    pot_file.write_text(
        clean_catalog.replace("#: src/findfmt/cli/main.py:12", "#:   /home/user/src/findfmt/cli/main.py:12"),
        encoding="utf-8",
    )
    po_file.write_text(
        clean_catalog.replace("#: src/findfmt/cli/main.py:12", r"#: C:\repo\src\findfmt\cli\main.py:12"),
        encoding="utf-8",
    )
    errs = check_catalog_completeness(locale_dir, "findfmt", complete_locales=("en",))
    assert len(errs) == 2
    assert all("absolute location path in comment" in err for err in errs)

    unc_file = tmp_path / "unc.po"
    unc_file.write_text(
        clean_catalog.replace(
            "#: src/findfmt/cli/main.py:12",
            "#: \u2068/home/user/my project/main.py\u2069:12\n"
            r"#: \\server\share\src\findfmt\cli\main.py:12",
        ),
        encoding="utf-8",
    )
    unc_errs = check_relative_po_locations(unc_file)
    assert len(unc_errs) == 2
    assert all("absolute location path in comment" in err for err in unc_errs)


def test_identity_and_home_path_hygiene_hooks_and_baseline_sanitization(tmp_path: Path) -> None:
    """Verify personal home paths and non-public author emails are rejected by hooks and benchmark saves."""
    sample_home = "/home/" + "alice/project"
    sample_mac = "/Users/" + "alice/project"
    sample_win = "C:\\Users\\" + "alice\\project"
    sample_corp = "Brandon Perkins" + " <private@corp.example>"

    clean_file = tmp_path / "clean.txt"
    clean_file.write_text(
        "/home/user/.config/findfmt/config.toml\n"
        "/home/dev/findfmt\n"
        "/home/runner/work/findfmt\n"
        "Brandon Perkins <bdperkin@gmail.com>\n",
        encoding="utf-8",
    )
    assert check_identity_file(clean_file) == []
    assert check_identity_file(tmp_path / "missing.txt") == []
    assert check_identity_main([str(clean_file)]) == 0

    dirty_file = tmp_path / "dirty.txt"
    dirty_file.write_text(
        f"{sample_home}\n{sample_mac}\n{sample_win}\n{sample_corp}\n",
        encoding="utf-8",
    )
    violations = check_identity_file(dirty_file)
    assert len(violations) == 4
    assert check_identity_main([str(dirty_file)]) == 1

    out_path = tmp_path / "baseline.json"
    report = BenchmarkReport(
        timestamp="2026-12-10T00:00:00Z",
        findfmt_version="1.5.1",
        python_version="3.14",
        platform="linux",
        seed=42,
        metrics=[
            BenchmarkMetric("repo", str(_repo_root()), 1, 1, 0.1, 10.0, 10.0, 1.0, 100, 0.1),
            BenchmarkMetric("home", sample_home, 1, 1, 0.1, 10.0, 10.0, 1.0, 100, 0.1),
            BenchmarkMetric("tmp", "/tmp/bench_dir", 1, 1, 0.1, 10.0, 10.0, 1.0, 100, 0.1),
        ],
    )
    save_baseline_report(report, out_path)
    saved = out_path.read_text(encoding="utf-8")
    assert '"target_path": "."' in saved
    assert '"target_path": "~/project"' in saved
    assert '"target_path": "/tmp/bench_dir"' in saved
    assert sample_home not in saved
