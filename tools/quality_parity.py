"""Bidirectional parity registries between .pre-commit-config.yaml and tools/quality_steps.py (#749)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

HookKey = tuple[str, str]
_PRE_COMMIT_HOOKS_REPO = "https://github.com/pre-commit/pre-commit-hooks"
_PYGREP_HOOKS_REPO = "https://github.com/pre-commit/pygrep-hooks"
_CHECK_JSONSCHEMA_REPO = "https://github.com/python-jsonschema/check-jsonschema"
_PRE_COMMIT_RUST_REPO = "https://github.com/doublify/pre-commit-rust"
_VALE_REPO = "https://github.com/vale-cli/vale"


def hook_registry_key(repo_url: str, hook: Mapping[str, object]) -> HookKey:
    """Return canonical `(repo_url, alias_or_id)` registry key for a pre-commit hook entry."""
    raw_alias = hook.get("alias")
    alias = str(raw_alias).strip() if isinstance(raw_alias, str) else ""
    identifier = alias or str(hook["id"]).strip()
    return (repo_url, identifier)


UVX_PACKAGE_TO_PRE_COMMIT_REPO: dict[str, str] = {
    "djlint": "https://github.com/djlint/djLint",
    "editorconfig-checker": "https://github.com/editorconfig-checker/editorconfig-checker.python",
    "pymarkdownlnt": "https://github.com/jackdewinter/pymarkdown",
    "pyproject-fmt": "https://github.com/tox-dev/pyproject-fmt",
    "semgrep": "https://github.com/semgrep/pre-commit",
    "shellcheck-py": "https://github.com/shellcheck-py/shellcheck-py",
    "ssort": "https://github.com/bwhmather/ssort",
    "taplo": "https://github.com/ComPWA/taplo-pre-commit",
    "yamlfix": "https://github.com/lyz-code/yamlfix",
    "zizmor": "https://github.com/zizmorcore/zizmor-pre-commit",
}
PRE_COMMIT_TO_QUALITY_STEPS: dict[HookKey, tuple[str, ...]] = {
    ("https://github.com/pre-commit/sync-pre-commit-deps", "sync-pre-commit-deps"): (
        "Pre-Commit Dependency Sync",
    ),
    ("https://github.com/tox-dev/pyproject-fmt", "pyproject-fmt"): ("Pyproject TOML Format Check",),
    ("https://github.com/ComPWA/taplo-pre-commit", "taplo-format"): ("Taplo Rust TOML Format Check",),
    ("https://github.com/ComPWA/taplo-pre-commit", "taplo-lint"): ("Taplo Rust TOML Linter",),
    ("https://github.com/abravalheri/validate-pyproject", "validate-pyproject"): (
        "Validate Pyproject Schema",
    ),
    ("https://github.com/astral-sh/uv-pre-commit", "uv-lock"): ("UV Lockfile Check",),
    ("https://github.com/astral-sh/uv-pre-commit", "uv-audit"): ("UV Dependency Audit",),
    ("https://github.com/regebro/pyroma", "pyroma"): ("Pyroma Package Metadata",),
    ("https://github.com/bwhmather/ssort", "ssort"): ("Ssort Statement Order Check",),
    ("https://github.com/astral-sh/ruff-pre-commit", "ruff-check"): ("Ruff Linter",),
    ("https://github.com/astral-sh/ruff-pre-commit", "ruff-format"): ("Ruff Formatter",),
    ("https://github.com/astral-sh/ty-pre-commit", "ty"): ("Ty Type Checker",),
    ("https://github.com/osprey-oss/deptry", "deptry"): ("Deptry Dependencies",),
    ("https://github.com/jendrikseipp/vulture", "vulture"): ("Vulture Dead Code",),
    ("https://github.com/rubik/xenon", "xenon"): ("Xenon Complexity Assertions",),
    ("https://github.com/econchick/interrogate", "interrogate"): ("Interrogate Docstrings",),
    ("https://github.com/pylint-dev/pylint", "pylint"): ("Pylint Duplicate Code",),
    (_PRE_COMMIT_RUST_REPO, "cargo-fmt"): ("Cargo Formatter",),
    (_PRE_COMMIT_RUST_REPO, "cargo-check"): ("Cargo Check",),
    (_PRE_COMMIT_RUST_REPO, "cargo-clippy"): ("Cargo Clippy (Extension)",),
    (_PRE_COMMIT_RUST_REPO, "cargo-clippy-all-targets"): ("Cargo Clippy (All Targets)",),
    (_PRE_COMMIT_RUST_REPO, "cargo-clippy-features"): ("Cargo Clippy (Optional Features)",),
    ("https://github.com/lyz-code/yamlfix", "yamlfix"): ("YAML Formatter Check",),
    ("https://github.com/adrienverge/yamllint", "yamllint"): ("YAML Linter",),
    (_CHECK_JSONSCHEMA_REPO, "check-codecov"): ("Validate Codecov Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-dependabot"): ("Validate Dependabot Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-github-issue-config"): ("Validate GitHub Issue Config Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-github-issue-forms"): ("Validate GitHub Issue Forms Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-github-workflows"): ("Validate GitHub Workflows Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-github-workflows-require-timeout"): (
        "Validate Workflow Timeouts Schema",
    ),
    (_CHECK_JSONSCHEMA_REPO, "check-mergify"): ("Validate Mergify Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-readthedocs"): ("Validate ReadTheDocs Schema",),
    (_CHECK_JSONSCHEMA_REPO, "check-renovate"): ("Validate Renovate Schema",),
    ("https://github.com/djlint/djLint", "djlint-reformat-jinja"): ("DjLint Jinja Format Check",),
    ("https://github.com/djlint/djLint", "djlint-jinja"): ("DjLint Jinja Linter",),
    ("https://github.com/hukkin/mdformat", "mdformat"): ("Markdown Format Check",),
    ("https://github.com/jackdewinter/pymarkdown", "pymarkdown"): ("PyMarkdown Linter",),
    ("https://github.com/shellcheck-py/shellcheck-py", "shellcheck"): ("ShellCheck Static Analysis",),
    ("https://github.com/zizmorcore/zizmor-pre-commit", "zizmor"): ("Zizmor Workflow & Pre-Commit Security",),
    ("https://github.com/semgrep/pre-commit", "semgrep"): ("Semgrep Hybrid Security & Boundary Audit",),
    ("https://github.com/codespell-project/codespell", "codespell"): ("Codespell Spelling",),
    ("https://github.com/PrincetonUniversity/blocklint", "blocklint"): ("Blocklint Inclusive Language",),
    (
        "https://github.com/editorconfig-checker/editorconfig-checker.python",
        "editorconfig-checker",
    ): ("EditorConfig Compliance",),
    ("local", "check-no-absolute-locale-paths"): ("Gettext Catalog Validation",),
    ("local", "file-line-length-check"): ("File Line Length Check",),
    ("local", "i18n-catalog-check"): ("Gettext Catalog Validation",),
    ("local", "suppression-audit"): ("Suppression Audit",),
}
PRE_COMMIT_ONLY_HOOKS: dict[HookKey, str] = {
    (
        "meta",
        "check-hooks-apply",
    ): "Built-in pre-commit meta hook specific to the pre-commit harness.",
    (
        "meta",
        "check-useless-excludes",
    ): "Built-in pre-commit meta hook specific to the pre-commit harness.",
    ("meta", "identity"): "Manual-stage diagnostic file-listing helper for pre-commit.",
    (
        "https://github.com/pre-commit-ci/pre-commit-ci-config",
        "check-pre-commit-ci-config",
    ): "Validates pre-commit.ci service stanza; enforced by pre-commit.ci and test_pre_commit_config.py.",
    (_PRE_COMMIT_HOOKS_REPO, "check-added-large-files"): (
        "Git staging blob-size check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-ast"): (
        "Python syntax check superseded in QUALITY_STEPS by ruff, ty, and pytest; run by pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-case-conflict"): (
        "Git index case-collision check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-executables-have-shebangs"): (
        "Git mode/shebang staging check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-illegal-windows-names"): (
        "Pre-commit fail-language filename regex enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-json"): (
        "Staged JSON syntax check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-merge-conflict"): (
        "Git conflict-marker check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-shebang-scripts-are-executable"): (
        "Git mode/shebang staging check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-toml"): (
        "Staged TOML syntax check superseded in QUALITY_STEPS by validate-pyproject and taplo."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-vcs-permalinks"): (
        "Staged permalink hygiene check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-xml"): (
        "Staged XML and SVG syntax check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "check-yaml"): (
        "Staged YAML syntax check superseded in QUALITY_STEPS by yamllint and yamlfix."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "debug-statements"): (
        "Staged debug-statement check superseded in QUALITY_STEPS by Ruff T100 rules; run by pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "destroyed-symlinks"): (
        "Git index broken-symlink detector enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "detect-private-key"): (
        "Staged PEM key check enforced by pre-commit.ci and GitGuardian."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "end-of-file-fixer"): (
        "Mutating EOF newline fixer; read-only compliance verified by EditorConfig Compliance."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "file-contents-sorter"): (
        "Mutating sorter for Vale wordlists; enforced on every PR by pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "fix-byte-order-marker"): (
        "Mutating UTF-8 BOM stripper; read-only compliance verified by EditorConfig Compliance."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "forbid-submodules"): (
        "Git index submodule check enforced by pre-commit and pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "mixed-line-ending"): (
        "Mutating LF line-ending fixer; read-only compliance verified by EditorConfig Compliance."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "name-tests-test"): (
        "Test filename prefix check enforced on every PR by pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "no-commit-to-branch"): (
        "Local protected-branch commit guard enforced by pre-commit and GitHub Rulesets."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "pretty-format-json"): (
        "Mutating 2-space JSON formatter enforced on every PR by pre-commit.ci."
    ),
    (_PRE_COMMIT_HOOKS_REPO, "trailing-whitespace"): (
        "Mutating whitespace trimmer; read-only compliance verified by EditorConfig Compliance."
    ),
    ("https://github.com/astral-sh/uv-pre-commit", "uv-export"): (
        "Mutating requirements exporter without a --check flag; enforced on every PR by pre-commit.ci."
    ),
    ("https://github.com/marcogorelli/absolufy-imports", "absolufy-imports"): (
        "Per-file AST import rewriter lacking a read-only --check mode; enforced by pre-commit.ci and Ruff."
    ),
    ("https://github.com/asottile/add-trailing-comma", "add-trailing-comma"): (
        "Per-file AST comma mutator lacking a read-only --check mode; enforced on every PR by pre-commit.ci."
    ),
    ("https://github.com/jsh9/blank-line-after-blocks", "blank-line-after-blocks"): (
        "Per-file AST blank-line mutator lacking a read-only --check mode; enforced by pre-commit.ci."
    ),
    (
        "https://github.com/jsh9/markdown-heading-numbering",
        "markdown-heading-numbering",
    ): ("Per-file Markdown heading mutator enforced on every PR by pre-commit.ci."),
    ("https://github.com/jsh9/markdown-toc-creator", "markdown-toc-creator"): (
        "Per-file Markdown TOC mutator lacking a read-only --check flag; enforced by pre-commit.ci."
    ),
    ("https://github.com/scop/pre-commit-shfmt", "shfmt"): (
        "GitHub-release binary hook tag (v3.14.1-1) not published on PyPI; enforced by pre-commit.ci."
    ),
    ("https://github.com/AleksaC/hadolint-py", "hadolint"): (
        "GitHub-release binary hook tag (v2.15.1) not published on PyPI; enforced by pre-commit.ci."
    ),
    ("https://github.com/rhysd/actionlint", "actionlint"): (
        "Go toolchain hook (language: golang, non-PyPI); enforced on every PR by pre-commit.ci."
    ),
    ("https://github.com/Yelp/detect-secrets", "detect-secrets"): (
        "Staged-file hook without a committed .secrets.baseline; enforced by pre-commit.ci and GitGuardian."
    ),
    (_PYGREP_HOOKS_REPO, "python-check-blanket-noqa"): (
        "Pygrep regex check; also enforced with AST precision by Suppression Audit and Ruff."
    ),
    (_PYGREP_HOOKS_REPO, "python-check-blanket-type-ignore"): (
        "Pygrep regex check; also enforced with AST precision by Suppression Audit."
    ),
    (_PYGREP_HOOKS_REPO, "python-check-mock-methods"): (
        "Pygrep regex check enforced on every PR by pre-commit.ci and ty."
    ),
    (_PYGREP_HOOKS_REPO, "python-no-eval"): (
        "Pygrep regex check; also enforced by Ruff S307 rules and pre-commit.ci."
    ),
    (_PYGREP_HOOKS_REPO, "python-no-log-warn"): ("Pygrep regex check enforced on every PR by pre-commit.ci."),
    (_PYGREP_HOOKS_REPO, "python-use-type-annotations"): (
        "Pygrep regex check enforced on every PR by pre-commit.ci and ty."
    ),
    (_PYGREP_HOOKS_REPO, "text-unicode-replacement-char"): (
        "Pygrep regex check enforced on every PR by pre-commit.ci."
    ),
    (_VALE_REPO, "vale-sync"): (
        "Manual-stage bootstrap helper for gitignored styles; styles cached in .github/workflows/vale.yml."
    ),
    (_VALE_REPO, "vale"): (
        "Requires gitignored .github/styles/Google assets; enforced in CI via .github/workflows/vale.yml."
    ),
    (_VALE_REPO, "vale-commit-msg"): (
        "Interactive commit-msg stage hook; prose/PR titles enforced via .github/workflows/vale.yml "
        "and .github/workflows/pr-title.yml."
    ),
    (
        "https://github.com/compilerla/conventional-pre-commit",
        "conventional-pre-commit",
    ): ("Interactive commit-msg stage hook; PR titles enforced in CI via .github/workflows/pr-title.yml."),
    ("local", "check-public-identity-hygiene"): (
        "Public identity and personal home-path hygiene check enforced on every PR by pre-commit.ci."
    ),
}
QUALITY_ONLY_STEPS: dict[str, str] = {
    "Cargo Fetch Dependencies": (
        "Populates all target crates from Cargo.lock into the local Cargo cache so offline cargo-deny "
        "succeeds on cold CI runners."
    ),
    "Cargo Deny Policy": (
        "Offline license, ban, and registry source check requiring external cargo-deny binary; "
        "runs in verify_quality.py and CI quality-gate."
    ),
    "Cargo Machete Dependencies": (
        "Crate-wide unused Cargo dependency scan requiring external cargo-machete binary; "
        "runs in verify_quality.py and CI quality-gate."
    ),
    "Cargo Package Manifest": (
        "Read-only Cargo package file-list and manifest completeness check verified in verify_quality.py."
    ),
    "Cargo Test": (
        "Full Rust unit and proptest suite is too slow for per-commit git hooks; "
        "runs in verify_quality.py and .github/workflows/ci.yml."
    ),
    "Cargo Test (Optional Features)": (
        "Rust unit and proptest suite with non-default classifier features enabled; "
        "runs in verify_quality.py and tools/rust_coverage.py."
    ),
    "Pytest & Coverage": (
        "Full test suite with 100% branch coverage is too slow for per-commit git hooks; "
        "runs in verify_quality.py and .github/workflows/ci.yml."
    ),
    "Radon Cyclomatic Complexity": (
        "Diagnostic per-function complexity summary paired with Xenon grade assertions in verify_quality.py."
    ),
    "Codecov Component Sync": (
        "Whole-repository Python and Rust module partition check for .github/codecov.yml "
        "verified in verify_quality.py."
    ),
    "CLI & Markdown Docs SoT Sync": (
        "Whole-repository CLI help and README Source-of-Truth check verified in verify_quality.py."
    ),
}
