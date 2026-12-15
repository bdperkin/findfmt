"""Non-uvx Cargo and JSON-schema quality step groups for tools/quality_steps.py."""

from __future__ import annotations

from tools.quality_targets import (
    CARGO_MANIFEST,
    ISSUE_FORM_FILES,
    WORKFLOW_FILES,
)

CARGO_QUALITY_STEPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Cargo Formatter", ("cargo", "fmt", "--manifest-path", CARGO_MANIFEST, "--check")),
    ("Cargo Check", ("cargo", "check", "--manifest-path", CARGO_MANIFEST, "--locked")),
    (
        "Cargo Clippy (Extension)",
        (
            "cargo",
            "clippy",
            "--manifest-path",
            CARGO_MANIFEST,
            "--locked",
            "--lib",
            "--",
            "-D",
            "warnings",
        ),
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
        (
            "cargo",
            "package",
            "--list",
            "--manifest-path",
            CARGO_MANIFEST,
            "--allow-dirty",
        ),
    ),
    (
        "Cargo Test",
        (
            "cargo",
            "test",
            "--manifest-path",
            CARGO_MANIFEST,
            "--locked",
            "--no-default-features",
        ),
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
)

SCHEMA_QUALITY_STEPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Validate Codecov Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.codecov",
            ".github/codecov.yml",
        ),
    ),
    (
        "Validate Dependabot Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.dependabot",
            ".github/dependabot.yml",
        ),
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
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.github-issue-forms",
            *ISSUE_FORM_FILES,
        ),
    ),
    (
        "Validate GitHub Workflows Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.github-workflows",
            *WORKFLOW_FILES,
        ),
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
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.mergify",
            ".github/mergify.yml",
        ),
    ),
    (
        "Validate ReadTheDocs Schema",
        (
            "uv",
            "run",
            "check-jsonschema",
            "--builtin-schema",
            "vendor.readthedocs",
            ".readthedocs.yaml",
        ),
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
)

__all__ = ["CARGO_QUALITY_STEPS", "SCHEMA_QUALITY_STEPS"]
