"""Deterministic adversarial fuzz and property tests for --from-file / stdin parsers (#790)."""

from __future__ import annotations

import io
import os
import random
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from findfmt.exceptions import ParserError
from findfmt.models import FileInfo, SortKey, TraversalConfig
from findfmt.parsers._input_reader import (
    MAX_STREAM_RECORD_BYTES,
    open_regular_input_file,
)
from findfmt.parsers.engine import detect_input_format, ingest_from_file
from findfmt.parsers.flat_parser import ParsedEntry, parse_flat_listing
from findfmt.parsers.symlink_parser import parse_symlink_target
from findfmt.parsers.tab_parser import parse_tab_outline

_SYMLINK_ALPHABET: tuple[str, ...] = (
    "a",
    "b",
    "/",
    "\\",
    " ",
    '"',
    "'",
    " -> ",
    "->",
    "\t",
    "\x1b[31m",
    "\u202e",
    "..",
    ".py",
)
_TREE_PREFIXES: tuple[str, ...] = (
    "",
    "  ",
    "\t",
    "\t\t  ",
    "├── ",
    "└── ",
    "│   ├── ",
    "|-- ",
    "`-- ",
    "+-- ",
    "\\-- ",
)


def _assert_parsed_entry_invariants(entry: ParsedEntry) -> None:
    """Assert structural invariants on a single ParsedEntry."""
    assert isinstance(entry.path_str, str)
    assert entry.path_str != ""
    assert entry.path_str != "."
    assert isinstance(entry.is_symlink, bool)
    assert isinstance(entry.is_dir, bool)
    if entry.is_symlink:
        assert isinstance(entry.symlink_target, str)
        assert entry.symlink_target != ""
    else:
        assert entry.symlink_target is None


def test_fuzz_symlink_parser_malformed_arrows_and_quotes() -> None:
    """Fuzz parse_symlink_target with nested quotes, escapes, multiple arrows, and control bytes."""
    rng = random.Random(790_001)
    edge_cases = [
        "",
        "   ",
        " -> ",
        "a -> ",
        " -> b",
        "a -> b -> c",
        '"a -> b" -> "c -> d"',
        "'a -> b' -> 'c \\'->\\' d'",
        '"unclosed -> target',
        "'unclosed' -> \"also -> 'quoted'\"",
        "\\ -> \\",
        '"" -> ""',
        "a\x00 -> b\x1b[31m",
        ("a -> " * 200) + "leaf.py",
        ('"' * 500) + " -> " + ("'" * 500),
    ]
    random_cases = [
        "".join(rng.choice(_SYMLINK_ALPHABET) for _ in range(rng.randint(0, 24))) for _ in range(250)
    ]
    started = time.perf_counter()
    for raw in edge_cases + random_cases:
        clean_path, is_symlink, target = parse_symlink_target(raw)
        assert isinstance(clean_path, str)
        assert isinstance(is_symlink, bool)
        if is_symlink:
            assert clean_path != ""
            assert isinstance(target, str)
            assert target != ""
        else:
            assert target is None

    assert time.perf_counter() - started < 2.0


def test_fuzz_flat_and_tab_parsers_control_chars_nul_and_deep_indents() -> None:
    """Fuzz flat_parser and tab_parser across NUL streams, deep indents, trailers, and control chars."""
    rng = random.Random(790_002)
    segments = [
        "src",
        "pkg",
        "mod.py",
        "../escape.py",
        "dir/",
        "sub\\",
        "link -> target.py",
        "bad\x1b[31m\u202e.py",
        "# comment",
        "3 directories, 12 files",
        "1.2K used in 2 directories, 4 files",
        ".",
        "./",
        ".\\",
        "",
    ]
    # 1. NUL-delimited streams with embedded newlines and control chars
    nul_records = [
        "\0".join(rng.choice(segments) + ("\nline2" if rng.random() < 0.2 else "") for _ in range(12))
        for _ in range(40)
    ]
    for blob in nul_records:
        for entry in parse_flat_listing([blob]):
            _assert_parsed_entry_invariants(entry)
    # 2. Indentation anomalies: abrupt depth jumps, 200-level nesting, mixed tabs/spaces/box-drawing
    deep_outline = [f"{'  ' * depth}lvl_{depth}/" for depth in range(120)]
    deep_outline.append(f"{'  ' * 120}leaf.py")
    deep_entries = list(parse_tab_outline(deep_outline))
    assert len(deep_entries) == 121
    assert deep_entries[-1].path_str.endswith("/leaf.py")
    assert deep_entries[-1].path_str.count("/") == 120
    started = time.perf_counter()
    for _ in range(40):
        outline_lines = [
            f"{rng.choice(_TREE_PREFIXES)}{rng.choice(segments)}" for _ in range(rng.randint(1, 30))
        ]
        fmt = detect_input_format(outline_lines)
        assert fmt in {"nul", "outline", "flat"}
        for entry in parse_flat_listing(outline_lines):
            _assert_parsed_entry_invariants(entry)

        for entry in parse_tab_outline(outline_lines):
            _assert_parsed_entry_invariants(entry)

    assert time.perf_counter() - started < 2.0


@pytest.mark.parametrize("sort_by", [SortKey.NAME, SortKey.NONE])
@pytest.mark.parametrize("mode", ["online", "offline"])
def test_fuzz_ingest_root_confinement_and_allow_outside_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    sort_by: SortKey,
    mode: str,
) -> None:
    """Adversarial ../, absolute, and symlink escapes are blocked unless allow_outside_root=True."""
    offline = mode == "offline"
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside_secret.py"
    outside.write_text("SECRET = 1\n", encoding="utf-8")
    sibling_dir = tmp_path / "external_dir"
    sibling_dir.mkdir()
    external_file = sibling_dir / "external.py"
    external_file.write_text("EXT = 1\n", encoding="utf-8")
    inside = root / "safe.py"
    inside.write_text("OK = 1\n", encoding="utf-8")
    symlink_escape_line = ""
    if hasattr(os, "symlink"):
        escape_link = root / "link_out.py"
        try:
            escape_link.symlink_to(outside)
            symlink_escape_line = "link_out.py\n"
        except OSError:
            symlink_escape_line = ""

    payload = (
        "safe.py\n"
        "../outside_secret.py\n"
        "sub/../../outside_secret.py\n"
        f"{outside.as_posix()}\n"
        f"{outside.as_posix()}\x1b[31m\n"
        f"{external_file.as_posix()}\n"
        f"{symlink_escape_line}"
    )
    cfg_confined = TraversalConfig(
        root_paths=(root,),
        from_file="-",
        sort_by=sort_by,
        offline=offline,
        allow_outside_root=False,
    )
    confined_results = list(
        ingest_from_file(cfg_confined, input_stream=io.StringIO(payload)),
    )
    err = capsys.readouterr().err
    assert "\x1b" not in err
    resolved_root = root.resolve()
    for info in confined_results:
        assert isinstance(info, FileInfo)
        assert "outside_secret" not in info.path.name
        assert "external.py" not in info.path.name
        if not offline:
            assert info.path.resolve().is_relative_to(resolved_root)

    assert any(info.relative_path == Path("safe.py") for info in confined_results)
    cfg_allowed = TraversalConfig(
        root_paths=(root,),
        from_file="-",
        sort_by=sort_by,
        offline=offline,
        allow_outside_root=True,
    )
    allowed_results = list(
        ingest_from_file(cfg_allowed, input_stream=io.StringIO(payload)),
    )
    assert len(allowed_results) > len(confined_results)
    assert any("outside_secret.py" in str(info.path) for info in allowed_results)


def test_fuzz_offline_mode_never_touches_outside_filesystem(tmp_path: Path) -> None:
    """--offline classifies virtual listings without calling stat/open on candidate paths."""
    root = tmp_path / "offline_root"
    root.mkdir()
    outside = tmp_path / "secret.py"
    outside.write_text("SECRET = 1\n", encoding="utf-8")
    stream = io.StringIO(
        f"app.py\nscripts/run.sh\n../secret.py\n{outside.as_posix()}\nlink.py -> target.py\n",
    )
    cfg = TraversalConfig(
        root_paths=(root,),
        from_file="-",
        offline=True,
        allow_outside_root=True,
        sort_by=SortKey.NONE,
    )
    with (
        patch("os.open", side_effect=AssertionError("offline must not open files")),
        patch.object(
            Path,
            "exists",
            side_effect=AssertionError("offline must not stat entries"),
        ),
    ):
        results = list(ingest_from_file(cfg, input_stream=stream))

    assert len(results) == 5
    assert all(info.size_bytes == 0 for info in results)
    assert any(info.is_symlink and info.symlink_target == "target.py" for info in results)


def test_fuzz_parser_nul_paths_late_nul_chunks_and_record_bounds(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Embedded NUL bytes in paths/late >64KiB chunks and oversized records stay within domain errors."""
    with pytest.raises(ParserError, match="Cannot read input"):
        open_regular_input_file(f"{tmp_path}/bad\x00input.txt")

    with pytest.raises(ParserError, match="Cannot resolve traversal root"):
        list(
            ingest_from_file(
                TraversalConfig(root_paths=(Path("bad\x00root"),), from_file="-"),
                input_stream=io.StringIO("a.py\n"),
            ),
        )
    # Binary outline stream >64KiB with no NUL in chunk 1 and a late NUL byte in chunk 2
    list_file = tmp_path / "outline_late_nul.txt"
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "a.py").write_text("x = 1\n", encoding="utf-8")
    list_file.write_bytes(b"root/\n" + (b"  a.py\n" * 10_000) + b"  bad\x00name.py\n")
    cfg_stream = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(list_file),
        sort_by=SortKey.NONE,
        offline=False,
    )
    streamed = list(ingest_from_file(cfg_stream))
    assert len(streamed) == 10_000
    assert "skipping path outside traversal root" in capsys.readouterr().err
    # Oversized single record raises ParserError cleanly
    oversized = io.StringIO(("a" * (MAX_STREAM_RECORD_BYTES + 16)) + "\n")
    with pytest.raises(ParserError, match="exceeds maximum size"):
        list(
            ingest_from_file(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    from_file="-",
                    sort_by=SortKey.NONE,
                ),
                input_stream=oversized,
            ),
        )
