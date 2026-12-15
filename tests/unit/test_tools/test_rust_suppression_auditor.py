"""Unit tests for Rust suppression and `unsafe` auditing (#594)."""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from tools.rust_suppression_scanner import (
    RustSuppressionCandidate,
    mask_rust_source,
    scan_rust_suppressions,
    word_count_justification,
)
from tools.suppression_auditor import (
    AllowedSuppression,
    AuditorConfig,
    app,
    audit_file,
    discover_files,
)
from typer.testing import CliRunner

from tests.unit.conftest import REPO_ROOT

runner = CliRunner()


def test_rust_attributes_and_unsafe_require_justifications() -> None:
    """Verify bare `#[allow]`, `#![allow]`, `#[expect]`, and `unsafe` are flagged until justified."""
    bare_src = (
        "#![allow(dead_code)]\n"
        "#[expect(unused_variables)]\n"
        "fn demo(ptr: *const u8) -> u8 {\n"
        "    // SAFETY:\n"
        "    // pointer\n"
        "    unsafe { *ptr }\n"
        "}\n"
    )
    bare_hits = scan_rust_suppressions(bare_src)
    assert [(c.line, c.justified) for c in bare_hits] == [
        (1, False),
        (2, False),
        (6, False),
    ]
    justified_src = (
        '#![allow(dead_code, reason = "Crate-level scaffolding helper")]\n'
        '#[expect(unused_variables, reason = r#"Reserved parameter for trait parity"#)]\n'
        "#[allow(clippy::too_many_arguments)] // Mirrors Python keyword signature\n"
        "fn demo(ptr: *const u8) -> u8 {\n"
        "    // SAFETY:\n"
        "    // non-null aligned\n"
        "    unsafe { *ptr }\n"
        "}\n"
    )
    justified_hits = scan_rust_suppressions(justified_src)
    assert len(justified_hits) == 4
    assert all(c.justified for c in justified_hits)


def test_rust_scanner_ignores_strings_raw_idents_macros_lifetimes_and_comments() -> None:
    """Verify comments, literals, `r#unsafe`, `stringify!(allow(...))`, and lifetimes cause zero hits."""
    tricky_src = (
        "//! Inner doc comment mentioning #[allow(dead_code)] and unsafe {}\n"
        "/// Outer doc comment mentioning #[expect(unused)] and unsafe fn f() {}\n"
        "/** Block doc comment #[allow(unused)] unsafe {} */\n"
        "/*! Inner block doc #[allow(unused)] unsafe {} */\n"
        "#![forbid(unsafe_code)]\n"
        "#[doc = stringify!(allow(dead_code))]\n"
        "pub fn r#unsafe<'py>(r#type: &'py str, b: u8, c: u8) -> &'py str {\n"
        '    let _s = "#[allow(dead_code)] \\" unsafe { }";\n'
        '    let _bs = b"#[expect(unused)] unsafe {}";\n'
        '    let _cs = c"#[allow(unused)] unsafe {}";\n'
        '    let _rs = r#"#[allow(dead_code)] unsafe {}"#;\n'
        '    let _brs = br"#[expect(dead_code)] unsafe {}";\n'
        '    let _crs = cr#"#[allow(dead_code)] unsafe {}"#;\n'
        "    let _ch = 'x';\n"
        "    let _ech = '\\'';\n"
        "    let _bslash = '\\\\';\n"
        "    let _bch = b'\\n';\n"
        '    let _not_raw = foo_r"not_raw";\n'
        '    let _not_byte = ab"not_byte";\n'
        "    // Regular comment mentioning #[allow(dead_code)] and unsafe {}\n"
        "    //// Four-slash comment banner\n"
        "    /**/\n"
        "    /*** Three-star block comment */\n"
        "    /* Nested /* #[allow(dead_code)] */ unsafe {} */\n"
        "    let _ = (b, c);\n"
        "    r#type\n"
        "}"
    )
    assert scan_rust_suppressions(tricky_src) == []


def test_cfg_attr_split_and_reason_decoding_edge_cases() -> None:
    """Verify `cfg_attr` evaluates each nested lint attribute independently and decodes escapes."""
    cfg_src = (
        '#[cfg_attr(all(), allow(dead_code, reason/**/ = "Compatibility shim"), expect(unused_variables))]\n'
        '#[allow(dead_code, reason = "\\n \\t")]\n'
        '#[allow(dead_code, reason = "escaped \\\n  second_word\\\\")]\n'
        '#[allow(dead_code, reason = // comment\n  /* block */ r#"two words"#)]\n'
        "#[allow(dead_code, reason = NON_STRING_CONST)]\n"
        "#[allow(dead_code, reason = )]\n"
        "#[allow(dead_code) trailing]\n"
        "#[cfg_attr(all(), allow(dead_code)) trailing]\n"
        "#[allow(,)]\n"
        "#[allow(dead_code,)]\n"
        "pub fn items() {}\n"
    )
    hits = scan_rust_suppressions(cfg_src)
    by_line_and_dir = {(h.line, h.directive): (h.justified, h.lints) for h in hits}
    assert by_line_and_dir[(1, 'allow(dead_code, reason/**/ = "Compatibility shim")')] == (
        True,
        ("dead_code",),
    )
    assert by_line_and_dir[(1, "expect(unused_variables)")] == (
        False,
        ("unused_variables",),
    )
    assert by_line_and_dir[(2, '#[allow(dead_code, reason = "\\n \\t")]')] == (
        False,
        ("dead_code",),
    )
    assert by_line_and_dir[
        (
            3,
            '#[allow(dead_code, reason = "escaped \\\n second_word\\\\")]'.replace(
                "\n",
                "",
            ),
        )
    ][0]
    assert by_line_and_dir[(4 + 1, '#[allow(dead_code, reason = // comment /* block */ r#"two words"#)]')][0]
    assert not by_line_and_dir[(7, "#[allow(dead_code, reason = NON_STRING_CONST)]")][0]
    assert not by_line_and_dir[(8, "#[allow(dead_code, reason = )]")][0]
    assert by_line_and_dir[(11, "#[allow(,)]")] == (False, ())
    assert by_line_and_dir[(12, "#[allow(dead_code,)]")] == (False, ("dead_code",))


def test_rust_lexer_edge_cases_unterminated_tokens_and_nested_brackets() -> None:
    """Exercise EOF, U+2028 line alignment, unterminated tokens, and nested square brackets."""
    masked_eof_comment, comments_eof = mask_rust_source("let x = 1; //")
    assert comments_eof == {}
    assert masked_eof_comment.endswith("  ")
    _, block_comments = mask_rust_source("/* outer /* inner\nstill open")
    assert block_comments == {1: ["outer /* inner"], 2: ["still open"]}
    assert scan_rust_suppressions('let s = "unterminated #[allow(dead_code)]') == []
    assert scan_rust_suppressions('let s = r#"unterminated unsafe {}') == []
    assert scan_rust_suppressions("let c = '\\unterminated\n#[allow(dead_code)]") == [
        RustSuppressionCandidate(
            line=2,
            directive="#[allow(dead_code)]",
            justified=False,
            lints=("dead_code",),
        ),
    ]
    assert scan_rust_suppressions("let c = '\\") == []
    assert scan_rust_suppressions("let x = 'a") == []
    assert scan_rust_suppressions("b") == []
    # Literal U+2028 on line 1 must not shift line-2 comment lookup
    u2028_src = 'let s = "\u2028"; // two words\nunsafe { }\n'
    assert scan_rust_suppressions(u2028_src) == [
        RustSuppressionCandidate(line=2, directive="unsafe", justified=False),
    ]
    nested_attr = (
        '#[cfg_attr(all(), allow(dead_code)), custom = ["x"]] /* valid inline block reason */\n#[allow(unused'
    )
    assert scan_rust_suppressions(nested_attr) == [
        RustSuppressionCandidate(
            line=1,
            directive="allow(dead_code)",
            justified=True,
            lints=("dead_code",),
        ),
    ]
    assert word_count_justification("SAFETY:   ") == 0
    assert word_count_justification("SAFETY: valid aligned pointer") == 3


def test_audit_file_cli_per_lint_allowlist_and_utf8_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CLI isolation, per-lint allowlist matching, invalid UTF-8 handling, and fresh subprocess."""
    monkeypatch.chdir(tmp_path)
    rs_dir = tmp_path / "findfmt_rs" / "src"
    rs_dir.mkdir(parents=True)
    bad_rs = rs_dir / "bad.rs"
    bad_rs.write_text(
        'const S: &str = "\u2028";\n#[allow(dead_code, unused_variables)]\n',
        encoding="utf-8",
    )
    result_fail = runner.invoke(app, [str(bad_rs)])
    assert result_fail.exit_code == 1
    assert "#[allow(dead_code, unused_variables)]" in result_fail.output
    # Partial allowlist (only dead_code) still reports multi-lint attribute; both lints + unsafe pass.
    partial_cfg = AuditorConfig(
        allowed=(AllowedSuppression(file="findfmt_rs/src/bad.rs", line=2, code="dead_code"),),
    )
    _, partial_violations = audit_file(bad_rs, partial_cfg, tmp_path)
    assert len(partial_violations) == 1
    full_cfg = AuditorConfig(
        allowed=(
            AllowedSuppression(file="findfmt_rs/src/bad.rs", line=2, code="dead_code"),
            AllowedSuppression(
                file="findfmt_rs/src/bad.rs",
                line=2,
                code="unused_variables",
            ),
            AllowedSuppression(
                file="findfmt_rs/src/unsafe_ok.rs",
                line=1,
                code="unsafe",
            ),
        ),
    )
    assert audit_file(bad_rs, full_cfg, tmp_path) == (1, [])
    unsafe_rs = rs_dir / "unsafe_ok.rs"
    unsafe_rs.write_text("fn f() { unsafe {} }\n", encoding="utf-8")
    assert audit_file(unsafe_rs, full_cfg, tmp_path) == (1, [])
    # Invalid UTF-8 file reports controlled violation without traceback
    bad_utf8 = rs_dir / "corrupt.rs"
    bad_utf8.write_bytes(b"\xff\xfe\xfd")
    assert runner.invoke(app, [str(bad_utf8)]).exit_code == 1
    # Out-of-bounds line fallback in _audit_rust_content
    fake_cand = [RustSuppressionCandidate(line=99, directive="unsafe", justified=False)]
    with patch(
        "tools.suppression_auditor.scan_rust_suppressions",
        return_value=fake_cand,
    ):
        _, violations_oob = audit_file(unsafe_rs, AuditorConfig(), tmp_path)

    assert violations_oob[0].content == "unsafe"
    # Directory discovery + standalone script execution in both runpy and fresh subprocess
    ok_rs = rs_dir / "ok.rs"
    ok_rs.write_text(
        '#[allow(dead_code, reason = "Valid justification")]\npub fn ok() {}\n',
        encoding="utf-8",
    )
    disc_cfg = AuditorConfig(
        include=("findfmt_rs/**/*.rs",),
        ignore_paths=("**/corrupt.rs", "**/bad.rs", "**/unsafe_ok.rs"),
    )
    assert discover_files([tmp_path], disc_cfg, tmp_path) == [ok_rs]
    assert discover_files(None, disc_cfg, tmp_path) == [ok_rs]
    script_path = REPO_ROOT / "tools" / "suppression_auditor.py"
    trimmed_path = [entry for entry in sys.path if Path(entry or ".").resolve() != REPO_ROOT.resolve()]
    with (
        patch.object(sys, "path", trimmed_path),
        patch.object(sys, "argv", [str(script_path), str(ok_rs)]),
        pytest.raises(SystemExit) as exc_info,
    ):
        runpy.run_path(str(script_path), run_name="__main__")

    assert exc_info.value.code == 0
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run(
        [sys.executable, str(script_path), str(ok_rs)],
        cwd=tmp_path,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Successfully audited 1 suppression(s)" in proc.stdout


def test_repository_rust_governance_in_pyproject_and_pre_commit() -> None:
    """Verify pyproject.toml and .pre-commit-config.yaml govern `findfmt_rs/**/*.rs` (#594)."""
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        pyproject = tomllib.load(f)

    line_cfg = pyproject["tool"]["line-linter"]
    assert "findfmt_rs/**/*.rs" in line_cfg["include"]
    assert line_cfg["overrides"]["rust"] == {"warning": 110, "error": 150}
    assert line_cfg["file_line_overrides"]["rust"] == {"warning": 300, "error": 500}
    auditor_cfg = pyproject["tool"]["suppression-auditor"]
    assert auditor_cfg["strict"] is True
    assert "findfmt_rs/**/*.rs" in auditor_cfg["include"]
    assert "findfmt_rs/target/**" in auditor_cfg["ignore_paths"]
    pre_commit = yaml.safe_load(
        (REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    local_hooks = {
        h["id"]: h for repo in pre_commit["repos"] if repo["repo"] == "local" for h in repo["hooks"]
    }
    assert local_hooks["suppression-audit"]["types_or"] == ["python", "rust"]
    assert "types" not in local_hooks["suppression-audit"]
