"""Unit tests for configuration schema validation and value conversion rules."""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from findfmt.cli.config_schema import (
    ACCEPTED_CONFIG_KEYS,
    CANONICAL_CONFIG_KEYS,
    _convert_bool_val,
    _convert_format_val,
    _convert_int_val,
    _convert_str_list,
    _convert_str_val,
    _convert_tri_state,
    _extract_tool_section,
    validate_and_convert_config,
)
from findfmt.formatters import OutputFormat


def test_convert_format_val_success(tmp_path: Path):
    p = tmp_path / "c.toml"
    assert _convert_format_val("format", "table", p) == OutputFormat.TABLE
    assert _convert_format_val("format", "TREE", p) == OutputFormat.TREE
    assert _convert_format_val("format", "json", p) == OutputFormat.JSON
    assert _convert_format_val("format", "markdown", p) == OutputFormat.MARKDOWN


def test_convert_format_val_invalid_str(tmp_path: Path):
    p = tmp_path / "c.toml"
    with pytest.raises(typer.Exit) as exc:
        _convert_format_val("format", "invalid_mode", p)

    assert exc.value.exit_code == 2


def test_convert_format_val_non_str(tmp_path: Path):
    p = tmp_path / "c.toml"
    with pytest.raises(typer.Exit) as exc:
        _convert_format_val("format", 123, p)

    assert exc.value.exit_code == 2


def test_convert_tri_state(tmp_path: Path):
    p = tmp_path / "c.toml"
    val_true: bool = True
    val_false: bool = False
    assert _convert_tri_state("color", val_true, p) is True
    assert _convert_tri_state("color", val_false, p) is False
    assert _convert_tri_state("color", None, p) is None
    assert _convert_tri_state("color", "always", p) is True
    assert _convert_tri_state("color", "ALWAYS", p) is True
    assert _convert_tri_state("color", "true", p) is True
    assert _convert_tri_state("color", "yes", p) is True
    assert _convert_tri_state("color", "on", p) is True
    assert _convert_tri_state("color", "1", p) is True
    assert _convert_tri_state("color", "never", p) is False
    assert _convert_tri_state("color", "false", p) is False
    assert _convert_tri_state("color", "no", p) is False
    assert _convert_tri_state("color", "off", p) is False
    assert _convert_tri_state("color", "0", p) is False
    assert _convert_tri_state("color", "auto", p) is None
    with pytest.raises(typer.Exit) as exc:
        _convert_tri_state("color", "invalid", p)

    assert exc.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc_non_str:
        _convert_tri_state("color", 12345, p)

    assert exc_non_str.value.exit_code == 2


def test_convert_bool_val(tmp_path: Path):
    p = tmp_path / "c.toml"
    val_true: bool = True
    val_false: bool = False
    assert _convert_bool_val("hidden", val_true, p, invert=False) is True
    assert _convert_bool_val("hidden", val_false, p, invert=False) is False
    assert _convert_bool_val("ignore", val_true, p, invert=True) is False
    assert _convert_bool_val("ignore", val_false, p, invert=True) is True
    with pytest.raises(typer.Exit) as exc:
        _convert_bool_val("hidden", "true", p, invert=False)

    assert exc.value.exit_code == 2


def test_convert_str_list(tmp_path: Path):
    p = tmp_path / "c.toml"
    assert _convert_str_list("tags", "python", p) == ["python"]
    assert _convert_str_list("tags", ["python", "shell"], p) == ["python", "shell"]
    with pytest.raises(typer.Exit) as exc:
        _convert_str_list("tags", 123, p)

    assert exc.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc2:
        _convert_str_list("tags", ["python", 123], p)

    assert exc2.value.exit_code == 2


def test_convert_int_val(tmp_path: Path):
    p = tmp_path / "c.toml"
    assert _convert_int_val("max_depth", 5, p) == 5
    assert _convert_int_val("max_depth", 0, p) == 0
    with pytest.raises(typer.Exit) as exc:
        _convert_int_val("max_depth", -1, p)

    assert exc.value.exit_code == 2
    bool_val: bool = True
    with pytest.raises(typer.Exit) as exc2:
        _convert_int_val("max_depth", bool_val, p)

    assert exc2.value.exit_code == 2
    with pytest.raises(typer.Exit) as exc3:
        _convert_int_val("max_depth", "five", p)

    assert exc3.value.exit_code == 2


def test_convert_str_val(tmp_path: Path):
    p = tmp_path / "c.toml"
    assert _convert_str_val("table_style", "rounded", p) == "rounded"
    with pytest.raises(typer.Exit) as exc:
        _convert_str_val("table_style", 123, p)

    assert exc.value.exit_code == 2


def test_validate_and_convert_config_full(tmp_path: Path):
    p = tmp_path / "config.toml"
    raw = {
        "format": "table",
        "table_style": "rounded",
        "color": "always",
        "pager": "never",
        "hidden": True,
        "ignore": False,
        "tags": ["python"],
        "exclude-tags": ["test"],
        "max_depth": 3,
        "file_limit": 100,
        "sort": "size",
        "reverse": True,
        "gitignore_file": "/tmp/custom.gitignore",
        "csv_safe": True,
    }
    converted = validate_and_convert_config(raw, p)
    assert converted["output_format"] == OutputFormat.TABLE
    assert converted["table_style"] == "rounded"
    assert converted["color"] is True
    assert converted["pager"] is False
    assert converted["hidden"] is True
    assert converted["no_ignore"] is True
    assert converted["tags"] == ["python"]
    assert converted["exclude_tags"] == ["test"]
    assert converted["max_depth"] == 3
    assert converted["file_limit"] == 100
    assert converted["sort"] == "size"
    assert converted["reverse"] is True
    assert converted["gitignore_file"] == Path("/tmp/custom.gitignore")
    assert converted["csv_safe"] is True


def test_validate_and_convert_config_unknown_key(tmp_path: Path):
    p = tmp_path / "config.toml"
    with pytest.raises(typer.Exit) as exc:
        validate_and_convert_config({"unknown_option": True}, p)

    assert exc.value.exit_code == 2


def test_extract_tool_section_standalone_no_findfmt(tmp_path: Path):
    p = tmp_path / "custom.toml"
    assert _extract_tool_section({"other": 123}, p) == {"other": 123}
    assert _extract_tool_section({"tool": {"other": 123}}, p) == {
        "tool": {"other": 123},
    }


@pytest.mark.parametrize(
    ("key", "val"),
    [
        ("tree", True),
        ("json", False),
        ("xml", True),
    ],
)
def test_deprecated_format_boolean_keys_warn_and_convert(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    key: str,
    val: object,
) -> None:
    """Deprecated tree/json/xml config keys warn on stderr and via DeprecationWarning (#457)."""
    assert key not in CANONICAL_CONFIG_KEYS
    assert key in ACCEPTED_CONFIG_KEYS
    p = tmp_path / "config.toml"
    expected_msg = (
        f"Warning: Configuration key '{key}' in '{p}' is deprecated and will be removed "
        f"in v2.0.0; use 'format = \"{key}\"' instead."
    )
    with pytest.warns(DeprecationWarning, match=f"Configuration key '{key}'") as record:
        converted = validate_and_convert_config({key: val}, p)

    assert converted == {key: val}
    assert len(record) == 1
    assert str(record[0].message) == expected_msg
    assert expected_msg in capsys.readouterr().err


def test_reports_all_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Validate that a config with 3 independent errors reports all 3 and exits 2 (#340)."""
    p = tmp_path / "config.toml"
    raw = {
        "max_dpeth": 2,
        "max_depth": "3",
        "color": "bogus",
    }
    with pytest.raises(typer.Exit) as exc:
        validate_and_convert_config(raw, p)

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err
    assert "Unknown configuration key 'max_dpeth'" in err
    assert "Did you mean 'max_depth'?" in err
    assert "Invalid value for 'max_depth'" in err
    assert "Invalid value for 'color'" in err


def test_unknown_key_did_you_mean(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Validate that an unknown key with a close match suggests the valid key (#340)."""
    p = tmp_path / "config.toml"
    with pytest.raises(typer.Exit) as exc:
        validate_and_convert_config({"max_dpeth": 2}, p)

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err
    assert f"Error: Unknown configuration key 'max_dpeth' in '{p}'." in err
    assert "Did you mean 'max_depth'?" in err


def test_type_error_shows_repr_and_type(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Validate that type mismatch errors include both the value repr and type name (#340)."""
    p = tmp_path / "config.toml"
    with pytest.raises(typer.Exit) as exc:
        validate_and_convert_config({"max_depth": "3"}, p)

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err
    assert "'3'" in err
    assert "str" in err
    assert "got '3' (str)" in err


@pytest.mark.parametrize(
    ("collision_dict", "first_key", "second_key"),
    [
        ({"tag": "python", "tags": ["rust"]}, "tag", "tags"),
        ({"tags": ["python"], "type": "shell"}, "tags", "type"),
        ({"exclude": "json", "exclude_tags": ["xml"]}, "exclude", "exclude_tags"),
        (
            {"pattern": "*.py", "include_pattern": ["*.rs"]},
            "pattern",
            "include_pattern",
        ),
        ({"hidden": True, "all": False}, "hidden", "all"),
        ({"ignore": True, "no_ignore": False}, "ignore", "no_ignore"),
        ({"format": "table", "output_format": "json"}, "format", "output_format"),
        ({"max-depth": 2, "max_depth": 3}, "max-depth", "max_depth"),
    ],
)
def test_alias_collision_rejected(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    collision_dict: dict[str, object],
    first_key: str,
    second_key: str,
) -> None:
    """Validate that colliding aliases or hyphen/underscore variants are rejected (#340)."""
    p = tmp_path / "config.toml"
    with pytest.raises(typer.Exit) as exc:
        validate_and_convert_config(collision_dict, p)

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err
    assert f"'{first_key}'" in err
    assert f"'{second_key}'" in err
    assert f"Error: Conflicting configuration keys '{first_key}' and '{second_key}' in '{p}'." in err
