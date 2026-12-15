"""CLI argument parser, report emission, and baseline comparison helpers for `tools/benchmark.py`."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from tools.benchmark_backends import (
    ALL_FORMATS,
    ALL_TIERS,
    ALL_TOPOLOGIES,
    VALID_BACKENDS,
)
from tools.benchmark_models import (
    BackendComparisonReport,
    BenchmarkMetric,
    BenchmarkReport,
    ComparisonRow,
    compute_comparisons,
    load_baseline_classifiers,
    load_baseline_report,
    save_baseline_report,
)
from tools.benchmark_render import (
    render_backend_comparison_table,
    render_comparison_table,
    render_metrics_table,
)
from tools.benchmark_topologies import DEFAULT_SEED

from findfmt import get_version
from findfmt.classifiers.registry import normalize_classifier_chain

DEFAULT_RUNS = 1
__all__ = [
    "DEFAULT_RUNS",
    "_emit_report_and_check_regressions",
    "_handle_compare_output",
    "_handle_output",
    "_load_comparisons",
    "build_parser",
]


def build_parser() -> argparse.ArgumentParser:
    """Construct command-line argument parser."""
    p = argparse.ArgumentParser(
        prog="benchmark",
        description="findfmt benchmark harness.",
    )
    p.add_argument(
        "--backend",
        choices=list(VALID_BACKENDS),
        default="auto",
        help="Execution backend to benchmark or 'compare' for Rust vs. Python (default: auto).",
    )
    p.add_argument("--tier", "-t", choices=[*ALL_TIERS, "all"], default="small")
    p.add_argument(
        "--topology",
        "-T",
        choices=[*ALL_TOPOLOGIES, "all"],
        default="standard",
        help="Filesystem hierarchy topology to benchmark (default: standard).",
    )
    p.add_argument(
        "--format",
        "-F",
        choices=[*ALL_FORMATS, "all"],
        default="traversal",
        help="Output formatter to benchmark (default: traversal).",
    )
    p.add_argument(
        "--list-tags",
        "--show-tags",
        dest="show_tags",
        action="store_true",
        help="Measure MIME and tag classification overhead.",
    )
    p.add_argument("--target-dir", "-d", type=Path)
    p.add_argument("--files", "-f", type=int)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--runs", "-r", type=int, default=DEFAULT_RUNS)
    p.add_argument("--warmup", type=int, default=0)
    p.add_argument("--tag", type=str)
    p.add_argument(
        "--classifier",
        "-C",
        type=str,
        default=None,
        help="Classifier backend or comma-separated priority chain (e.g. identify, mime_guess).",
    )
    p.add_argument("--baseline", "-b", type=Path)
    p.add_argument("--save-baseline", type=Path)
    p.add_argument("--threshold", type=float)
    p.add_argument("--json", action="store_true")
    p.add_argument("--output", "-o", type=Path)
    p.add_argument("--keep-temp", action="store_true")
    return p


def _handle_output(
    report: BenchmarkReport,
    comparisons: list[ComparisonRow],
    args: argparse.Namespace,
) -> None:
    """Output formatted tables or JSON output to destination."""
    if not (args.json or args.output is not None):
        render_metrics_table(report.metrics)
        if comparisons:
            render_comparison_table(comparisons)

        return

    out_dict = report.to_dict()
    if comparisons:
        out_dict["comparisons"] = [c.to_dict() for c in comparisons]

    json_str = json.dumps(out_dict, indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(json_str, encoding="utf-8")

    if args.json:
        sys.stdout.write(json_str)


def _handle_compare_output(
    report: BackendComparisonReport,
    args: argparse.Namespace,
) -> None:
    """Output side-by-side backend comparison table or JSON report."""
    if not (args.json or args.output is not None):
        render_backend_comparison_table(
            report.comparisons,
            rust_backend_status=report.rust_backend_status,
        )
        return

    json_str = json.dumps(report.to_dict(), indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(json_str, encoding="utf-8")

    if args.json:
        sys.stdout.write(json_str)


def _load_comparisons(
    baseline_path: Path | None,
    metrics: list[BenchmarkMetric],
    threshold_pct: float | None,
    current_classifiers: tuple[str, ...] = ("identify",),
) -> list[ComparisonRow] | None:
    """Load baseline metrics and compute deltas, returning None on missing or mismatched baseline."""
    if baseline_path is None:
        return []

    if not baseline_path.exists():
        sys.stderr.write(f"Error: Baseline file not found: {baseline_path}\n")
        return None

    base_classifiers = load_baseline_classifiers(baseline_path)
    if base_classifiers != current_classifiers:
        sys.stderr.write(
            f"Error: Baseline classifier chain {list(base_classifiers)} "
            f"does not match current chain {list(current_classifiers)}.\n",
        )
        return None

    base_metrics = load_baseline_report(baseline_path)
    return compute_comparisons(base_metrics, metrics, threshold_pct=threshold_pct)


def _emit_report_and_check_regressions(
    args: argparse.Namespace,
    metrics: list[BenchmarkMetric],
) -> int:
    """Build BenchmarkReport, compare against baseline if given, and emit formatted output."""
    current_classifiers = normalize_classifier_chain(getattr(args, "classifier", None))
    active_backend = metrics[0].backend if metrics else str(args.backend)
    report = BenchmarkReport(
        datetime.now(UTC).isoformat(),
        get_version(),
        platform.python_version(),
        f"{platform.system()}-{platform.machine()}",
        args.seed,
        metrics,
        backend=active_backend,
        classifiers=current_classifiers,
    )
    comparisons = _load_comparisons(
        args.baseline,
        metrics,
        args.threshold,
        current_classifiers,
    )
    if comparisons is None:
        return 1

    if args.save_baseline is not None:
        save_baseline_report(report, args.save_baseline)

    _handle_output(report, comparisons, args)
    if any(c.regressed for c in comparisons):
        sys.stderr.write("Error: Performance regression detected!\n")
        return 1

    return 0
