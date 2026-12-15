"""Unit tests for tools/benchmark.py performance benchmarking harness."""

from __future__ import annotations

import io
import json
from typing import TYPE_CHECKING
from unittest.mock import patch

from rich.console import Console
from tools.benchmark import (
    DEFAULT_SEED,
    BenchmarkMetric,
    BenchmarkReport,
    ComparisonRow,
    _collect_metrics,
    _handle_output,
    _run_single_traversal,
    build_parser,
    compute_comparisons,
    load_baseline_report,
    measure_traversal,
    render_comparison_table,
    render_metrics_table,
    save_baseline_report,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_data_model_conversions():
    """Verify serialization methods for BenchmarkMetric, BenchmarkReport, and ComparisonRow."""
    metric = BenchmarkMetric(
        "small",
        "/tmp/test",
        10,
        2,
        0.05,
        200.0,
        40.0,
        1.5,
        1048576,
        1.0,
    )
    metric_dict = metric.to_dict()
    assert metric_dict["tier"] == "small"
    assert metric_dict["files_count"] == 10
    report = BenchmarkReport(
        "2026-10-14T00:00:00Z",
        "0.5.1",
        "3.13.0",
        "Linux",
        42,
        [metric],
    )
    report_dict = report.to_dict()
    assert report_dict["findfmt_version"] == "0.5.1"
    assert len(report_dict["metrics"]) == 1
    row = ComparisonRow(
        "small",
        180.0,
        200.0,
        11.11,
        2.0,
        1.5,
        -25.0,
        1.2,
        1.0,
        -16.67,
        regressed=False,
    )
    row_dict = row.to_dict()
    assert row_dict["regressed"] is False
    assert row_dict["throughput_delta_pct"] == 11.11


def test_run_single_traversal_empty_and_populated(tmp_path: Path):
    """Test single traversal execution with and without files."""
    # Empty dir
    metric_empty = _run_single_traversal(tmp_path, "empty", total_dirs=0)
    assert metric_empty.files_count == 0
    assert metric_empty.first_file_latency_ms == 0.0
    # Populated dir
    (tmp_path / "test.py").write_text("print('hi')\n")
    metric_pop = _run_single_traversal(
        tmp_path,
        "pop",
        tag_filter="python",
        total_dirs=1,
    )
    assert metric_pop.files_count == 1
    assert metric_pop.first_file_latency_ms >= 0.0
    assert metric_pop.files_per_sec > 0.0


def test_measure_traversal_warmup_and_runs(tmp_path: Path):
    """Test measure_traversal multi-run averaging and warmup iterations."""
    (tmp_path / "sample.py").write_text("x = 1\n")
    metric = measure_traversal(tmp_path, "bench", runs=2, warmup=1, total_dirs=None)
    assert metric.tier == "bench"
    assert metric.files_count == 1
    assert metric.duration_seconds > 0


def test_compute_comparisons():
    """Verify comparison deltas and regression detection."""
    base = [
        BenchmarkMetric("small", "/p1", 100, 10, 0.1, 1000.0, 100.0, 10.0, 1000, 1.0),
        BenchmarkMetric("zeros", "/p2", 0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0),
    ]
    curr = [
        BenchmarkMetric("small", "/p1", 100, 10, 0.1, 800.0, 100.0, 12.0, 1200, 1.2),
        BenchmarkMetric("zeros", "/p2", 0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0),
        BenchmarkMetric("unknown", "/p3", 10, 1, 0.01, 100.0, 10.0, 1.0, 100, 0.1),
    ]
    # Without threshold
    rows = compute_comparisons(base, curr, threshold_pct=None)
    assert len(rows) == 2
    r_small = rows[0]
    assert r_small.tier == "small"
    assert r_small.throughput_delta_pct == -20.0
    assert r_small.regressed is False
    r_zeros = rows[1]
    assert r_zeros.throughput_delta_pct == 0.0
    assert r_zeros.latency_delta_pct == 0.0
    assert r_zeros.memory_delta_pct == 0.0
    # With threshold 15% (small regressed by 20%, so regressed=True)
    rows_thresh = compute_comparisons(base, curr, threshold_pct=15.0)
    assert rows_thresh[0].regressed is True
    # With threshold 25% (20% is within 25%, so regressed=False)
    rows_thresh2 = compute_comparisons(base, curr, threshold_pct=25.0)
    assert rows_thresh2[0].regressed is False


def test_baseline_save_and_load(tmp_path: Path):
    """Test saving and loading baseline JSON reports."""
    metric = BenchmarkMetric("small", "/t", 50, 5, 0.05, 1000.0, 100.0, 2.0, 1024, 0.5)
    report = BenchmarkReport(
        timestamp="2026-10-14T00:00:00Z",
        findfmt_version="0.5.1",
        python_version="3.13.0",
        platform="Linux-x86_64",
        seed=DEFAULT_SEED,
        metrics=[metric],
    )
    baseline_file = tmp_path / "baseline.json"
    save_baseline_report(report, baseline_file)
    assert baseline_file.exists()
    loaded_metrics = load_baseline_report(baseline_file)
    assert len(loaded_metrics) == 1
    assert loaded_metrics[0].tier == "small"
    assert loaded_metrics[0].files_per_sec == 1000.0


def test_render_tables():
    """Test console table rendering for metrics and comparisons."""
    metric = BenchmarkMetric("small", "/p", 10, 2, 0.01, 1000.0, 200.0, 1.5, 512, 0.5)
    row_pos = ComparisonRow(
        "small",
        900.0,
        1000.0,
        11.1,
        2.0,
        1.5,
        -25.0,
        0.6,
        0.5,
        -16.7,
        regressed=False,
    )
    row_neg = ComparisonRow(
        "med",
        1200.0,
        1000.0,
        -16.7,
        1.0,
        2.0,
        100.0,
        0.5,
        0.7,
        40.0,
        regressed=True,
    )
    str_io = io.StringIO()
    console = Console(file=str_io, force_terminal=False)
    render_metrics_table([metric], console=console)
    render_comparison_table([row_pos, row_neg], console=console)
    output = str_io.getvalue()
    assert "findfmt Traversal Performance Benchmarks" in output
    assert "findfmt Performance Baseline Comparison" in output
    assert "small" in output


def test_build_parser():
    """Verify CLI parser construction and argument defaults."""
    parser = build_parser()
    args = parser.parse_args(["--tier", "medium", "--runs", "3", "--threshold", "10.0"])
    assert args.tier == "medium"
    assert args.runs == 3
    assert args.threshold == 10.0
    assert args.seed == DEFAULT_SEED


def test_collect_metrics_target_dir(tmp_path: Path):
    """Test metric collection against an existing and nonexistent target directory."""
    parser = build_parser()
    # Nonexistent
    args_bad = parser.parse_args(["--target-dir", str(tmp_path / "nonexistent")])
    m_bad, _ = _collect_metrics(args_bad)
    assert len(m_bad) == 0
    # Exists
    (tmp_path / "file.py").write_text("print(1)\n")
    args_good = parser.parse_args(["--target-dir", str(tmp_path)])
    m_good, _ = _collect_metrics(args_good)
    assert len(m_good) == 1
    assert m_good[0].tier == "custom"


def test_collect_metrics_all_tiers():
    """Test metric collection for all tiers with small file count."""
    parser = build_parser()
    args = parser.parse_args(["--tier", "all", "--files", "5"])
    metrics, cleanups = _collect_metrics(args)
    assert len(metrics) == 3
    assert [m.tier for m in metrics] == ["small", "medium", "monorepo"]
    for td in cleanups:
        td.cleanup()


def test_handle_output_json_and_file(tmp_path: Path):
    """Test JSON output formatting to stdout and output file."""
    metric = BenchmarkMetric("small", "/p", 5, 1, 0.01, 500.0, 100.0, 1.0, 1024, 0.1)
    report = BenchmarkReport(
        "2026-10-14T00:00:00Z",
        "0.5.1",
        "3.13.0",
        "Linux",
        42,
        [metric],
    )
    row = ComparisonRow(
        "small",
        500.0,
        500.0,
        0.0,
        1.0,
        1.0,
        0.0,
        0.1,
        0.1,
        0.0,
        regressed=False,
    )
    out_file = tmp_path / "out.json"
    parser = build_parser()
    # 1. Output file only (no --json)
    args_file_only = parser.parse_args(["--output", str(out_file)])
    _handle_output(report, [row], args_file_only)
    assert out_file.exists()
    # 2. JSON stdout only (no --output, no comparisons)
    args_json_only = parser.parse_args(["--json"])
    cap_json = io.StringIO()
    with patch("sys.stdout", cap_json):
        _handle_output(report, [], args_json_only)

    stdout_content = json.loads(cap_json.getvalue())
    assert stdout_content["findfmt_version"] == "0.5.1"
    assert "comparisons" not in stdout_content
    # 3. Terminal rendering without comparisons
    args_default = parser.parse_args([])
    cap_table = io.StringIO()
    with patch("sys.stdout", cap_table):
        _handle_output(report, [], args_default)
        _handle_output(report, [row], args_default)
