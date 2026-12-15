"""End-to-end Epic #788 invariants: fuzz harness governance and chained adversarial pipelines."""

from __future__ import annotations

import csv
import io
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TYPE_CHECKING

import docutils.core
import docutils.writers.html5_polyglot
import pytest
import yaml

from findfmt import _fallback, core
from findfmt.formatters.delimited import CsvFormatter
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.markup import MarkdownFormatter, RstFormatter
from findfmt.formatters.structured import JsonFormatter, JsonlFormatter, YamlFormatter
from findfmt.formatters.xml_formatter import XmlFormatter
from findfmt.models import SortKey, TraversalConfig
from findfmt.parsers.engine import ingest_from_file
from tests.unit.conftest import REPO_ROOT

if TYPE_CHECKING:
    from findfmt.models import FileInfo

_EXPECTED_CARGO_FUZZ_BINS: frozenset[str] = frozenset(
    {
        "fuzz_classifier_tags",
        "fuzz_patterns_and_ignore",
        "fuzz_shebang_header",
        "fuzz_sort_gitignore",
    },
)
_EXPECTED_PROPTEST_FILES: tuple[str, ...] = (
    "proptest_classifier.rs",
    "proptest_patterns_and_parity.rs",
    "proptest_traversal.rs",
)
_EXPECTED_PYTHON_FUZZ_FILES: tuple[str, ...] = (
    "fuzz_classifier.py",
    "fuzz_traversal.py",
    "test_differential_properties.py",
    "test_fuzz_config_patterns.py",
    "test_fuzz_epic_788_invariants.py",
    "test_fuzz_formatters_markup_text.py",
    "test_fuzz_formatters_structured.py",
    "test_fuzz_parsers.py",
)
_OPERATIONAL_LINE_CEILING = 350


def test_epic_788_rust_fuzz_targets_seed_corpus_and_clusterfuzzlite_wiring() -> None:
    """Verify Rust cargo-fuzz targets, seed corpora, proptests, and ClusterFuzzLite wiring (#788, #789)."""
    fuzz_dir = REPO_ROOT / "findfmt_rs" / "fuzz"
    with (fuzz_dir / "Cargo.toml").open("rb") as f:
        fuzz_manifest = tomllib.load(f)

    declared_bins = {entry["name"]: entry["path"] for entry in fuzz_manifest["bin"]}
    assert _EXPECTED_CARGO_FUZZ_BINS.issubset(declared_bins)
    for name in _EXPECTED_CARGO_FUZZ_BINS:
        target_path = fuzz_dir / declared_bins[name]
        assert target_path.is_file(), f"Missing cargo-fuzz target source: {target_path}"

    seed_files = sorted((fuzz_dir / "seed_corpus").glob("*.txt"))
    assert len(seed_files) >= 8
    assert all(seed.stat().st_size > 0 for seed in seed_files)
    build_sh = (REPO_ROOT / ".clusterfuzzlite" / "build.sh").read_text(encoding="utf-8")
    compile_lines = [
        line.strip() for line in build_sh.splitlines() if line.strip().startswith("compile_python_fuzzer ")
    ]
    for target in ("tests/fuzz/fuzz_classifier.py", "tests/fuzz/fuzz_traversal.py"):
        assert any(
            re.search(rf"\b{re.escape(target)}\b", line) and "--hidden-import=findfmt._rust_ext" in line
            for line in compile_lines
        ), f"ClusterFuzzLite build.sh missing wired Atheris target: {target}"


def test_epic_788_fuzz_and_proptest_suites_respect_350_line_ceiling() -> None:
    """Verify every Rust proptest and Python fuzz suite exists and stays <= 350 lines (#788)."""
    rust_tests_dir = REPO_ROOT / "findfmt_rs" / "tests"
    for filename in _EXPECTED_PROPTEST_FILES:
        path = rust_tests_dir / filename
        assert path.is_file(), f"Missing Rust proptest suite: {path}"
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        assert line_count <= _OPERATIONAL_LINE_CEILING, f"{path} exceeds 350 lines ({line_count})"

    py_fuzz_dir = REPO_ROOT / "tests" / "fuzz"
    for filename in _EXPECTED_PYTHON_FUZZ_FILES:
        path = py_fuzz_dir / filename
        assert path.is_file(), f"Missing Python fuzz suite: {path}"
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        assert line_count <= _OPERATIONAL_LINE_CEILING, f"{path} exceeds 350 lines ({line_count})"


def _assert_all_serializers_safe_and_parseable(infos: list[FileInfo]) -> None:
    """Verify every core structured, delimited, and markup serializer parses cleanly and strips controls."""
    json_out = JsonFormatter(indent=2).format(infos)
    parsed_json = json.loads(json_out)
    assert len(parsed_json) == len(infos)
    jsonl_out = JsonlFormatter().format(infos)
    jsonl_lines = [line for line in jsonl_out.split("\n") if line]
    assert len(jsonl_lines) == len(infos)
    assert [json.loads(line) for line in jsonl_lines] == parsed_json
    yaml_out = YamlFormatter().format(infos)
    parsed_yaml = yaml.safe_load(yaml_out)
    assert isinstance(parsed_yaml, list)
    assert len(parsed_yaml) == len(infos)
    assert all(isinstance(rec["path"], str) for rec in parsed_yaml)
    csv_out = CsvFormatter(csv_safe=True).format(infos)
    rows = list(csv.reader(io.StringIO(csv_out)))
    assert len(rows) == len(infos) + 1
    assert any(cell.startswith("'=") for row in rows[1:] for cell in row)
    for row in rows[1:]:
        assert all(not cell.lstrip(" \t\r\n\v\f").startswith(("=", "+", "-", "@")) for cell in row)

    xml_out = XmlFormatter().format(infos)
    assert ET.fromstring(xml_out).tag == "tree"
    html_out = HtmlFormatter(
        title="<script>alert(1)</script>\x1b[31m\u202eReport",
        hide_control_chars=True,
    ).format(infos)
    assert "Content-Security-Policy" in html_out
    assert "<script>" not in html_out
    assert "\x1b" not in html_out
    assert "\u202e" not in html_out
    md_out = MarkdownFormatter().format(infos)
    assert "<script>" not in md_out
    assert "\x1b" not in md_out
    assert "\u202e" not in md_out
    rst_out = RstFormatter(table_style="grid").format(infos)
    assert "\x1b" not in rst_out
    assert "\u202e" not in rst_out
    parts = docutils.core.publish_parts(
        source=rst_out,
        writer=docutils.writers.html5_polyglot.Writer(),
        settings_overrides={
            "halt_level": 2,
            "report_level": 5,
            "file_insertion_enabled": False,
            "raw_enabled": False,
        },
    )
    assert "<table" in parts["html_body"]


def test_epic_788_chained_from_file_confinement_to_all_formatters(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Chained pipeline: adversarial --from-file listing enforces root confinement and formats safely."""
    root = tmp_path / "workspace"
    root.mkdir()
    outside_abs = (tmp_path / "outside_abs.txt").resolve()
    listing = (
        "../outside_escape.py\n"
        f"{outside_abs.as_posix()}\n"
        "\x1b[31mred\x1b[0m.py\n"
        "safe\u202egnp.exe\n"
        "=SUM(1+1).csv\n"
        "<script>alert(1)</script>.html\n"
        ".. include:: secret.txt\n"
        "link.py -> target.py\n"
        "true\n"
    )
    config = TraversalConfig(
        root_paths=(root,),
        from_file="-",
        offline=True,
        allow_outside_root=False,
        sort_by=SortKey.NAME,
    )
    infos = list(ingest_from_file(config, input_stream=io.StringIO(listing)))
    err = capsys.readouterr().err
    # Both outside-root escapes must be rejected while the exact 7 in-root hostile entries survive.
    assert "skipping path outside traversal root" in err
    assert "\x1b" not in err
    expected_in_root = {
        "\x1b[31mred\x1b[0m.py",
        "safe\u202egnp.exe",
        "=SUM(1+1).csv",
        "<script>alert(1)</script>.html",
        ".. include:: secret.txt",
        "link.py",
        "true",
    }
    actual_in_root = {info.relative_path.as_posix() for info in infos}
    assert actual_in_root == expected_in_root
    link_info = next(info for info in infos if info.relative_path.as_posix() == "link.py")
    assert link_info.is_symlink is True
    assert link_info.symlink_target == "target.py"
    _assert_all_serializers_safe_and_parseable(infos)


def test_epic_788_dual_backend_traversal_parity_into_formatters(tmp_path: Path) -> None:
    """Chained pipeline: native Rust and pure-Python fallback match on tricky trees and format cleanly."""
    if not core.is_rust_backend_active():
        pytest.skip("Native Rust backend is inactive (pure-Python fallback run)")

    (tmp_path / ".gitignore").write_text("*.ignored\n!keep.ignored\n", encoding="utf-8")
    (tmp_path / "drop.ignored").write_text("ignored\n", encoding="utf-8")
    (tmp_path / "keep.ignored").write_text("kept\n", encoding="utf-8")
    (tmp_path / "=formula.py").write_text(
        "#!/usr/bin/env python3\nprint('ok')\n",
        encoding="utf-8",
    )
    (tmp_path / "+cmd.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    (tmp_path / "true").write_text("plain text\n", encoding="utf-8")
    assert core.get_active_backend() == "rust"
    config = TraversalConfig(root_paths=(tmp_path,), sort_by=SortKey.NAME)
    active_results = list(core.find_files(config))
    fallback_results = list(_fallback.find_files(config))

    def _signature(
        items: list[FileInfo],
    ) -> list[tuple[str, frozenset[str], str | None, str | None]]:
        return [(item.relative_path.as_posix(), item.tags, item.mime_type, item.shebang) for item in items]

    assert _signature(active_results) == _signature(fallback_results)
    rel_paths = [item.relative_path.as_posix() for item in active_results]
    assert "drop.ignored" not in rel_paths
    assert {"keep.ignored", "=formula.py", "+cmd.sh", "true"}.issubset(rel_paths)
    _assert_all_serializers_safe_and_parseable(active_results)
