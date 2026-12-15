"""Scenario preparation and synthetic tree allocation helpers for findfmt benchmarks."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from tools.benchmark_topologies import generate_synthetic_tree

if TYPE_CHECKING:
    import argparse

__all__ = [
    "ALL_FORMATS",
    "ALL_TIERS",
    "ALL_TOPOLOGIES",
    "TIER_FILE_COUNTS",
    "build_tier_labels",
    "prepare_compare_scenarios",
]
ALL_TIERS: tuple[str, ...] = ("small", "medium", "monorepo")
ALL_TOPOLOGIES: tuple[str, ...] = ("standard", "flat", "deep", "real-world")
ALL_FORMATS: tuple[str, ...] = (
    "traversal",
    "text",
    "jsonl",
    "tsv",
    "csv",
    "json",
    "tree",
    "table",
)
TIER_FILE_COUNTS: dict[str, int] = {"small": 800, "medium": 12_000, "monorepo": 100_000}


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


def prepare_compare_scenarios(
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
            root_path = _allocate_compare_tree(
                tier,
                top,
                keep_temp=args.keep_temp,
                cleanups=cleanups,
            )
            generate_synthetic_tree(
                root_path,
                target_files,
                seed=args.seed,
                topology=top,
            )
            scenarios.append(
                (
                    root_path,
                    build_tier_labels(tier, top, selected_topologies, selected_formats),
                ),
            )

    return scenarios
