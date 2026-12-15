"""Unit tests for --ignore-type / --ignore-file CLI options and config keys (#445)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.cli.config import build_traversal_config
from findfmt.cli.config_schema import (
    ACCEPTED_CONFIG_KEYS,
    CANONICAL_CONFIG_KEYS,
    validate_and_convert_config,
)
from findfmt.cli.config_template import _format_toml_value, generate_reference_config
from findfmt.cli.env_config import load_env_config, merge_raw_config
from findfmt.cli.help import get_help_all
from findfmt.formatters import OutputFormat
from findfmt.ignore_registry import clear_ignore_sources, register_ignore_source
from findfmt.ignore_sources import IgnoreDialect, IgnoreSource


def _clean_env() -> dict[str, str]:
    """Return an isolated environment with no FINDFMT_* overrides."""
    return {}


def test_schema_contains_ignore_keys() -> None:
    """Canonical and accepted schema sets expose plural keys and singular aliases."""
    assert "ignore_types" in CANONICAL_CONFIG_KEYS
    assert "ignore_files" in CANONICAL_CONFIG_KEYS
    assert {
        "ignore_types",
        "ignore_type",
        "ignore_files",
        "ignore_file",
    } <= ACCEPTED_CONFIG_KEYS


def test_config_schema_validates_ignore_types_and_files(tmp_path: Path) -> None:
    """TOML config schema validates ignore_types, ignore_files, and aliases."""
    cfg_path = tmp_path / "findfmt.toml"
    converted = validate_and_convert_config(
        {
            "ignore_types": ["gitignore"],
            "ignore_files": ["a.ignore", "b.ignore"],
        },
        cfg_path,
    )
    assert converted["ignore_types"] == ["gitignore"]
    assert converted["ignore_files"] == [Path("a.ignore"), Path("b.ignore")]
    converted_aliases = validate_and_convert_config(
        {
            "ignore_type": "gitignore",
            "ignore_file": "single.ignore",
        },
        cfg_path,
    )
    assert converted_aliases["ignore_types"] == ["gitignore"]
    assert converted_aliases["ignore_files"] == [Path("single.ignore")]
    converted_empty = validate_and_convert_config(
        {"ignore_types": [], "ignore_files": []},
        cfg_path,
    )
    assert converted_empty["ignore_types"] == []
    assert converted_empty["ignore_files"] == []


def test_config_schema_rejects_invalid_and_conflicting_ignore_keys(
    tmp_path: Path,
) -> None:
    """Invalid ignore_types, wrong types, or conflicting aliases exit with code 2."""
    cfg_path = tmp_path / "findfmt.toml"
    with pytest.raises(typer.Exit) as exc_unknown:
        validate_and_convert_config({"ignore_types": ["nonexistent"]}, cfg_path)

    assert exc_unknown.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc_bad_type:
        validate_and_convert_config({"ignore_files": 123}, cfg_path)

    assert exc_bad_type.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc_conflict_types:
        validate_and_convert_config(
            {"ignore_type": "gitignore", "ignore_types": ["gitignore"]},
            cfg_path,
        )

    assert exc_conflict_types.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc_conflict_files:
        validate_and_convert_config(
            {"ignore_file": "a.ignore", "ignore_files": ["b.ignore"]},
            cfg_path,
        )

    assert exc_conflict_files.value.exit_code == 2


def test_env_config_parses_ignore_types_and_files() -> None:
    """FINDFMT_IGNORE_TYPES / FINDFMT_IGNORE_FILES and singular aliases parse cleanly."""
    raw, converted = load_env_config(
        {
            "FINDFMT_IGNORE_TYPES": "gitignore",
            "FINDFMT_IGNORE_FILES": '["a,1.ignore", "b.ignore"]',
        },
    )
    assert raw["ignore_types"] == ["gitignore"]
    assert converted["ignore_types"] == ["gitignore"]
    assert converted["ignore_files"] == [Path("a,1.ignore"), Path("b.ignore")]
    raw_alias, converted_alias = load_env_config(
        {
            "FINDFMT_IGNORE_TYPE": "gitignore",
            "FINDFMT_IGNORE_FILE": "one.ignore,two.ignore",
        },
    )
    assert raw_alias["ignore_type"] == ["gitignore"]
    assert converted_alias["ignore_types"] == ["gitignore"]
    assert converted_alias["ignore_files"] == [Path("one.ignore"), Path("two.ignore")]
    merged = merge_raw_config(
        {"ignore_file": "old.ignore", "ignore_type": "gitignore"},
        {"ignore_files": ["new.ignore"], "ignore_types": ["gitignore"]},
    )
    assert merged == {"ignore_files": ["new.ignore"], "ignore_types": ["gitignore"]}


def test_format_toml_value_quotes_path_lists() -> None:
    """_format_toml_value renders list[Path] elements as valid escaped TOML strings."""
    assert _format_toml_value([Path("a.ignore"), Path("b.ignore")]) == '["a.ignore", "b.ignore"]'
    escaped = _format_toml_value([Path(r"C:\tmp\b.ignore")])
    assert tomllib.loads(f"ignore_files = {escaped}")["ignore_files"] == [
        r"C:\tmp\b.ignore",
    ]


def test_cli_ignore_file_repeatable_and_additive(tmp_path: Path) -> None:
    """Repeatable --ignore-file options combine additively with --gitignore-file and --no-ignore."""
    runner = CliRunner()
    (tmp_path / ".gitignore").write_text("*.gitignored\n", encoding="utf-8")
    extra_a = tmp_path / "extra_a.ignore"
    extra_a.write_text("*.tmp\n", encoding="utf-8")
    extra_b = tmp_path / "extra_b.ignore"
    extra_b.write_text("*.bak\n", encoding="utf-8")
    git_extra = tmp_path / "extra_git.ignore"
    git_extra.write_text("*.log\n", encoding="utf-8")
    for name in ("keep.txt", "drop.tmp", "drop.bak", "drop.log", "kept.gitignored"):
        (tmp_path / name).write_text("data\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "--no-config",
            "--no-ignore",
            "--gitignore-file",
            str(git_extra),
            "--ignore-file",
            str(extra_a),
            "--ignore-file",
            str(extra_b),
            str(tmp_path),
        ],
        env=_clean_env(),
    )
    assert result.exit_code == 0, result.stderr
    assert "keep.txt" in result.stdout
    assert "kept.gitignored" in result.stdout
    assert "drop.tmp" not in result.stdout
    assert "drop.bak" not in result.stdout
    assert "drop.log" not in result.stdout


def test_cli_ignore_file_missing_exits_with_code_2(tmp_path: Path) -> None:
    """Missing --ignore-file path fails fast with exit code 2."""
    runner = CliRunner()
    missing = tmp_path / "does-not-exist.ignore"
    result = runner.invoke(
        app,
        ["--no-config", "--ignore-file", str(missing), str(tmp_path)],
        env=_clean_env(),
    )
    assert result.exit_code == 2
    assert "not found" in result.stderr


def test_cli_ignore_type_builtin_custom_and_invalid(tmp_path: Path) -> None:
    """--ignore-type activates registered IgnoreSource presets and rejects unknown ones."""
    runner = CliRunner()
    (tmp_path / ".gitignore").write_text("*.gitignored\n", encoding="utf-8")
    (tmp_path / ".customignore").write_text("*.secret\n", encoding="utf-8")
    (tmp_path / "keep.txt").write_text("ok\n", encoding="utf-8")
    (tmp_path / "hide.secret").write_text("shh\n", encoding="utf-8")
    (tmp_path / "stay.gitignored").write_text("stay\n", encoding="utf-8")
    custom = IgnoreSource(
        name="custom",
        filename=".customignore",
        dialect=IgnoreDialect.GITIGNORE,
        nested=False,
    )
    register_ignore_source(custom)
    try:
        # --no-ignore disables default .gitignore auto-discovery while --ignore-type custom applies
        res_custom = runner.invoke(
            app,
            ["--no-config", "--no-ignore", "--ignore-type", "custom", str(tmp_path)],
            env=_clean_env(),
        )
        assert res_custom.exit_code == 0, res_custom.stderr
        assert "keep.txt" in res_custom.stdout
        assert "stay.gitignored" in res_custom.stdout
        assert "hide.secret" not in res_custom.stdout
        # Comma-separated and repeatable presets work together
        res_combo = runner.invoke(
            app,
            [
                "--no-config",
                "--no-ignore",
                "--ignore-type",
                "gitignore,custom",
                "--ignore-type",
                "custom",
                str(tmp_path),
            ],
            env=_clean_env(),
        )
        assert res_combo.exit_code == 0, res_combo.stderr
        assert "keep.txt" in res_combo.stdout
        assert "stay.gitignored" not in res_combo.stdout
        assert "hide.secret" not in res_combo.stdout
        # Unknown preset fails with exit code 2
        res_bad = runner.invoke(
            app,
            ["--no-config", "--ignore-type", "not_a_source", str(tmp_path)],
            env=_clean_env(),
        )
        assert res_bad.exit_code == 2
        assert "not_a_source" in res_bad.stderr
    finally:
        clear_ignore_sources()


def test_cli_show_config_and_toml_config_end_to_end(tmp_path: Path) -> None:
    """--show-config reports ignore_types and ignore_files with TOML quoting and provenance."""
    runner = CliRunner()
    ignore_a = tmp_path / "a.ignore"
    ignore_a.write_text("*.drop\n", encoding="utf-8")
    ignore_b = tmp_path / "b.ignore"
    ignore_b.write_text("*.skip\n", encoding="utf-8")
    cfg = tmp_path / ".findfmt.toml"
    cfg.write_text(
        f'ignore_types = ["gitignore"]\nignore_files = ["{ignore_a.as_posix()}"]\n',
        encoding="utf-8",
    )
    res_cfg = runner.invoke(
        app,
        ["--config", str(cfg), "--show-config"],
        env=_clean_env(),
    )
    assert res_cfg.exit_code == 0, res_cfg.stderr
    assert 'ignore_types = ["gitignore"]  # config' in res_cfg.stdout
    assert f'ignore_files = ["{ignore_a.as_posix()}"]  # config' in res_cfg.stdout
    res_cli = runner.invoke(
        app,
        [
            "--config",
            str(cfg),
            "--ignore-type",
            "gitignore",
            "--ignore-file",
            str(ignore_b),
            "--show-config",
        ],
        env=_clean_env(),
    )
    assert res_cli.exit_code == 0, res_cli.stderr
    assert 'ignore_types = ["gitignore"]  # cli' in res_cli.stdout
    toml_section = res_cli.stdout[res_cli.stdout.index("[tool.findfmt]") :]
    parsed_cli = tomllib.loads(toml_section)["tool"]["findfmt"]
    assert parsed_cli["ignore_types"] == ["gitignore"]
    assert [Path(p) for p in parsed_cli["ignore_files"]] == [ignore_b]
    assert any(
        line.startswith("ignore_files = ") and line.endswith("# cli") for line in toml_section.splitlines()
    )


def test_help_all_and_generate_config_include_ignore_options() -> None:
    """--help-all and --generate-config document --ignore-type / --ignore-file and config keys."""
    help_text = get_help_all()
    assert "--ignore-type" in help_text
    assert "--ignore-file" in help_text
    ref_cfg = generate_reference_config()
    assert "ignore_types = []" in ref_cfg
    assert "ignore_files = []" in ref_cfg


def test_build_traversal_config_populates_ignore_fields(tmp_path: Path) -> None:
    """build_traversal_config wires normalized ignore_types and ignore_files onto TraversalConfig."""
    ignore_path = tmp_path / "custom.ignore"
    ignore_path.write_text("*.tmp\n", encoding="utf-8")
    config = build_traversal_config(
        paths=[tmp_path],
        tags=None,
        exclude_tags=None,
        all_tags=False,
        shebang=None,
        no_ignore=False,
        ignore_types=["gitignore"],
        ignore_files=[ignore_path],
        hidden=False,
        follow_symlinks=False,
        dirs_only=False,
        one_file_system=False,
        max_depth=None,
        file_limit=None,
        prune=False,
        pattern=None,
        exclude_pattern=None,
        ignore_case=False,
        match_dirs=False,
        absolute=False,
        relative=False,
        print0=False,
        list_tags=False,
        summary=False,
        output_format=OutputFormat.TEXT,
    )
    assert config.ignore_types == ("gitignore",)
    assert config.ignore_files == (ignore_path,)
