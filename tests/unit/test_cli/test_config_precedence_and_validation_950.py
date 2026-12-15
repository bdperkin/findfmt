"""Regression tests for Issue #950 CLI negations, format precedence, and --show-config (C-14..C-16)."""

from __future__ import annotations

import json
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli._entrypoints_argv import _has_option
from findfmt.cli._format_provenance import reset_cli_format_flags, set_cli_format_flags
from findfmt.cli._runner_formatting import resolve_effective_format
from findfmt.cli._validation import _validate_format_conflicts
from findfmt.cli.config_schema import validate_and_convert_config
from findfmt.cli.config_template import generate_sample_config
from findfmt.cli.main import app
from findfmt.formatters.base import OutputFormat


class _HrefCollector(HTMLParser):
    """Minimal HTMLParser collecting all <a href=...> targets."""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record href attribute values from anchor tags."""
        if tag == "a":
            for name, val in attrs:
                if name == "href" and val is not None:
                    self.hrefs.append(val)


def _extract_hrefs(html_text: str) -> list[str]:
    """Return all anchor href attributes parsed from an HTML document."""
    parser = _HrefCollector()
    parser.feed(html_text)
    return parser.hrefs


def _extract_show_config_table(stdout: str) -> dict[str, Any]:
    """Parse the [tool.findfmt] section emitted by --show-config and validate it."""
    marker = "[tool.findfmt]\n"
    assert marker in stdout
    toml_body = stdout[stdout.index(marker) :]
    parsed = tomllib.loads(toml_body)
    section = parsed["tool"]["findfmt"]
    assert isinstance(section, dict)
    validate_and_convert_config(section, Path("show-config.toml"))
    return section


@pytest.mark.parametrize(
    ("config_key", "neg_flag"),
    [
        ("dirs_only", "--no-dirs-only"),
        ("one_file_system", "--no-one-file-system"),
        ("prune", "--no-prune"),
        ("reverse", "--no-reverse"),
        ("unsorted", "--no-unsorted"),
        ("dirs_first", "--no-dirsfirst"),
        ("dirs_first", "--no-dirs-first"),
        ("dirs_first", "--no-group-directories-first"),
        ("files_first", "--no-filesfirst"),
        ("files_first", "--no-files-first"),
    ],
)
def test_boolean_no_negation_pairs_override_config(
    tmp_path: Path,
    config_key: str,
    neg_flag: str,
) -> None:
    """All 7 newly negated boolean options override config=true via CLI --no-* (C-14)."""
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f"{config_key} = true\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(app, ["--config", str(cfg), neg_flag, "--show-config"])
    assert res.exit_code == 0, res.stderr
    assert f"{config_key} = false  # cli" in res.stdout
    section = _extract_show_config_table(res.stdout)
    assert section[config_key] is False


def test_sample_config_dirs_first_overridden_by_no_dirs_first_and_kebab_aliases(
    tmp_path: Path,
) -> None:
    """Sample config dirs_first=true is overridden by --no-dirs-first --files-first and --file-limit."""
    sample_cfg = tmp_path / "sample.toml"
    sample_cfg.write_text(generate_sample_config(), encoding="utf-8")
    target = tmp_path / "tree"
    (target / "sub").mkdir(parents=True)
    (target / "a.py").write_text("x = 1\n", encoding="utf-8")
    (target / "sub" / "b.py").write_text("y = 2\n", encoding="utf-8")

    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "--config",
            str(sample_cfg),
            "--no-dirs-first",
            "--files-first",
            "--file-limit",
            "10",
            "--format",
            "text",
            "--no-summary",
            "--no-hyperlink",
            str(target),
        ],
    )
    assert res.exit_code == 0, res.stderr
    assert "a.py" in res.stdout
    assert _has_option(["--file-limit", "--version"], {"--version"}) is False


def test_cli_format_overrides_config_html_and_tree_and_rejects_cli_conflicts(
    tmp_path: Path,
) -> None:
    """Explicit CLI --format overrides config html/tree, while CLI format conflicts exit 2 (C-15)."""
    target = tmp_path / "proj"
    target.mkdir()
    (target / "app.py").write_text("x = 1\n", encoding="utf-8")
    cfg = tmp_path / "fmt.toml"
    cfg.write_text('html = "https://example.com"\n', encoding="utf-8")

    runner = CliRunner()
    res_json = runner.invoke(app, ["--config", str(cfg), "--format", "json", str(target)])
    assert res_json.exit_code == 0, res_json.stderr
    parsed = json.loads(res_json.stdout)
    assert len(parsed) == 1

    res_html = runner.invoke(app, ["--config", str(cfg), "--format", "html", str(target)])
    assert res_html.exit_code == 0, res_html.stderr
    assert "https://example.com/app.py" in _extract_hrefs(res_html.stdout)

    cfg_tree = tmp_path / "tree.toml"
    cfg_tree.write_text("tree = true\n", encoding="utf-8")
    res_csv = runner.invoke(app, ["--config", str(cfg_tree), "--format", "csv", str(target)])
    assert res_csv.exit_code == 0, res_csv.stderr
    assert "path,tags" in res_csv.stdout

    cfg_csv = tmp_path / "csv.toml"
    cfg_csv.write_text('format = "csv"\n', encoding="utf-8")
    res_tree = runner.invoke(app, ["--config", str(cfg_csv), "--tree", str(target)])
    assert res_tree.exit_code == 0, res_tree.stderr
    assert "app.py" in res_tree.stdout

    res_conflict = runner.invoke(app, ["--no-config", "--format", "csv", "--json", str(target)])
    assert res_conflict.exit_code == 2
    assert "Error: Conflicting format options: --format, -J/--json." in res_conflict.stderr

    res_same = runner.invoke(
        app,
        ["--no-config", "--format", "html", "-H", "https://example.com", str(target)],
    )
    assert res_same.exit_code == 0, res_same.stderr
    assert "https://example.com/app.py" in _extract_hrefs(res_same.stdout)


def test_resolve_effective_format_and_validate_conflicts_provenance_branches() -> None:
    """Direct unit coverage for provenance-aware format resolution and conflict validation (C-15)."""
    cases: list[tuple[frozenset[str], dict[str, Any], OutputFormat]] = [
        (frozenset({"xml"}), {"xml": True, "html": None, "tree": False}, OutputFormat.XML),
        (
            frozenset({"html"}),
            {"xml": False, "html": "https://example.com", "tree": False},
            OutputFormat.HTML,
        ),
        (
            frozenset({"json"}),
            {"xml": False, "html": None, "tree": False, "json": True},
            OutputFormat.JSON,
        ),
        (frozenset({"tree"}), {"xml": False, "html": None, "tree": True}, OutputFormat.TREE),
        (
            frozenset({"output_format"}),
            {"xml": True, "html": "https://example.com", "tree": True, "json": True},
            OutputFormat.CSV,
        ),
        (
            frozenset({"tree"}),
            {"xml": False, "html": None, "tree": False, "json": True},
            OutputFormat.JSON,
        ),
        (frozenset(), {"xml": True, "html": None, "tree": False}, OutputFormat.XML),
        (
            frozenset(),
            {"xml": False, "html": "https://example.com", "tree": False},
            OutputFormat.HTML,
        ),
        (frozenset(), {"xml": False, "html": None, "tree": True}, OutputFormat.TREE),
    ]
    for cli_flags, kwargs, expected in cases:
        token = set_cli_format_flags(cli_flags)
        try:
            assert resolve_effective_format(OutputFormat.CSV, **kwargs) == expected
        finally:
            reset_cli_format_flags(token)

    with pytest.raises(typer.Exit) as exc_pair:
        _validate_format_conflicts(
            tree=True,
            xml=False,
            html=None,
            json=True,
            output_format="text",
            cli_format_flags=frozenset({"tree", "json"}),
        )

    assert exc_pair.value.exit_code == 2

    with pytest.raises(typer.Exit) as exc_multi:
        _validate_format_conflicts(
            tree=True,
            xml=True,
            html=None,
            output_format=None,
            cli_format_flags=frozenset({"output_format", "tree", "xml"}),
        )

    assert exc_multi.value.exit_code == 2


def test_show_config_reconciles_formats_and_excludes_cli_only_params(tmp_path: Path) -> None:
    """--show-config strips stale format keys and omits CLI-only params so output validates (C-15, C-16)."""
    cfg = tmp_path / "cfg.toml"
    cfg.write_text('html = "https://example.com"\ntree = true\n', encoding="utf-8")
    intro = tmp_path / "intro.html"
    outro = tmp_path / "outro.html"
    list_file = tmp_path / "paths.txt"
    out_file = tmp_path / "out.json"
    intro.write_text("<p>in</p>", encoding="utf-8")
    outro.write_text("<p>out</p>", encoding="utf-8")
    list_file.write_text("a.py\n", encoding="utf-8")

    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "--config",
            str(cfg),
            "--format",
            "json",
            "--from-file",
            str(list_file),
            "--offline",
            "--output",
            str(out_file),
            "--intro",
            str(intro),
            "--outro",
            str(outro),
            "--show-config",
        ],
    )
    assert res.exit_code == 0, res.stderr
    section = _extract_show_config_table(res.stdout)
    assert section == {"format": "json"}
    for excluded in ("from_file", "offline", "output", "intro", "outro", "html", "tree"):
        assert excluded not in section

    res_html_keep = runner.invoke(
        app,
        ["--config", str(cfg), "--format", "html", "--show-config"],
    )
    assert res_html_keep.exit_code == 0, res_html_keep.stderr
    section_html = _extract_show_config_table(res_html_keep.stdout)
    assert section_html["format"] == "html"
    assert section_html["html"] == "https://example.com"
    assert "tree" not in section_html

    res_cli_html = runner.invoke(
        app,
        ["--config", str(cfg), "-H", "https://new.example", "--show-config"],
    )
    assert res_cli_html.exit_code == 0, res_cli_html.stderr
    section_cli_html = _extract_show_config_table(res_cli_html.stdout)
    assert section_cli_html == {"html": "https://new.example"}
