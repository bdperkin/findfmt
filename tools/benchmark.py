"""findfmt automated performance benchmarking harness tracking throughput and memory."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

try:
    from tools.benchmark_backends import (
        ALL_FORMATS,
        ALL_TIERS,
        ALL_TOPOLOGIES,
        TIER_FILE_COUNTS,
        VALID_BACKENDS,
        BackendUnavailableError,
        is_native_rust_find_available,
        resolve_find_files_backend,
        run_compare_mode,
    )
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.benchmark_backends import (
        ALL_FORMATS,
        ALL_TIERS,
        ALL_TOPOLOGIES,
        TIER_FILE_COUNTS,
        VALID_BACKENDS,
        BackendUnavailableError,
        is_native_rust_find_available,
        resolve_find_files_backend,
        run_compare_mode,
    )

from tools.benchmark_backends import build_tier_labels
from tools.benchmark_cli import (
    DEFAULT_RUNS,
    _emit_report_and_check_regressions,
    _handle_compare_output,
    _handle_output,
    _load_comparisons,
    build_parser,
)
from tools.benchmark_models import (
    BackendComparisonReport,
    BackendComparisonRow,
    BenchmarkMetric,
    BenchmarkReport,
    ComparisonRow,
    compute_backend_comparisons,
    compute_comparisons,
    load_baseline_report,
    save_baseline_report,
)
from tools.benchmark_render import (
    render_backend_comparison_table,
    render_comparison_table,
    render_metrics_table,
)
from tools.benchmark_runner import (
    _NullSink,
    _run_single_traversal,
    get_peak_rss_mb,
    measure_traversal,
)
from tools.benchmark_topologies import DEFAULT_SEED, generate_synthetic_tree

from findfmt.exceptions import FindFmtError

if TYPE_CHECKING:
    import argparse

__all__ = [
    "DEFAULT_RUNS",
    "DEFAULT_SEED",
    "TIER_FILE_COUNTS",
    "VALID_BACKENDS",
    "BackendComparisonReport",
    "BackendComparisonRow",
    "BackendUnavailableError",
    "BenchmarkMetric",
    "BenchmarkReport",
    "ComparisonRow",
    "_NullSink",
    "_collect_metrics",
    "_emit_report_and_check_regressions",
    "_handle_compare_output",
    "_handle_output",
    "_load_comparisons",
    "_run_single_traversal",
    "build_parser",
    "compute_backend_comparisons",
    "compute_comparisons",
    "generate_synthetic_tree",
    "get_peak_rss_mb",
    "is_native_rust_find_available",
    "load_baseline_report",
    "main",
    "measure_traversal",
    "render_backend_comparison_table",
    "render_comparison_table",
    "render_metrics_table",
    "resolve_find_files_backend",
    "run_compare_mode",
    "save_baseline_report",
]


def _measure_custom_target(
    target: Path,
    selected_formats: list[str],
    args: argparse.Namespace,
    backend_choice: str,
) -> list[BenchmarkMetric]:
    """Run benchmark formats against a user-supplied target directory."""
    if not target.exists():
        sys.stderr.write(f"Error: Target directory does not exist: {target}\n")
        return []

    return [
        measure_traversal(
            target,
            tier_name=f"custom [{fmt}]" if len(selected_formats) > 1 else "custom",
            runs=args.runs,
            warmup=args.warmup,
            tag_filter=args.tag,
            output_format=fmt,
            show_tags=args.show_tags,
            backend=backend_choice,
            classifiers=getattr(args, "classifier", None),
        )
        for fmt in selected_formats
    ]


def _allocate_tree_dir(
    tier: str,
    top: str,
    *,
    keep_temp: bool,
    cleanups: list[tempfile.TemporaryDirectory[str]],
) -> Path:
    """Allocate an ephemeral or preserved synthetic benchmark directory."""
    if keep_temp:  # mkdtemp has no finalizer, so the tree survives (#489)
        root_path = Path(tempfile.mkdtemp(prefix=f"findfmt_bench_{tier}_{top}_"))
        sys.stderr.write(f"Keeping benchmark tree: {root_path}\n")
        return root_path

    td = tempfile.TemporaryDirectory(prefix=f"findfmt_bench_{tier}_{top}_")
    cleanups.append(td)
    return Path(td.name)


def _collect_metrics(
    args: argparse.Namespace,
) -> tuple[list[BenchmarkMetric], list[tempfile.TemporaryDirectory[str]]]:
    """Execute benchmark measurements across selected targets, topologies, or tiers."""
    backend_choice = str(getattr(args, "backend", "auto"))
    selected_formats = list(ALL_FORMATS) if args.format == "all" else [str(args.format)]
    if args.target_dir is not None:
        return (
            _measure_custom_target(
                args.target_dir.resolve(),
                selected_formats,
                args,
                backend_choice,
            ),
            [],
        )

    selected_tiers = list(ALL_TIERS) if args.tier == "all" else [str(args.tier)]
    selected_topologies = list(ALL_TOPOLOGIES) if args.topology == "all" else [str(args.topology)]
    cleanups: list[tempfile.TemporaryDirectory[str]] = []
    metrics: list[BenchmarkMetric] = []
    for top in selected_topologies:
        for tier in selected_tiers:
            target_files = args.files if args.files is not None else TIER_FILE_COUNTS[tier]
            root_path = _allocate_tree_dir(
                tier,
                top,
                keep_temp=args.keep_temp,
                cleanups=cleanups,
            )
            _, total_dirs = generate_synthetic_tree(
                root_path,
                target_files,
                seed=args.seed,
                topology=top,
            )
            for fmt, tier_label in build_tier_labels(
                tier,
                top,
                selected_topologies,
                selected_formats,
            ):
                metrics.append(
                    measure_traversal(
                        root_path,
                        tier_name=tier_label,
                        runs=args.runs,
                        warmup=args.warmup,
                        tag_filter=args.tag,
                        total_dirs=total_dirs,
                        output_format=fmt,
                        show_tags=args.show_tags,
                        backend=backend_choice,
                        classifiers=getattr(args, "classifier", None),
                    ),
                )

    return metrics, cleanups


def _run_compare_cli(args: argparse.Namespace) -> int:
    """Execute side-by-side Rust vs. Python comparison mode."""
    if (args.baseline, args.save_baseline, args.threshold) != (None, None, None):
        sys.stderr.write(
            "Error: --baseline, --save-baseline, and --threshold are not supported with --backend compare.\n",
        )
        return 2

    try:
        compare_report = run_compare_mode(args)
    except (RuntimeError, FindFmtError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    if compare_report is None:
        return 1

    _handle_compare_output(compare_report, args)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Execute benchmarking harness."""
    args = build_parser().parse_args(argv)
    if args.backend == "compare":
        return _run_compare_cli(args)

    try:
        metrics, cleanups = _collect_metrics(args)
    except (BackendUnavailableError, FindFmtError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    if not metrics and args.target_dir is not None:
        return 1

    try:
        return _emit_report_and_check_regressions(args, metrics)
    finally:
        for td in cleanups:
            td.cleanup()


if __name__ == "__main__":
    sys.exit(main())
