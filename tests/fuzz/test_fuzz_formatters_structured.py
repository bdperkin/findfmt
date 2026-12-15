"""Deterministic adversarial fuzz and round-trip tests for structured and delimited formatters (#791)."""

from __future__ import annotations

import ast
import csv
import io
import json
import random
from pathlib import Path
from typing import Any

import pytest
import yaml

from findfmt.formatters.base import TABLE_FIELD_NAMES, Formatter
from findfmt.formatters.delimited import CsvFormatter, CsvTableFormatter, TsvFormatter
from findfmt.formatters.structured import (
    IpynbFormatter,
    JsonFormatter,
    JsonlFormatter,
    YamlFormatter,
)
from findfmt.models import FileInfo

_HOSTILE_STRUCTURED_NAMES: tuple[str, ...] = (
    "\x1b[31mred\x1b[0m.py",
    "\x1b]8;;https://evil.example\x07click\x1b]8;;\x07.txt",
    "safe\u202egnp.exe",
    "bidi\u2066override\u2069.md",
    "bad\udc80\udcffbytes.bin",
    "ctrl\x00\x01\x07\x0b\x0c\x1f\x7f\x85\x9b.dat",
    "line\u2028sep\u2029para.txt",
    '=HYPERLINK("http://evil.example","click")',
    "+cmd|' /C calc'!A0",
    "-2+3+cmd|' /C calc'!A0",
    "@SUM(1+1)*cmd|' /C calc'!A0",
    "\t=1+1",
    "\r=1+1",
    "  +1+1",
    "quote\"single'back`comma,tab\tcr\rlf\n.csv",
    "true",
    "false",
    "null",
    "~",
    "12345",
    "2026-12-14",
    "---",
    "...",
    "!tag {a: [1, 2]} # comment: &anchor *alias ? | >",
    "%YAML 1.2",
    '"""triple\x00quote"""\nimport os\n',
    "[bold red]markup[/] [/",
    "[link=https://evil.example]trap[/link]",
)
_FUZZ_TOKENS: tuple[str, ...] = (
    "a",
    "file",
    ".py",
    "/",
    " ",
    "\t",
    "\r",
    "\n",
    '"',
    "'",
    "`",
    ",",
    ":",
    "#",
    "=",
    "+",
    "-",
    "@",
    "|",
    "!",
    "[",
    "]",
    "{",
    "}",
    "\\",
    "\x00",
    "\x0b",
    "\x1b[31m",
    "\x1b]0;title\x07",
    "\u202e",
    "\u2028",
    "\udc80",
    "\udcff",
    '"""',
)


def _build_structured_corpus(seed: int, random_count: int = 24) -> list[FileInfo]:
    """Generate deterministic curated + randomized hostile FileInfo records."""
    rng = random.Random(seed)
    infos: list[FileInfo] = []
    for idx, name in enumerate(_HOSTILE_STRUCTURED_NAMES):
        rel = Path(name) if name and name != "." else Path("fallback.txt")
        infos.append(
            FileInfo(
                path=Path("root") / rel,
                relative_path=rel,
                tags=frozenset({f"=tag{idx}", f"\x1b[32m\u202et{idx}", "text"}),
                mime_type=f"text/plain; x={name[:16]}",
                shebang=f"#!/usr/bin/env {name[:16]}" if idx % 2 == 0 else None,
                is_executable=(idx % 2 == 0),
                is_symlink=(idx % 3 == 0),
                size_bytes=idx * 17,
            ),
        )

    for idx in range(random_count):
        raw_name = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 14)))
        clean_name = raw_name.strip("/") or f"item_{idx}"
        rel = Path(clean_name) if clean_name != "." else Path(f"item_{idx}")
        tag_val = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 6))) or "tag"
        mime_val = "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(0, 10))) or None
        shebang_val = (
            "#!" + "".join(rng.choice(_FUZZ_TOKENS) for _ in range(rng.randint(1, 10)))
            if rng.random() < 0.5
            else None
        )
        infos.append(
            FileInfo(
                path=Path("root") / rel,
                relative_path=rel,
                tags=frozenset({tag_val, "fuzz"}),
                mime_type=mime_val,
                shebang=shebang_val,
                is_executable=rng.random() < 0.5,
                is_symlink=rng.random() < 0.3,
                size_bytes=rng.randint(0, 10**9),
            ),
        )

    return infos


def _stream_raw_bytes(formatter: Formatter, infos: list[FileInfo]) -> bytes:
    """Stream formatted output into an initially strict UTF-8 TextIOWrapper and return raw bytes."""
    raw = io.BytesIO()
    wrapper = io.TextIOWrapper(raw, encoding="utf-8", errors="strict", newline="")
    formatter.stream(infos, wrapper)
    wrapper.flush()
    return raw.getvalue()


def test_fuzz_json_and_jsonl_roundtrip_and_stream_parity() -> None:
    """JSON and JSONL round-trip hostile records cleanly, encode as UTF-8, and match stream()."""
    infos = _build_structured_corpus(seed=791_001)
    for json_fmt in (JsonFormatter(indent=2), JsonFormatter(no_indent=True)):
        rendered = json_fmt.format(infos)
        encoded = rendered.encode("utf-8")
        assert len(encoded) > 0
        parsed = json.loads(rendered)
        assert isinstance(parsed, list)
        assert len(parsed) == len(infos)
        assert any("path_bytes" in rec for rec in parsed)
        for rec in parsed:
            assert isinstance(rec, dict)
            assert isinstance(rec["path"], str)
            assert isinstance(rec["relative_path"], str)
            assert isinstance(rec["tags"], list)

        buf = io.StringIO()
        json_fmt.stream(infos, buf)
        assert buf.getvalue() == rendered
        assert (
            json.loads(
                _stream_raw_bytes(json_fmt, infos).decode("utf-8", errors="strict"),
            )
            == parsed
        )

    jsonl_fmt = JsonlFormatter()
    jsonl_out = jsonl_fmt.format(infos)
    assert jsonl_out.encode("utf-8")
    lines = [line for line in jsonl_out.split("\n") if line]
    assert len(lines) == len(infos)
    jsonl_records = [json.loads(line) for line in lines]
    assert all(isinstance(rec, dict) and isinstance(rec["path"], str) for rec in jsonl_records)
    buf = io.StringIO()
    jsonl_fmt.stream(infos, buf)
    assert buf.getvalue() == jsonl_out
    stream_lines = [
        line
        for line in _stream_raw_bytes(jsonl_fmt, infos).decode("utf-8", errors="strict").split("\n")
        if line
    ]
    assert [json.loads(line) for line in stream_lines] == jsonl_records


def test_fuzz_yaml_roundtrip_type_safety_and_stream_parity() -> None:
    """YAML output always safe-loads cleanly with string path fields and matches stream()."""
    infos = _build_structured_corpus(seed=791_002)
    yaml_fmt = YamlFormatter()
    rendered = yaml_fmt.format(infos)
    assert rendered.encode("utf-8")
    parsed: Any = yaml.safe_load(rendered)
    assert isinstance(parsed, list)
    assert len(parsed) == len(infos)
    assert any("path_bytes" in rec for rec in parsed)
    for rec in parsed:
        assert isinstance(rec, dict)
        assert isinstance(rec["path"], str)
        assert isinstance(rec["relative_path"], str)
        assert isinstance(rec["tags"], list)
        assert isinstance(rec["size_bytes"], int)

    buf = io.StringIO()
    yaml_fmt.stream(infos, buf)
    assert buf.getvalue() == rendered
    assert (
        yaml.safe_load(
            _stream_raw_bytes(yaml_fmt, infos).decode("utf-8", errors="strict"),
        )
        == parsed
    )


def test_fuzz_ipynb_valid_nbformat_and_compilable_code_cells() -> None:
    """IPYNB output parses as valid JSON and every generated Python code cell parses via ast.parse()."""
    infos = _build_structured_corpus(seed=791_003)
    ipynb_fmt = IpynbFormatter()
    rendered = ipynb_fmt.format(infos)
    assert rendered.encode("utf-8")
    notebook = json.loads(rendered)
    assert notebook["nbformat"] == 4
    assert isinstance(notebook["cells"], list)
    code_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "code"]
    assert len(code_cells) >= 1
    for cell in code_cells:
        source = "".join(cell["source"])
        ast.parse(source)

    streamed = _stream_raw_bytes(ipynb_fmt, infos).decode("utf-8", errors="strict")
    assert json.loads(streamed) == notebook


@pytest.mark.parametrize("csv_safe", [False, True])
def test_fuzz_csv_and_tsv_row_counts_formula_safety_and_stream_parity(
    *,
    csv_safe: bool,
) -> None:
    """CSV and TSV preserve exact row/column counts, neutralize formulas under csv_safe, and stream safely."""
    infos = _build_structured_corpus(seed=791_004)
    expected_rows = len(infos) + 1
    expected_cols = len(TABLE_FIELD_NAMES)
    csv_fmt = CsvFormatter(csv_safe=csv_safe)
    csv_out = csv_fmt.format(infos)
    rows = list(csv.reader(io.StringIO(csv_out)))
    assert len(rows) == expected_rows
    assert rows[0] == list(TABLE_FIELD_NAMES)
    for row in rows[1:]:
        assert len(row) == expected_cols
        if csv_safe:
            for cell in row:
                stripped = cell.lstrip(" \t\r\n\v\f")
                assert not stripped.startswith(("=", "+", "-", "@"))

    buf = io.StringIO()
    csv_fmt.stream(infos, buf)
    assert buf.getvalue() == csv_out
    csv_bytes = _stream_raw_bytes(csv_fmt, infos)
    assert b"\x80\xff" in csv_bytes
    assert csv_bytes.decode("utf-8", errors="surrogateescape") == csv_out
    tsv_fmt = TsvFormatter(csv_safe=csv_safe)
    tsv_out = tsv_fmt.format(infos)
    tsv_lines = [line for line in tsv_out.split("\n") if line]
    assert len(tsv_lines) == expected_rows
    assert tsv_lines[0].split("\t") == list(TABLE_FIELD_NAMES)
    for line in tsv_lines[1:]:
        cells = line.split("\t")
        assert len(cells) == expected_cols
        if csv_safe:
            for cell in cells:
                stripped = cell.lstrip(" \t\r\n\v\f")
                assert not stripped.startswith(("=", "+", "-", "@"))

    buf = io.StringIO()
    tsv_fmt.stream(infos, buf)
    assert buf.getvalue() == tsv_out
    tsv_bytes = _stream_raw_bytes(tsv_fmt, infos)
    assert b"\x80\xff" in tsv_bytes
    assert tsv_bytes.decode("utf-8", errors="surrogateescape") == tsv_out


def test_fuzz_csv_table_sanitizes_ansi_bidi_and_preserves_surrogate_bytes() -> None:
    """CsvTableFormatter strips ANSI/BiDi controls, avoids Rich MarkupError, and round-trips stream bytes."""
    infos = _build_structured_corpus(seed=791_005)
    fmt = CsvTableFormatter(force_color=False, csv_safe=True, console_width=120)
    rendered = fmt.format(infos)
    assert len(rendered) > 0
    assert "\x1b" not in rendered
    assert "\u202e" not in rendered
    assert "\u2066" not in rendered
    stream_bytes = _stream_raw_bytes(fmt, infos)
    assert b"\x80\xff" in stream_bytes
    assert stream_bytes.decode("utf-8", errors="surrogateescape") == rendered
