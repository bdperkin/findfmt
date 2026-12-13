"""Repository file target collections for read-only quality verification steps."""

from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
CARGO_MANIFEST = "findfmt_rs/Cargo.toml"

RUST_TOML_FILES: tuple[str, ...] = (
    "findfmt_rs/Cargo.toml",
    "findfmt_rs/about.toml",
    "findfmt_rs/clippy.toml",
    "findfmt_rs/deny.toml",
    "findfmt_rs/osv-scanner.toml",
    "findfmt_rs/rustfmt.toml",
    "findfmt_rs/fuzz/Cargo.toml",
    "rust-toolchain.toml",
)

WORKFLOW_FILES: tuple[str, ...] = tuple(
    sorted(
        p.relative_to(_REPO_ROOT).as_posix()
        for p in (_REPO_ROOT / ".github" / "workflows").iterdir()
        if p.is_file() and p.suffix in {".yml", ".yaml"}
    ),
)

ISSUE_FORM_FILES: tuple[str, ...] = tuple(
    sorted(
        p.relative_to(_REPO_ROOT).as_posix()
        for p in (_REPO_ROOT / ".github" / "ISSUE_TEMPLATE").iterdir()
        if p.is_file() and p.suffix in {".yml", ".yaml"} and p.name not in {"config.yml", "config.yaml"}
    ),
)

TRACKED_YAML_TARGETS: tuple[str, ...] = (
    ".clusterfuzzlite/project.yaml",
    ".coderabbit.yaml",
    ".gitguardian.yaml",
    ".github/ISSUE_TEMPLATE",
    ".github/codecov.yml",
    ".github/dependabot.yml",
    ".github/labeler.yml",
    ".github/labels.yml",
    ".github/mergify.yml",
    ".github/release-drafter.yml",
    ".github/workflows",
    ".pre-commit-config.yaml",
    ".readthedocs.yaml",
    ".semgrep.yml",
    ".trivyignore.yaml",
    ".yamllint.yaml",
)

MARKDOWN_TARGETS: tuple[str, ...] = (
    ".github/prompts",
    ".github/pull_request_template.md",
    "docs/performance.md",
    "docs/source",
    *sorted(p.name for p in _REPO_ROOT.glob("*.md")),
)

BLOCKLINT_SKIP_FILES = (
    "tests/unit/test_cli/test_pager_tty_streaming.py,"
    "tests/unit/test_tools/test_suppression_auditor.py,"
    "tools/suppression_auditor.py"
)

BLOCKLINT_TARGETS: tuple[str, ...] = (
    ".github/pull_request_template.md",
    "ACCESSIBILITY.md",
    "AGENTS.md",
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "README.md",
    "SECURITY.md",
    "SUPPORT.md",
    "docs/performance.md",
    *sorted(
        p.relative_to(_REPO_ROOT).as_posix()
        for folder, pattern in (
            (".github/prompts", "*.md"),
            ("docs/source", "*.md"),
            ("docs/source", "*.rst"),
            ("findfmt_rs/src", "*.rs"),
            ("src", "*.py"),
            ("src", "*.pyi"),
            ("tests", "*.py"),
            ("tools", "*.py"),
        )
        for p in (_REPO_ROOT / folder).rglob(pattern)
        if "__pycache__" not in p.parts
    ),
)

SHELL_TARGETS: tuple[str, ...] = (
    ".clusterfuzzlite/build.sh",
    *sorted(p.relative_to(_REPO_ROOT).as_posix() for p in (_REPO_ROOT / "tools").rglob("*.sh")),
)
