"""End-to-end Epic #785 invariants: security boundaries, coverage governance, and supply chain."""

from __future__ import annotations

import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml
from tools.rust_coverage import DEFAULT_MIN_LINES
from typer.testing import CliRunner

from findfmt.cli._config_trust import (
    NO_DOWNGRADE_PROJECT_CONFIG_KEYS,
    RESTRICTED_PROJECT_CONFIG_KEYS,
    filter_untrusted_project_config,
)
from findfmt.cli.main import app
from tests.unit.conftest import REPO_ROOT


def test_epic_785_coverage_governance_invariants() -> None:
    """Enforce 100% branch coverage across findfmt and all tools/ plus 100% Rust LCOV (#785, #787)."""
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        pyproject = tomllib.load(f)

    cov_cfg = pyproject["tool"]["coverage"]
    assert cov_cfg["run"]["source"] == ["findfmt", "tools"]
    assert cov_cfg["run"]["branch"] is True
    assert cov_cfg["report"]["fail_under"] == 100
    addopts = str(pyproject["tool"]["pytest"]["ini_options"]["addopts"])
    assert "--cov=findfmt" in addopts
    assert "--cov=tools" in addopts
    assert "--cov-fail-under=100" in addopts
    assert DEFAULT_MIN_LINES == 100.0


def test_epic_785_rust_crate_forbids_unsafe_code() -> None:
    """Verify findfmt_rs/src/ enforces #![forbid(unsafe_code)] with zero unsafe blocks (#785, #786)."""
    lib_rs = (REPO_ROOT / "findfmt_rs" / "src" / "lib.rs").read_text(encoding="utf-8")
    assert "#![forbid(unsafe_code)]" in lib_rs
    unsafe_block_re = re.compile(r"\bunsafe\s*\{|allow\s*\(\s*unsafe_code\s*\)")
    offenders = [
        p.relative_to(REPO_ROOT).as_posix()
        for p in sorted((REPO_ROOT / "findfmt_rs" / "src").rglob("*.rs"))
        if unsafe_block_re.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == [], f"Unexpected unsafe Rust code in findfmt_rs/src: {offenders}"


def test_epic_785_repo_local_config_trust_boundary(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Auto-discovered project configs strip restricted keys and security downgrades (#785, #924)."""
    expected_restricted = {
        "allow_outside_root",
        "follow_symlinks",
        "literal",
        "gitignore_file",
        "ignore_files",
        "html",
        "hyperlink_schema",
        "hyperlink_authority",
    }
    assert expected_restricted.issubset(RESTRICTED_PROJECT_CONFIG_KEYS)
    assert {"csv_safe", "one_file_system"}.issubset(NO_DOWNGRADE_PROJECT_CONFIG_KEYS)
    raw = {
        "hidden": True,
        "follow_symlinks": True,
        "allow_outside_root": True,
        "csv_safe": False,
        "one_file_system": False,
    }
    safe_raw, safe_converted = filter_untrusted_project_config(
        raw,
        dict(raw),
        tmp_path / ".findfmt.toml",
    )
    assert safe_raw == {"hidden": True}
    assert safe_converted == {"hidden": True}
    err = capsys.readouterr().err
    assert "Ignoring restricted configuration key" in err


def _assert_format_structure(fmt: str, out: str) -> None:
    """Assert format-specific injection neutralization and structural validity."""
    if fmt == "csv":
        assert "'=cmd" in out
    elif fmt == "html":
        assert "<script>" not in out
        assert "Content-Security-Policy" in out
    elif fmt == "xml":
        assert ET.fromstring(out).tag == "tree"
    elif fmt == "json":
        parsed = json.loads(out)
        assert isinstance(parsed, list)
        assert len(parsed) == 1
    elif fmt == "jsonl":
        lines = [line for line in out.splitlines() if line.strip()]
        assert len(lines) == 1
        assert isinstance(json.loads(lines[0]), dict)
    elif fmt == "yaml":
        parsed_yaml = yaml.safe_load(out)
        assert isinstance(parsed_yaml, list)
        assert len(parsed_yaml) == 1
    elif fmt == "rst":
        assert r"include\:\: secret.txt" in out
        rst_directive = CliRunner().invoke(
            app,
            ["--no-config", "--from-file", "-", "--offline", "--format", "rst"],
            input=".. include:: secret.txt\n",
        )
        assert rst_directive.exit_code == 0
        assert r"| \.. include\:\: secret.txt |" in rst_directive.stdout


@pytest.mark.parametrize(
    "fmt",
    [
        "text",
        "table",
        "tree",
        "csv",
        "csv-table",
        "markdown",
        "rst",
        "html",
        "xml",
        "json",
        "jsonl",
        "yaml",
    ],
)
def test_epic_785_end_to_end_cli_sanitization_all_formats(fmt: str) -> None:
    """Hostile filenames remain sanitized and structurally valid across all CLI formats (#785, #923)."""
    hostile_name = "=cmd|\x1b[31m\u202e.. include:: secret.txt <script>&.py"
    extra_args = {"text": ["-q"], "csv": ["--csv-safe"]}.get(fmt, [])
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["--no-config", "--from-file", "-", "--offline", "--format", fmt, *extra_args],
        input=f"{hostile_name}\n",
    )
    assert result.exit_code == 0, f"format={fmt} stderr={result.stderr!r}"
    out = result.stdout
    if fmt in {"text", "table", "tree", "csv-table", "markdown", "rst", "html"}:
        assert "secret.txt" in out
        assert "\x1b" not in out
        assert "\u202e" not in out
    elif fmt in {"xml", "json", "jsonl", "yaml"}:
        assert "\x1b" not in out

    _assert_format_structure(fmt, out)


def test_epic_785_supply_chain_and_tooling_posture() -> None:
    """Verify cargo-deny unmaintained policy, hatch-vcs floor, and tools Ruff security rules (#785, #926)."""
    with (REPO_ROOT / "findfmt_rs" / "deny.toml").open("rb") as f:
        deny_cfg = tomllib.load(f)

    assert deny_cfg["advisories"]["yanked"] == "deny"
    assert deny_cfg["advisories"]["unmaintained"] == "all"
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        pyproject = tomllib.load(f)

    build_reqs = pyproject["build-system"]["requires"]
    hatch_vcs_match = next(
        (m for req in build_reqs if (m := re.fullmatch(r"hatch-vcs>=(\d+(?:\.\d+)*)", req.strip()))),
        None,
    )
    assert hatch_vcs_match is not None, f"hatch-vcs lower bound missing from {build_reqs}"
    hatch_vcs_ver = tuple(int(part) for part in hatch_vcs_match.group(1).split("."))
    assert hatch_vcs_ver >= (0, 5)
    tools_ignores = set(
        pyproject["tool"]["ruff"]["lint"]["per-file-ignores"]["tools/**/*"],
    )
    for high_signal_rule in ("S108", "S301", "S310", "S501", "S506", "S602"):
        suppressors = [sel for sel in tools_ignores if sel == "ALL" or high_signal_rule.startswith(sel)]
        assert not suppressors, f"tools/**/* suppresses protected rule {high_signal_rule}: {suppressors}"
