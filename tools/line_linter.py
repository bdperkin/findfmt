"""Enforce line length limits by file format and configuration."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pathspec

if TYPE_CHECKING:
    from collections.abc import Sequence

_repo_root = Path(__file__).resolve().parent.parent
for _extra_path in (_repo_root, _repo_root / "src"):
    if _extra_path.is_dir() and str(_extra_path) not in sys.path:
        sys.path.insert(0, str(_extra_path))

from tools.line_linter_config import (  # noqa: E402 - import after sys.path setup
    DEFAULT_EXCLUDE,
    DEFAULT_FALLBACK_THRESHOLD,
    DEFAULT_FILE_LINE_FALLBACK,
    DEFAULT_FILE_LINE_LIMITS,
    DEFAULT_INCLUDE,
    DEFAULT_LIMITS,
    TAG_FORMAT_MAPPINGS,
    LinterConfig,
    Threshold,
    Violation,
    _parse_threshold_map,
    load_config,
    resolve_file_line_threshold,
    resolve_threshold,
)

from findfmt.classifier import classify_file  # noqa: E402 - import after sys.path setup

__all__ = [
    "DEFAULT_EXCLUDE",
    "DEFAULT_FALLBACK_THRESHOLD",
    "DEFAULT_FILE_LINE_FALLBACK",
    "DEFAULT_FILE_LINE_LIMITS",
    "DEFAULT_INCLUDE",
    "DEFAULT_LIMITS",
    "TAG_FORMAT_MAPPINGS",
    "LinterConfig",
    "Threshold",
    "Violation",
    "_parse_threshold_map",
    "check_file",
    "determine_format",
    "discover_files",
    "load_config",
    "main",
    "resolve_file_line_threshold",
    "resolve_threshold",
    "run_linter",
]


def determine_format(path: Path) -> str:
    """Determine format category for a file using findfmt classification."""
    tags = classify_file(path).tags
    for fmt_name, tag_set in TAG_FORMAT_MAPPINGS:
        if tags & tag_set:
            return fmt_name

    return "default"


def _exceeded_threshold(length: int, threshold: Threshold) -> tuple[int, bool] | None:
    """Return `(active_threshold, is_error)` when `length` exceeds warning or error limits."""
    if length <= threshold.error and length <= threshold.warning:
        return None

    is_err = length > threshold.error
    return (threshold.error if is_err else threshold.warning), is_err


def _rel_str(path: Path, root: Path) -> str:
    """Return path relative to root as a POSIX string."""
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _is_file_line_excluded(path: Path, config: LinterConfig, root: Path | None) -> bool:
    """Return True when `path` is exempt from total file line count checks."""
    if not config.file_line_exclude:
        return False

    spec = pathspec.PathSpec.from_lines("gitignore", config.file_line_exclude)
    rel = _rel_str(path, root or Path.cwd())
    return spec.match_file(rel) or spec.match_file(path.name)


def check_file(
    path: Path,
    config: LinterConfig,
    *,
    root: Path | None = None,
) -> list[Violation]:
    """Check line lengths and total line count for a single file."""
    if not path.is_file() or "binary" in classify_file(path).tags:
        return []

    format_name = determine_format(path)
    threshold = resolve_threshold(format_name, config.overrides)
    file_threshold = resolve_file_line_threshold(
        format_name,
        config.file_line_overrides,
    )
    violations: list[Violation] = []
    try:
        total_lines = 0
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line_no, raw_line in enumerate(f, 1):
                total_lines = line_no
                line_len = len(raw_line.rstrip("\r\n"))
                hit = _exceeded_threshold(line_len, threshold)
                if hit is not None:
                    violations.append(
                        Violation(
                            path,
                            line_no,
                            line_len,
                            hit[0],
                            hit[1],
                            format_name,
                            "line_length",
                        ),
                    )

        file_hit = (
            None
            if _is_file_line_excluded(path, config, root)
            else _exceeded_threshold(total_lines, file_threshold)
        )
        if file_hit is not None:
            violations.append(
                Violation(
                    path,
                    total_lines,
                    total_lines,
                    file_hit[0],
                    file_hit[1],
                    format_name,
                    "file_line_count",
                ),
            )
    except OSError:
        return []

    return violations


def discover_files(root: Path, config: LinterConfig) -> list[Path]:
    """Discover files to check based on include and exclude patterns."""
    exclude_spec = pathspec.PathSpec.from_lines("gitignore", config.exclude)
    candidate_files: set[Path] = set()
    for pattern in config.include:
        for p in root.glob(pattern):
            if p.is_file():
                candidate_files.add(p)

    return [p for p in sorted(candidate_files) if not exclude_spec.match_file(_rel_str(p, root))]


def _filter_explicit_files(
    files: Sequence[Path],
    config: LinterConfig,
    root: Path,
) -> list[Path]:
    """Filter explicit files against include and exclude patterns."""
    include_spec = pathspec.PathSpec.from_lines("gitignore", config.include)
    exclude_spec = pathspec.PathSpec.from_lines("gitignore", config.exclude)
    targets: list[Path] = []
    for f in files:
        p = f if f.is_absolute() else (root / f)
        rel = _rel_str(p, root)
        if not p.is_file() or exclude_spec.match_file(rel):
            continue

        if config.include != DEFAULT_INCLUDE and not include_spec.match_file(rel):
            continue

        targets.append(p)

    return targets


def _report_violations(all_violations: Sequence[Violation]) -> int:
    """Format and print all violation notices to stderr."""
    error_count = sum(1 for v in all_violations if v.is_error)
    warning_count = sum(1 for v in all_violations if not v.is_error)
    for v in all_violations:
        level = "ERROR" if v.is_error else "WARNING"
        if v.violation_type == "file_line_count":
            sys.stderr.write(
                f"{v.file_path}: {level}: File line count {v.length} "
                f"exceeds {level.lower()} limit ({v.threshold}) for {v.format_name}\n",
            )
        else:
            sys.stderr.write(
                f"{v.file_path}:{v.line_number}: {level}: Line length {v.length} "
                f"exceeds {level.lower()} limit ({v.threshold}) for {v.format_name}\n",
            )

    if all_violations:
        sys.stderr.write(
            f"\nLine length check found {error_count} error(s) and {warning_count} warning(s).\n",
        )

    return error_count


def run_linter(files: Sequence[Path] | None, config: LinterConfig, root: Path) -> int:
    """Execute line length enforcement and print notices to stderr."""
    explicit = files or ()
    targets = _filter_explicit_files(explicit, config, root) if explicit else discover_files(root, config)
    all_violations: list[Violation] = []
    for target in targets:
        all_violations.extend(check_file(target, config, root=root))

    return 1 if _report_violations(all_violations) > 0 else 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for the line length enforcement tool."""
    parser = argparse.ArgumentParser(
        description="Enforce format-specific file line length limits.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config file.",
    )
    parser.add_argument("files", nargs="*", type=Path, help="Explicit files to check.")
    args = parser.parse_args(argv)
    return run_linter(args.files, load_config(args.config), Path.cwd())


if __name__ == "__main__":
    sys.exit(main())
