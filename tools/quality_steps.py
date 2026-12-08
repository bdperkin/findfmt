"""Quality verification step definitions, Cargo PATH resolution, and CLI parser."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from tools.dep_matrix import VALID_FORK_STRATEGIES, VALID_PRERELEASES, VALID_RESOLUTIONS
from tools.quality_targets import (
    BLOCKLINT_SKIP_FILES,
    BLOCKLINT_TARGETS,
    CARGO_MANIFEST,
    ISSUE_FORM_FILES,
    MARKDOWN_TARGETS,
    RUST_TOML_FILES,
    SHELL_TARGETS,
    TRACKED_YAML_TARGETS,
    WORKFLOW_FILES,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

QUALITY_STEPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Ruff Linter", ("uv", "run", "ruff", "check")),
    ("Ruff Formatter", ("uv", "run", "ruff", "format", "--check")),
    ("Ty Type Checker", ("uv", "run", "ty", "check")),
    ("Cargo Formatter", ("cargo", "fmt", "--manifest-path", CARGO_MANIFEST, "--check")),
    ("Cargo Check", ("cargo", "check", "--manifest-path", CARGO_MANIFEST, "--locked")),
    (
        "Cargo Clippy (Extension)",
        ("cargo", "clippy", "--manifest-path", CARGO_MANIFEST, "--locked", "--lib", "--", "-D", "warnings"),
    ),
    (
        "Cargo Clippy (All Targets)",
        (
            "cargo",
            "clippy",
            "--manifest-path",
            CARGO_MANIFEST,
            "--locked",
            "--no-default-features",
            "--all-targets",
            "--",
            "-D",
            "warnings",
        ),
    ),
    (
        "Cargo Clippy (Optional Features)",
        (
            "cargo",
            "clippy",
            "--manifest-path",
            CARGO_MANIFEST,
            "--locked",
            "--no-default-features",
            "--features",
            "classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika",
            "--all-targets",
            "--",
            "-D",
            "warnings",
        ),
    ),
    (
        "Cargo Fetch Dependencies",
        ("cargo", "fetch", "--manifest-path", CARGO_MANIFEST, "--locked"),
    ),
    (
        "Cargo Deny Policy",
        (
            "cargo",
            "deny",
            "--manifest-path",
            CARGO_MANIFEST,
            "--offline",
            "check",
            "licenses",
            "bans",
            "sources",
        ),
    ),
    ("Cargo Machete Dependencies", ("cargo", "machete", "findfmt_rs")),
    (
        "Cargo Package Manifest",
        ("cargo", "package", "--list", "--manifest-path", CARGO_MANIFEST, "--allow-dirty"),
    ),
    (
        "Cargo Test",
        ("cargo", "test", "--manifest-path", CARGO_MANIFEST, "--locked", "--no-default-features"),
    ),
    (
        "Cargo Test (Optional Features)",
        (
            "cargo",
            "test",
            "--manifest-path",
            CARGO_MANIFEST,
            "--locked",
            "--no-default-features",
            "--features",
            "classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika",
        ),
    ),
    ("Pytest & Coverage", ("uv", "run", "pytest")),
    ("UV Lockfile Check", ("uv", "lock", "--check")),
    ("Validate Pyproject Schema", ("uv", "run", "validate-pyproject", "pyproject.toml")),
    (
        "Pyproject TOML Format Check",
        (
            "uvx",
            "--from",
            "pyproject-fmt==2.31.3",
            "pyproject-fmt",
            "--check",
            "--max-supported-python",
            "3.15",
            "pyproject.toml",
        ),
    ),
    (
        "Taplo Rust TOML Format Check",
        ("uvx", "--from", "taplo==0.9.3", "taplo", "fmt", "--check", *RUST_TOML_FILES),
    ),
    (
        "Taplo Rust TOML Linter",
        ("uvx", "--from", "taplo==0.9.3", "taplo", "lint", "--no-schema", *RUST_TOML_FILES),
    ),
    ("Pyroma Package Metadata", ("uv", "run", "pyroma", "-d", "--min=10", ".")),
    (
        "Ssort Statement Order Check",
        ("uvx", "--from", "ssort==0.19.0", "ssort", "--check", "src", "tests", "tools"),
    ),
    ("Interrogate Docstrings", ("uv", "run", "interrogate", "src", "tools")),
    ("Pylint Duplicate Code", ("uv", "run", "pylint", "src", "tools")),
    ("Radon Cyclomatic Complexity", ("uv", "run", "radon", "cc", "src", "tools", "-s", "-a")),
    ("Xenon Complexity Assertions", ("uv", "run", "xenon", "-b", "B", "-m", "B", "-a", "A", "src", "tools")),
    ("Deptry Dependencies", ("uv", "run", "deptry", ".")),
    ("Vulture Dead Code", ("uv", "run", "vulture", "src", "tools")),
    (
        "YAML Formatter Check",
        ("uvx", "--from", "yamlfix==1.19.1", "yamlfix", "--check", *TRACKED_YAML_TARGETS),
    ),
    ("YAML Linter", ("uv", "run", "yamllint", "-c", ".yamllint.yaml", ".")),
    (
        "Validate Codecov Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.codecov", ".github/codecov.yml"),
    ),
    (
        "Validate Dependabot Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.dependabot", ".github/dependabot.yml"),
    ),
    (
        "Validate GitHub Issue Config Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.github-issue-config",
            ".github/ISSUE_TEMPLATE/config.yml",
        ),
    ),
    (
        "Validate GitHub Issue Forms Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.github-issue-forms", *ISSUE_FORM_FILES),
    ),
    (
        "Validate GitHub Workflows Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.github-workflows", *WORKFLOW_FILES),
    ),
    (
        "Validate Workflow Timeouts Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "custom.github-workflows-require-timeout",
            *WORKFLOW_FILES,
        ),
    ),
    (
        "Validate Mergify Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.mergify", ".github/mergify.yml"),
    ),
    (
        "Validate ReadTheDocs Schema",
        ("uv", "run", "check-jsonschema", "--builtin-schema", "vendor.readthedocs", ".readthedocs.yaml"),
    ),
    (
        "Validate Renovate Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.renovate",
            "--regex-variant",
            "nonunicode",
            ".github/renovate.json",
        ),
    ),
    (
        "DjLint Jinja Format Check",
        ("uvx", "--from", "djlint==1.54.2", "djlint", "--profile=jinja", "--check", "docs/source/_templates"),
    ),
    (
        "DjLint Jinja Linter",
        ("uvx", "--from", "djlint==1.54.2", "djlint", "--profile=jinja", "--lint", "docs/source/_templates"),
    ),
    ("Markdown Format Check", ("uv", "run", "mdformat", "--check", *MARKDOWN_TARGETS)),
    (
        "PyMarkdown Linter",
        ("uvx", "--from", "pymarkdownlnt==0.9.42", "pymarkdown", "scan", "--recurse", *MARKDOWN_TARGETS),
    ),
    (
        "ShellCheck Static Analysis",
        ("uvx", "--from", "shellcheck-py==0.11.0.1", "shellcheck", *SHELL_TARGETS),
    ),
    (
        "Zizmor Workflow & Pre-Commit Security",
        ("uvx", "--from", "zizmor==1.33.1", "zizmor", "--no-progress", ".github", ".pre-commit-config.yaml"),
    ),
    (
        "Semgrep Hybrid Security & Boundary Audit",
        (
            "uvx",
            "--python",
            ">=3.11,<3.15",
            "--from",
            "semgrep==1.187.0",
            "semgrep",
            "--config",
            ".semgrep.yml",
            "--error",
            "--metrics=off",
            "--disable-version-check",
            "--quiet",
            "src",
            "tools",
            "findfmt_rs",
        ),
    ),
    ("Codespell Spelling", ("uv", "run", "codespell")),
    (
        "Blocklint Inclusive Language",
        (
            "uv",
            "run",
            "blocklint",
            "--max-issue-threshold",
            "1",
            "--skip-files",
            BLOCKLINT_SKIP_FILES,
            *BLOCKLINT_TARGETS,
        ),
    ),
    (
        "EditorConfig Compliance",
        ("uvx", "--from", "editorconfig-checker==3.11.1", "ec", "-disable-indent-size"),
    ),
    ("File Line Length Check", ("uv", "run", "python", "tools/line_linter.py")),
    ("Gettext Catalog Validation", ("uv", "run", "python", "-m", "tools.i18n", "validate")),
    ("Suppression Audit", ("uv", "run", "python", "tools/suppression_auditor.py")),
    ("Pre-Commit Dependency Sync", ("uv", "run", "python", "tools/sync_pre_commit_deps.py")),
    ("Codecov Component Sync", ("uv", "run", "python", "tools/sync_codecov_components.py")),
    ("CLI & Markdown Docs SoT Sync", ("uv", "run", "python", "tools/sync_cli_docs.py")),
    ("UV Dependency Audit", ("uv", "audit", "--preview-features", "audit-command")),
)


_GITHUB_ANNOTATION_VARS: dict[tuple[str, ...], str] = {
    ("uv", "run", "ruff", "check"): "RUFF_OUTPUT_FORMAT",
    ("uv", "run", "ty", "check"): "TY_OUTPUT_FORMAT",
}


def _prepend_cargo_bin_to_path(current_path: str, cargo_bin_dir: Path) -> str:
    """Ensure `cargo_bin_dir` leads `current_path` without duplicate entries."""
    cargo_bin_str = str(cargo_bin_dir)
    path_parts = [p for p in current_path.split(os.pathsep) if p and p != cargo_bin_str]
    return os.pathsep.join([cargo_bin_str, *path_parts])


def _resolve_cargo_step(argv: list[str], env: dict[str, str], home_dir: Path | None) -> None:
    """Prepend `~/.cargo/bin` to `env['PATH']` and resolve the `cargo` executable in `argv`."""
    cargo_bin_dir = (home_dir or Path.home()) / ".cargo" / "bin"
    if cargo_bin_dir.is_dir():
        env["PATH"] = _prepend_cargo_bin_to_path(env.get("PATH", ""), cargo_bin_dir)

    resolved_cargo = shutil.which("cargo", path=env.get("PATH"))
    if resolved_cargo is not None:
        argv[0] = resolved_cargo


def _github_annotation_var(argv: Sequence[str], source_env: Mapping[str, str]) -> str | None:
    """Return the GitHub Actions output-format environment variable for `argv`, if applicable."""
    if source_env.get("GITHUB_ACTIONS") != "true":
        return None

    return _GITHUB_ANNOTATION_VARS.get(tuple(argv[:4]))


def prepare_step_execution(
    cmd: Sequence[str],
    *,
    home_dir: Path | None = None,
    base_env: Mapping[str, str] | None = None,
) -> tuple[list[str], dict[str, str] | None]:
    """Resolve Cargo PATH and GitHub Actions inline annotation formats for quality steps."""
    argv = list(cmd)
    source_env = os.environ if base_env is None else base_env
    ann_var = _github_annotation_var(argv, source_env)
    is_cargo = bool(argv and argv[0] == "cargo")
    if not is_cargo and ann_var is None:
        return argv, None

    env = dict(source_env)
    if ann_var is not None:
        env.setdefault(ann_var, "github")

    if is_cargo:
        _resolve_cargo_step(argv, env, home_dir)

    return argv, env


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for verify_quality.py and dependency matrix modes."""
    parser = argparse.ArgumentParser(
        description="Run findfmt quality suite, multi-Python runner, or dependency matrix.",
    )
    parser.add_argument(
        "--list",
        dest="list_sessions",
        action="store_true",
        help="List supported Python interpreter sessions and dependency matrix cells.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--all-pythons",
        action="store_true",
        help="Run pytest across every supported Python interpreter (3.11-3.15).",
    )
    mode_group.add_argument(
        "--pythons",
        help="Comma-separated list of Python versions to test (e.g. '3.11,3.15').",
    )
    mode_group.add_argument(
        "--smoke",
        action="store_true",
        help="Run curated 2-cell PR dependency smoke matrix (M1, M2).",
    )
    mode_group.add_argument(
        "--full",
        action="store_true",
        help="Run all 6 pruned dependency matrix permutations (M1-M6).",
    )
    parser.add_argument("--resolution", choices=VALID_RESOLUTIONS, help="uv --resolution mode.")
    parser.add_argument("--prerelease", choices=VALID_PRERELEASES, help="uv --prerelease mode.")
    parser.add_argument("--fork-strategy", choices=VALID_FORK_STRATEGIES, help="uv --fork-strategy mode.")
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python interpreter version or path for ephemeral virtualenvs.",
    )
    return parser
