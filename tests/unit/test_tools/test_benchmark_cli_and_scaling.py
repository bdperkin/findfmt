"""Unit tests for benchmark CLI flows, RSS/sink helpers, and traversal scaling invariants."""

from __future__ import annotations

import io
import json
import os
import runpy
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from tools.benchmark import (
    BenchmarkMetric,
    BenchmarkReport,
    _collect_metrics,
    _NullSink,
    build_parser,
    get_peak_rss_mb,
    load_baseline_report,
    main,
    measure_traversal,
    save_baseline_report,
)

from findfmt.classifier import classify_file
from findfmt.models import TraversalConfig
from findfmt.traversal import find_files

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_main_cli_flows(tmp_path: Path) -> None:
    """Test full CLI main entry point execution flows."""
    # 1. Nonexistent target directory returns 1
    ret = main(["--target-dir", str(tmp_path / "does_not_exist")])
    assert ret == 1
    # 2. Synthetic small run with --json
    captured = io.StringIO()
    with patch("sys.stdout", captured):
        ret = main(["--tier", "small", "--files", "10", "--json"])

    assert ret == 0
    assert '"tier": "small"' in captured.getvalue()
    # 3. Save baseline
    base_file = tmp_path / "base.json"
    ret = main(["--tier", "small", "--files", "10", "--save-baseline", str(base_file)])
    assert ret == 0
    assert base_file.exists()
    # 4. Compare with missing baseline file returns 1
    ret = main(
        [
            "--tier",
            "small",
            "--files",
            "10",
            "--baseline",
            str(tmp_path / "missing.json"),
        ],
    )
    assert ret == 1
    # 5. Compare with baseline and no regression returns 0
    cli_args = ["--tier", "small", "--files", "10", "--baseline", str(base_file)]
    assert main([*cli_args, "--threshold", "99.9"]) == 0
    # 6. Compare with baseline and forced regression
    fast_metric = BenchmarkMetric(
        "small",
        "/p",
        100,
        10,
        0.0001,
        10000000.0,
        1000000.0,
        0.01,
        1024,
        0.1,
    )
    fast_base = BenchmarkReport(
        "2026-10-14T00:00:00Z",
        "0.5.1",
        "3.13.0",
        "Linux",
        42,
        [fast_metric],
    )
    save_baseline_report(fast_base, base_file)
    assert main([*cli_args, "--threshold", "5.0"]) == 1


def test_main_dunder_main() -> None:
    """Verify execution via python -m tools.benchmark."""
    sys.modules.pop("tools.benchmark", None)
    with (
        patch.object(sys, "argv", ["benchmark", "--tier", "small", "--files", "5"]),
        patch("sys.exit") as mock_exit,
    ):
        runpy.run_module("tools.benchmark", run_name="__main__")
        mock_exit.assert_called_with(0)


def test_null_sink() -> None:
    """Verify _NullSink discard semantics and latency tracking."""
    sink = _NullSink()
    assert sink.first_write_time is None
    assert sink.write_count == 0
    assert sink.write("") == 0
    assert sink.first_write_time is None
    assert sink.write_count == 1
    assert sink.write("sample line\n") == len("sample line\n")
    assert sink.first_write_time is not None
    assert sink.write_count == 2
    first_time = sink.first_write_time
    sink.writelines(["line 1\n", "line 2\n"])
    assert sink.write_count == 4
    assert sink.first_write_time == first_time


def test_get_peak_rss_mb() -> None:
    """Verify RSS extraction across Linux, macOS, Windows, and error handling."""
    # When resource is None
    with patch.dict(get_peak_rss_mb.__globals__, {"resource": None}):
        assert get_peak_rss_mb() == 0.0

    mock_res = MagicMock()
    mock_res.RUSAGE_SELF = 0
    mock_res.getrusage.return_value.ru_maxrss = 102400.0
    # Linux platform simulation (divided by 1024)
    with (
        patch.dict(get_peak_rss_mb.__globals__, {"resource": mock_res}),
        patch("sys.platform", "linux"),
    ):
        assert get_peak_rss_mb() == 100.0
    # macOS platform simulation (divided by 1024^2)
    with (
        patch.dict(get_peak_rss_mb.__globals__, {"resource": mock_res}),
        patch("sys.platform", "darwin"),
    ):
        assert round(get_peak_rss_mb(), 4) == round(102400.0 / (1024.0 * 1024.0), 4)
    # Exception tolerance (OSError)
    mock_err = MagicMock()
    mock_err.RUSAGE_SELF = 0
    mock_err.getrusage.side_effect = OSError("Resource error")
    with patch.dict(get_peak_rss_mb.__globals__, {"resource": mock_err}):
        assert get_peak_rss_mb() == 0.0
    # Exception tolerance (AttributeError)
    mock_attr_err = MagicMock()
    mock_attr_err.RUSAGE_SELF = 0
    mock_attr_err.getrusage.side_effect = AttributeError("No attribute")
    with patch.dict(get_peak_rss_mb.__globals__, {"resource": mock_attr_err}):
        assert get_peak_rss_mb() == 0.0
    # Real call on current platform
    assert get_peak_rss_mb() >= 0.0


def test_measure_traversal_formats_and_tags(tmp_path: Path) -> None:
    """Verify measurement with formatters and tag classification."""
    (tmp_path / "test.py").write_text("#!/usr/bin/env python3\nprint(1)\n")
    for fmt in ("text", "jsonl", "tsv", "csv", "json", "tree", "table"):
        metric = measure_traversal(
            tmp_path,
            f"test_{fmt}",
            runs=1,
            warmup=0,
            output_format=fmt,
            show_tags=True,
        )
        assert metric.files_count == 1
        assert metric.duration_seconds > 0


def test_baseline_load_backwards_compatible(tmp_path: Path) -> None:
    """Verify loading baseline reports that lack peak_rss_mb."""
    legacy_json = tmp_path / "legacy_baseline.json"
    legacy_json.write_text(
        json.dumps(
            {
                "timestamp": "2026-10-14T00:00:00Z",
                "findfmt_version": "0.5.1",
                "python_version": "3.13.0",
                "platform": "Linux-x86_64",
                "seed": 42,
                "metrics": [
                    {
                        "tier": "small",
                        "target_path": "/tmp/test",
                        "files_count": 10,
                        "dirs_count": 2,
                        "duration_seconds": 0.05,
                        "files_per_sec": 200.0,
                        "dirs_per_sec": 40.0,
                        "first_file_latency_ms": 1.5,
                        "peak_memory_bytes": 1048576,
                        "peak_memory_mb": 1.0,
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    metrics = load_baseline_report(legacy_json)
    assert len(metrics) == 1
    assert metrics[0].peak_rss_mb == 0.0


def test_collect_metrics_topologies_and_formats() -> None:
    """Test CLI metrics collection with topology=all and format=all."""
    parser = build_parser()
    args = parser.parse_args(
        ["--tier", "small", "--topology", "all", "--format", "all", "--files", "5"],
    )
    metrics, cleanups = _collect_metrics(args)
    # 4 topologies * 8 formats = 32 combinations
    assert len(metrics) == 32
    for td in cleanups:
        td.cleanup()


def test_classify_uses_cached_stat(tmp_path: Path, mocker: MockerFixture) -> None:
    """Verify per-file classification uses <= 1 os.stat and 0 Path.is_dir/os.access calls."""
    files = [tmp_path / f"sample_{i}.py" for i in range(5)]
    for f in files:
        f.write_text("print('ok')\n", encoding="utf-8")

    stat_spy = mocker.spy(os, "stat")
    access_spy = mocker.spy(os, "access")
    is_dir_spy = mocker.spy(Path, "is_dir")
    for f in files:
        info = classify_file(f, root_path=tmp_path)
        assert "python" in info.tags

    assert stat_spy.call_count <= len(files)
    assert access_spy.call_count == 0
    assert is_dir_spy.call_count == 0


@pytest.mark.parametrize("depth", [5, 10, 20])
def test_prune_scandir_calls_linear(
    tmp_path: Path,
    mocker: MockerFixture,
    depth: int,
) -> None:
    """Verify --prune os.scandir call count scales linearly with depth and classifies once."""
    curr = tmp_path
    for i in range(depth):
        curr = curr / f"d_{i:02d}"
        curr.mkdir()

    (curr / "leaf.py").write_text("x = 1\n", encoding="utf-8")
    scandir_spy = mocker.spy(os, "scandir")
    classify_spy = mocker.spy(
        sys.modules["findfmt.traversal.boundaries"],
        "classify_file",
    )
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        prune_empty=True,
        include_tags=frozenset({"python"}),
    )
    results = list(find_files(cfg))
    assert len(results) == 1
    assert scandir_spy.call_count <= 2 * (depth + 1)
    assert classify_spy.call_count == 1
