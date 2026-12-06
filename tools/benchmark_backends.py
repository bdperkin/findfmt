"""Backend resolution and subprocess-isolated comparison runner for findfmt benchmarks."""

from __future__ import annotations

import dataclasses
import importlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tools.benchmark_models import (
    BackendComparisonReport,
    BenchmarkMetric,
    compute_backend_comparisons,
)
from tools.benchmark_topologies import generate_synthetic_tree

from findfmt import _fallback, core, get_version
from findfmt.classifiers.protocol import BUILTIN_CLASSIFIERS
from findfmt.classifiers.registry import has_python_only_classifiers, normalize_classifier_chain

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Iterable

    from findfmt.models import FileInfo, TraversalConfig

    FindFilesFn = Callable[[TraversalConfig], Iterable[FileInfo]]

__all__ = [
    "ALL_FORMATS",
    "ALL_TIERS",
    "ALL_TOPOLOGIES",
    "TIER_FILE_COUNTS",
    "VALID_BACKENDS",
    "BackendUnavailableError",
    "is_native_rust_find_available",
    "resolve_find_files_backend",
    "run_compare_mode",
]

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_SCRIPT = Path(__file__).resolve().with_name("benchmark.py")

VALID_BACKENDS: tuple[str, ...] = ("auto", "rust", "python", "compare")
ALL_TIERS: tuple[str, ...] = ("small", "medium", "monorepo")
ALL_TOPOLOGIES: tuple[str, ...] = ("standard", "flat", "deep", "real-world")
ALL_FORMATS: tuple[str, ...] = ("traversal", "text", "jsonl", "tsv", "csv", "json", "tree", "table")
TIER_FILE_COUNTS: dict[str, int] = {"small": 800, "medium": 12_000, "monorepo": 100_000}


class BackendUnavailableError(RuntimeError):
    """Raised when an explicitly requested native benchmark backend is unavailable."""


def _load_rust_find() -> FindFilesFn | None:
    """Return findfmt._rust_ext.find_files when enabled and callable, else None."""
    if not core.is_rust_extension_loaded():
        return None

    try:
        rust_ext = importlib.import_module("findfmt._rust_ext")
    except ImportError:
        return None

    candidate = getattr(rust_ext, "find_files", None)
    return cast("FindFilesFn", candidate) if callable(candidate) else None


def is_native_rust_find_available() -> bool:
    """Return True when findfmt._rust_ext is enabled and exports a callable find_files."""
    return _load_rust_find() is not None


def resolve_find_files_backend(backend: str) -> tuple[str, FindFilesFn]:
    """Resolve backend identifier ('auto', 'rust', 'python') to (label, find_files_callable)."""
    if backend == "python":
        return "python", _fallback.find_files

    if backend == "auto":
        return core.get_active_backend(), core.find_files

    if backend == "rust":
        rust_find = _load_rust_find()
        if rust_find is None:
            msg = (
                "Native Rust backend (findfmt._rust_ext.find_files) is unavailable or disabled "
                "via FINDFMT_NO_EXTENSIONS."
            )
            raise BackendUnavailableError(msg)

        return "rust", rust_find

    msg = f"Unsupported benchmark backend: {backend!r}"
    raise ValueError(msg)


def _build_subprocess_cmd(
    target_dir: Path,
    backend: str,
    output_format: str,
    args: argparse.Namespace,
) -> list[str]:
    """Construct child subprocess CLI arguments for an isolated benchmark run."""
    cmd = [
        sys.executable,
        str(BENCHMARK_SCRIPT),
        "--backend",
        backend,
        "--target-dir",
        str(target_dir),
        "--format",
        output_format,
        "--runs",
        str(args.runs),
        "--warmup",
        str(args.warmup),
        "--json",
    ]
    if args.show_tags:
        cmd.append("--list-tags")

    if args.tag:
        cmd.extend(["--tag", str(args.tag)])

    classifier_arg = getattr(args, "classifier", None)
    if classifier_arg is not None:
        cmd.extend(["--classifier", str(classifier_arg)])

    return cmd


def _measure_scenario_subprocess(
    target_dir: Path,
    backend: str,
    fmt_pair: tuple[str, str],
    backend_label: str,
    args: argparse.Namespace,
) -> list[BenchmarkMetric]:
    """Run benchmark in a fresh child subprocess to isolate OS ru_maxrss per backend and format."""
    output_format, tier_label = fmt_pair
    env = os.environ.copy()
    existing_py_path = env.get("PYTHONPATH", "")
    repo_str = str(REPO_ROOT)
    env["PYTHONPATH"] = f"{repo_str}{os.pathsep}{existing_py_path}" if existing_py_path else repo_str

    proc = subprocess.run(
        _build_subprocess_cmd(target_dir, backend, output_format, args),
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        msg = f"Subprocess benchmark failed for backend '{backend}': {detail}"
        raise RuntimeError(msg)

    try:
        payload = json.loads(proc.stdout)
        raw_metrics = payload["metrics"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        msg = f"Invalid JSON output from subprocess benchmark for backend '{backend}': {exc}"
        raise RuntimeError(msg) from exc

    parsed: list[BenchmarkMetric] = []
    for item in raw_metrics:
        item.setdefault("peak_rss_mb", 0.0)
        item.setdefault("backend", backend_label)
        metric = BenchmarkMetric(**item)
        parsed.append(dataclasses.replace(metric, tier=tier_label, backend=backend_label))

    return parsed


def build_tier_labels(
    tier: str,
    top: str,
    selected_topologies: list[str],
    selected_formats: list[str],
) -> list[tuple[str, str]]:
    """Build (format, display_tier) pairs for synthetic topology benchmark runs."""
    pairs: list[tuple[str, str]] = []
    for fmt in selected_formats:
        parts = [tier]
        if len(selected_topologies) > 1 or top != "standard":
            parts.append(top)

        if len(selected_formats) > 1 or fmt != "traversal":
            parts.append(fmt)

        pairs.append((fmt, " ".join(parts)))

    return pairs


def _allocate_compare_tree(
    tier: str,
    top: str,
    *,
    keep_temp: bool,
    cleanups: list[tempfile.TemporaryDirectory[str]],
) -> Path:
    """Allocate a synthetic benchmark tree directory for compare mode."""
    if keep_temp:
        root_path = Path(tempfile.mkdtemp(prefix=f"findfmt_bench_{tier}_{top}_"))
        sys.stderr.write(f"Keeping benchmark tree: {root_path}\n")
        return root_path

    td = tempfile.TemporaryDirectory(prefix=f"findfmt_bench_{tier}_{top}_")
    cleanups.append(td)
    return Path(td.name)


def _prepare_compare_scenarios(
    args: argparse.Namespace,
    selected_formats: list[str],
    cleanups: list[tempfile.TemporaryDirectory[str]],
) -> list[tuple[Path, list[tuple[str, str]]]] | None:
    """Create or resolve target trees and (format, label) pairs for compare mode."""
    if args.target_dir is not None:
        target = args.target_dir.resolve()
        if not target.exists():
            sys.stderr.write(f"Error: Target directory does not exist: {target}\n")
            return None

        label_fmt = len(selected_formats) > 1
        custom_pairs = [(fmt, f"custom [{fmt}]" if label_fmt else "custom") for fmt in selected_formats]
        return [(target, custom_pairs)]

    scenarios: list[tuple[Path, list[tuple[str, str]]]] = []
    selected_tiers = list(ALL_TIERS) if args.tier == "all" else [str(args.tier)]
    selected_topologies = list(ALL_TOPOLOGIES) if args.topology == "all" else [str(args.topology)]
    for top in selected_topologies:
        for tier in selected_tiers:
            target_files = args.files if args.files is not None else TIER_FILE_COUNTS[tier]
            root_path = _allocate_compare_tree(tier, top, keep_temp=args.keep_temp, cleanups=cleanups)
            generate_synthetic_tree(root_path, target_files, seed=args.seed, topology=top)
            scenarios.append((root_path, build_tier_labels(tier, top, selected_topologies, selected_formats)))

    return scenarios


def _resolve_compare_rust_target(normalized_classifiers: tuple[str, ...]) -> tuple[str, str, str]:
    """Resolve `(sub_backend, status, metric_label)` for the Rust side of compare mode."""
    custom_names = [name for name in normalized_classifiers if name not in BUILTIN_CLASSIFIERS]
    if custom_names:
        msg = (
            f"Process-local custom classifiers {custom_names} cannot be transferred to "
            "isolated compare-mode subprocesses."
        )
        raise RuntimeError(msg)

    python_only_chain = has_python_only_classifiers(normalized_classifiers)
    if is_native_rust_find_available() and not python_only_chain:
        return "rust", "native", "rust"

    reason = (
        f"classifier chain {list(normalized_classifiers)} delegates to pure-Python"
        if python_only_chain
        else "findfmt._rust_ext.find_files is not available"
    )
    sys.stderr.write(
        f"Warning: {reason}; measuring findfmt.core gateway fallback against _fallback.\n",
    )
    return "auto", "fallback", "rust (fallback)"


def run_compare_mode(args: argparse.Namespace) -> BackendComparisonReport | None:
    """Run side-by-side Rust vs. Python benchmarks across selected scenarios in isolated subprocesses."""
    normalized_classifiers = normalize_classifier_chain(getattr(args, "classifier", None))
    selected_formats = list(ALL_FORMATS) if args.format == "all" else [str(args.format)]
    rust_sub_backend, rust_status, rust_metric_label = _resolve_compare_rust_target(normalized_classifiers)

    cleanups: list[tempfile.TemporaryDirectory[str]] = []
    try:
        scenarios = _prepare_compare_scenarios(args, selected_formats, cleanups)
        if scenarios is None:
            return None

        python_metrics: list[BenchmarkMetric] = []
        rust_metrics: list[BenchmarkMetric] = []
        for scenario_path, fmt_pairs in scenarios:
            for fmt_pair in fmt_pairs:
                python_metrics.extend(
                    _measure_scenario_subprocess(scenario_path, "python", fmt_pair, "python", args),
                )
                rust_metrics.extend(
                    _measure_scenario_subprocess(
                        scenario_path,
                        rust_sub_backend,
                        fmt_pair,
                        rust_metric_label,
                        args,
                    ),
                )

        comparisons = compute_backend_comparisons(
            python_metrics,
            rust_metrics,
            rust_backend_status=rust_status,
        )
        return BackendComparisonReport(
            timestamp=datetime.now(UTC).isoformat(),
            findfmt_version=get_version(),
            python_version=platform.python_version(),
            platform=f"{platform.system()}-{platform.machine()}",
            seed=args.seed,
            rust_backend_status=rust_status,
            measured_in="subprocess",
            python_metrics=python_metrics,
            rust_metrics=rust_metrics,
            comparisons=comparisons,
            classifiers=normalized_classifiers,
        )
    finally:
        for td in cleanups:
            td.cleanup()
