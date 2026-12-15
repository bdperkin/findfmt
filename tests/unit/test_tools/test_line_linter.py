"""Unit and integration tests for tools/line_linter.py."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

from tools.line_linter import (
    DEFAULT_FALLBACK_THRESHOLD,
    DEFAULT_FILE_LINE_FALLBACK,
    DEFAULT_FILE_LINE_LIMITS,
    DEFAULT_LIMITS,
    LinterConfig,
    Threshold,
    check_file,
    determine_format,
    discover_files,
    load_config,
    main,
    resolve_file_line_threshold,
    resolve_threshold,
    run_linter,
)


def test_determine_format_various_types(tmp_path: Path) -> None:
    """Test determine_format across various file formats and extensions."""
    test_cases = [
        ("test.py", "python"),
        ("lib.rs", "rust"),
        ("test.md", "markdown"),
        ("test.yaml", "yaml"),
        ("test.json", "json"),
        ("test.sh", "shell"),
        ("test.ts", "typescript"),
        ("test.js", "javascript"),
        ("test.html", "html"),
        ("test.css", "css"),
        ("test.sql", "sql"),
        ("Dockerfile", "dockerfile"),
        ("config.toml", "config"),
        ("unknown.xyz", "default"),
    ]
    for filename, expected_fmt in test_cases:
        f = tmp_path / filename
        f.write_text("sample content\n", encoding="utf-8")
        assert determine_format(f) == expected_fmt


def test_resolve_threshold_overrides_and_defaults() -> None:
    """Test threshold resolution from defaults, overrides, and fallbacks."""
    overrides = {
        "python": Threshold(warning=200, error=400),
        "default": Threshold(warning=100, error=200),
    }
    # Format override match
    assert resolve_threshold("python", overrides) == Threshold(warning=200, error=400)
    # Default limits match
    assert resolve_threshold("yaml", overrides) == DEFAULT_LIMITS["yaml"]
    # Unknown format falls back to "default" override
    assert resolve_threshold("custom", overrides) == Threshold(warning=100, error=200)
    # Empty overrides fall back to DEFAULT_FALLBACK_THRESHOLD for unknown formats
    assert resolve_threshold("custom", {}) == DEFAULT_FALLBACK_THRESHOLD
    assert DEFAULT_FALLBACK_THRESHOLD.warning == 110
    for threshold in DEFAULT_LIMITS.values():
        assert threshold.warning == 110

    file_overrides = {
        "python": Threshold(warning=250, error=450),
        "default": Threshold(warning=200, error=350),
    }
    assert resolve_file_line_threshold("python", file_overrides) == Threshold(250, 450)
    assert resolve_file_line_threshold("markdown", file_overrides) == DEFAULT_FILE_LINE_LIMITS["markdown"]
    assert resolve_file_line_threshold("custom", file_overrides) == Threshold(200, 350)
    assert resolve_file_line_threshold("custom", {}) == DEFAULT_FILE_LINE_FALLBACK


def test_load_config_missing_and_corrupt_files(tmp_path: Path) -> None:
    """Test load_config when configuration file is missing or invalid TOML."""
    missing_path = tmp_path / "nonexistent.toml"
    config = load_config(missing_path)
    assert config.include == ("**/*",)
    assert config.overrides == {}
    corrupt_path = tmp_path / "corrupt.toml"
    corrupt_path.write_text("invalid = [toml content", encoding="utf-8")
    config_corrupt = load_config(corrupt_path)
    assert config_corrupt.include == ("**/*",)
    assert config_corrupt.overrides == {}


def test_load_config_valid(tmp_path: Path) -> None:
    """Test load_config successfully parsing include, exclude, and overrides."""
    config_file = tmp_path / "pyproject.toml"
    config_file.write_text(
        """
[tool.line-linter]
include = ["src/**/*.py", "*.md"]
exclude = ["build/**"]

[tool.line-linter.overrides]
python = { warning = 110, error = 150 }
yaml = { warning = 110, error = 150 }
invalid = "not-a-dict"

[tool.line-linter.file_line_overrides]
python = { warning = 250, error = 450 }
""",
        encoding="utf-8",
    )
    config = load_config(config_file)
    assert config.include == ("src/**/*.py", "*.md")
    assert config.exclude == ("build/**",)
    assert config.overrides["python"] == Threshold(warning=110, error=150)
    assert config.overrides["yaml"] == Threshold(warning=110, error=150)
    assert config.file_line_overrides["python"] == Threshold(warning=250, error=450)
    assert "invalid" not in config.overrides


def test_check_file_nonexistent_and_binary(tmp_path: Path) -> None:
    """Test check_file returns empty violations for missing or binary files."""
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    assert check_file(tmp_path / "missing.txt", config) == []
    binary_file = tmp_path / "binary.bin"
    binary_file.write_bytes(b"\x00\x01\x02\x03\xff" * 200)
    assert check_file(binary_file, config) == []


def test_check_file_warnings_and_errors(tmp_path: Path) -> None:
    """Test check_file detects warning and error violations correctly."""
    py_file = tmp_path / "test.py"
    # Line 1: 50 chars (clean)
    # Line 2: 130 chars (warning for python: > 110, <= 150)
    # Line 3: 200 chars (error for python: > 150)
    content = "\n".join(
        [
            "#" * 50,
            "#" * 130,
            "#" * 200,
        ],
    )
    py_file.write_text(content, encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    violations = check_file(py_file, config)
    assert len(violations) == 2
    warn_violation = violations[0]
    assert not warn_violation.is_error
    assert warn_violation.line_number == 2
    assert warn_violation.length == 130
    assert warn_violation.threshold == 110
    err_violation = violations[1]
    assert err_violation.is_error
    assert err_violation.line_number == 3
    assert err_violation.length == 200
    assert err_violation.threshold == 150


def test_check_file_os_error_handling(tmp_path: Path) -> None:
    """Test check_file handles OSError during file read gracefully."""
    py_file = tmp_path / "error.py"
    py_file.write_text("content\n", encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    with patch.object(Path, "open", side_effect=OSError("Read error")):
        assert check_file(py_file, config) == []


def test_discover_files_include_and_exclude(tmp_path: Path) -> None:
    """Test discover_files respects include and exclude glob patterns."""
    (tmp_path / "src").mkdir()
    (tmp_path / "dist").mkdir()
    f1 = tmp_path / "src" / "a.py"
    f2 = tmp_path / "dist" / "b.py"
    f3 = tmp_path / "notes.txt"
    f1.write_text("print(1)\n", encoding="utf-8")
    f2.write_text("print(2)\n", encoding="utf-8")
    f3.write_text("notes\n", encoding="utf-8")
    config = LinterConfig(
        include=("src/**/*.py", "dist/**/*.py"),
        exclude=("dist/**",),
        overrides={},
    )
    discovered = discover_files(tmp_path, config)
    assert discovered == [f1]


def test_run_linter_clean(tmp_path: Path) -> None:
    """Test run_linter returns exit code 0 when no violations exist."""
    py_file = tmp_path / "clean.py"
    py_file.write_text("print('hello')\n", encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        exit_code = run_linter([py_file], config, tmp_path)

    assert exit_code == 0
    assert stderr.getvalue() == ""


def test_run_linter_warnings_only(tmp_path: Path) -> None:
    """Test run_linter returns exit code 0 and logs notices when only warnings exist."""
    py_file = tmp_path / "warn.py"
    py_file.write_text("#" * 130 + "\n", encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        exit_code = run_linter([py_file], config, tmp_path)

    assert exit_code == 0
    output = stderr.getvalue()
    assert "WARNING: Line length 130 exceeds warning limit (110)" in output
    assert "Line length check found 0 error(s) and 1 warning(s)." in output


def test_run_linter_errors(tmp_path: Path) -> None:
    """Test run_linter returns exit code 1 when error violations exist."""
    py_file = tmp_path / "err.py"
    py_file.write_text("#" * 200 + "\n", encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        exit_code = run_linter([py_file], config, tmp_path)

    assert exit_code == 1
    output = stderr.getvalue()
    assert "ERROR: Line length 200 exceeds error limit (150)" in output
    assert "Line length check found 1 error(s) and 0 warning(s)." in output


def test_run_linter_filtering_positional_files(tmp_path: Path) -> None:
    """Test run_linter filters positional files by include and exclude rules."""
    included_file = tmp_path / "test.py"
    excluded_file = tmp_path / "excluded.py"
    ignored_include = tmp_path / "extra.txt"
    included_file.write_text("print(1)\n", encoding="utf-8")
    excluded_file.write_text("print(2)\n", encoding="utf-8")
    ignored_include.write_text("text\n", encoding="utf-8")
    config = LinterConfig(
        include=("*.py",),
        exclude=("excluded.py",),
        overrides={},
    )
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        exit_code = run_linter(
            [included_file, excluded_file, ignored_include],
            config,
            tmp_path,
        )

    assert exit_code == 0


def test_main_cli_execution(tmp_path: Path) -> None:
    """Test main function CLI invocation with explicit config and files."""
    config_file = tmp_path / "pyproject.toml"
    config_file.write_text("[tool.line-linter]\n", encoding="utf-8")
    test_file = tmp_path / "main_test.py"
    test_file.write_text("print('test')\n", encoding="utf-8")
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        exit_code = main(["--config", str(config_file), str(test_file)])

    assert exit_code == 0


def test_file_line_count_warning_and_error(tmp_path: Path) -> None:
    """Test total file line count enforcement for warning and error limits."""
    warn_file = tmp_path / "warn_lines.py"
    warn_file.write_text("x = 1\n" * 350, encoding="utf-8")
    config = LinterConfig(include=("**/*",), exclude=(), overrides={})
    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        assert run_linter([warn_file], config, tmp_path) == 0

    assert "WARNING: File line count 350 exceeds warning limit (300)" in stderr.getvalue()
    err_file = tmp_path / "err_lines.py"
    err_file.write_text("x = 1\n" * 550, encoding="utf-8")
    stderr_err = io.StringIO()
    with patch("sys.stderr", stderr_err):
        assert run_linter([err_file], config, tmp_path) == 1

    assert "ERROR: File line count 550 exceeds error limit (500)" in stderr_err.getvalue()
    rs_err_file = tmp_path / "oversized.rs"
    rs_err_file.write_text(
        "//" + ("x" * 160) + "\n" + ("pub fn item() {}\n" * 500),
        encoding="utf-8",
    )
    stderr_rs = io.StringIO()
    with patch("sys.stderr", stderr_rs):
        assert run_linter([rs_err_file], config, tmp_path) == 1

    rs_out = stderr_rs.getvalue()
    assert "ERROR: Line length 162 exceeds error limit (150) for rust" in rs_out
    assert "ERROR: File line count 501 exceeds error limit (500) for rust" in rs_out


def test_file_line_exclude_exempts_line_count_but_enforces_line_length(
    tmp_path: Path,
) -> None:
    """Files listed in file_line_exclude skip total line limits but still fail long lines."""
    cfg_path = tmp_path / "pyproject.toml"
    cfg_path.write_text(
        '[tool.line-linter]\nfile_line_exclude = [".pre-commit-config.yaml"]\n',
        encoding="utf-8",
    )
    config = load_config(cfg_path)
    assert config.file_line_exclude == (".pre-commit-config.yaml",)
    pc_file = tmp_path / ".pre-commit-config.yaml"
    pc_file.write_text("key: value\n" * 650, encoding="utf-8")
    assert check_file(pc_file, config, root=tmp_path) == []
    pc_file.write_text(
        "key: " + ("x" * 160) + "\n" + ("key: value\n" * 650),
        encoding="utf-8",
    )
    violations = check_file(pc_file, config, root=tmp_path)
    assert len(violations) == 1
    assert violations[0].violation_type == "line_length"
    assert violations[0].is_error is True
