"""Enforce line length limits by file format and configuration."""

from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pathspec

if TYPE_CHECKING:
    from collections.abc import Sequence

_src_dir = Path(__file__).resolve().parent.parent / "src"
if _src_dir.is_dir() and str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))

from findfmt.classifier import classify_file  # noqa: E402 - import after sys.path setup


@dataclass(frozen=True)
class Threshold:
    """Warning and error line length thresholds in characters."""

    warning: int
    error: int


@dataclass(frozen=True)
class LinterConfig:
    """Configuration options for the line length enforcement linter."""

    include: tuple[str, ...]
    exclude: tuple[str, ...]
    overrides: dict[str, Threshold]
    file_line_overrides: dict[str, Threshold] = field(default_factory=dict)
    file_line_exclude: tuple[str, ...] = ()


@dataclass(frozen=True)
class Violation:
    """Recorded line length or file line count violation."""

    file_path: Path
    line_number: int | None
    length: int
    threshold: int
    is_error: bool
    format_name: str
    violation_type: str = "line_length"


_t = Threshold
DEFAULT_LIMITS: dict[str, Threshold] = {
    "python": _t(110, 150),
    "rust": _t(110, 150),
    "markdown": _t(110, 500),
    "yaml": _t(110, 150),
    "json": _t(110, 250),
    "shell": _t(110, 200),
    "javascript": _t(110, 250),
    "typescript": _t(110, 250),
    "html": _t(110, 250),
    "css": _t(110, 250),
    "sql": _t(110, 250),
    "config": _t(110, 150),
    "dockerfile": _t(110, 150),
}

DEFAULT_FALLBACK_THRESHOLD = Threshold(warning=110, error=250)
DEFAULT_FILE_LINE_LIMITS: dict[str, Threshold] = {
    "python": _t(300, 500),
    "rust": _t(300, 500),
    "markdown": _t(300, 600),
    "yaml": _t(300, 500),
}
DEFAULT_FILE_LINE_FALLBACK = Threshold(warning=300, error=500)
DEFAULT_INCLUDE: tuple[str, ...] = ("**/*",)
DEFAULT_EXCLUDE: tuple[str, ...] = (
    "dist/**",
    "build/**",
    ".venv/**",
    ".git/**",
    ".clusterfuzzlite/**",
    ".github/styles/**",
    "docs/_build/**",
    "findfmt_rs/target/**",
    "findfmt_rs/fuzz/target/**",
    "findfmt_rs/fuzz/corpus/**",
    "findfmt_rs/fuzz/artifacts/**",
    ".pytest_cache/**",
    ".mypy_cache/**",
    ".ruff_cache/**",
    "__pycache__/**",
    "*.lock",
    "uv.lock",
)

TAG_FORMAT_MAPPINGS: tuple[tuple[str, frozenset[str]], ...] = (
    ("python", frozenset({"python"})),
    ("rust", frozenset({"rust"})),
    ("markdown", frozenset({"markdown"})),
    ("yaml", frozenset({"yaml"})),
    ("json", frozenset({"json"})),
    ("shell", frozenset({"shell", "bash", "sh", "zsh"})),
    ("typescript", frozenset({"typescript", "ts"})),
    ("javascript", frozenset({"javascript", "js", "jsx", "tsx"})),
    ("html", frozenset({"html"})),
    ("css", frozenset({"css", "scss", "sass", "less"})),
    ("sql", frozenset({"sql"})),
    ("dockerfile", frozenset({"dockerfile"})),
    ("config", frozenset({"toml", "ini", "cfg", "conf", "config", "properties"})),
)


def determine_format(path: Path) -> str:
    """Determine format category for a file using findfmt classification."""
    tags = classify_file(path).tags
    for fmt_name, tag_set in TAG_FORMAT_MAPPINGS:
        if tags & tag_set:
            return fmt_name

    return "default"


def resolve_threshold(format_name: str, overrides: dict[str, Threshold]) -> Threshold:
    """Resolve warning and error line length thresholds for a given format."""
    fallback = overrides.get("default", DEFAULT_FALLBACK_THRESHOLD)
    return overrides.get(format_name, DEFAULT_LIMITS.get(format_name, fallback))


def resolve_file_line_threshold(
    format_name: str,
    file_line_overrides: dict[str, Threshold],
) -> Threshold:
    """Resolve warning and error total file line count thresholds for a given format."""
    fallback = file_line_overrides.get("default", DEFAULT_FILE_LINE_FALLBACK)
    return file_line_overrides.get(
        format_name,
        DEFAULT_FILE_LINE_LIMITS.get(format_name, fallback),
    )


def _parse_patterns(raw_val: object, default: tuple[str, ...]) -> tuple[str, ...]:
    """Parse string list patterns from TOML config."""
    if isinstance(raw_val, list | tuple):
        return tuple(str(p) for p in raw_val)

    return default


def _parse_threshold_map(raw_overrides: object) -> dict[str, Threshold]:
    """Parse a mapping of format names to Threshold instances from TOML config."""
    overrides: dict[str, Threshold] = {}
    if isinstance(raw_overrides, dict):
        for fmt, limits in raw_overrides.items():
            if isinstance(limits, dict):
                w, e = limits.get("warning"), limits.get("error")
                if isinstance(w, int) and isinstance(e, int):
                    overrides[str(fmt).lower()] = Threshold(warning=w, error=e)

    return overrides


def load_config(config_path: Path | None = None) -> LinterConfig:
    """Load line linter configuration from pyproject.toml."""
    resolved_path = config_path or Path("pyproject.toml")
    try:
        with resolved_path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return LinterConfig(include=DEFAULT_INCLUDE, exclude=DEFAULT_EXCLUDE, overrides={})

    tool_table = data.get("tool", {}).get("line-linter", {})
    include = _parse_patterns(tool_table.get("include"), DEFAULT_INCLUDE)
    exclude = _parse_patterns(tool_table.get("exclude"), DEFAULT_EXCLUDE)
    overrides = _parse_threshold_map(tool_table.get("overrides", {}))
    file_line_overrides = _parse_threshold_map(tool_table.get("file_line_overrides", {}))
    file_line_exclude = _parse_patterns(tool_table.get("file_line_exclude"), ())

    return LinterConfig(
        include=include,
        exclude=exclude,
        overrides=overrides,
        file_line_overrides=file_line_overrides,
        file_line_exclude=file_line_exclude,
    )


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


def check_file(path: Path, config: LinterConfig, *, root: Path | None = None) -> list[Violation]:
    """Check line lengths and total line count for a single file."""
    if not path.is_file() or "binary" in classify_file(path).tags:
        return []

    format_name = determine_format(path)
    threshold = resolve_threshold(format_name, config.overrides)
    file_threshold = resolve_file_line_threshold(format_name, config.file_line_overrides)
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
                        Violation(path, line_no, line_len, hit[0], hit[1], format_name, "line_length"),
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
    parser = argparse.ArgumentParser(description="Enforce format-specific file line length limits.")
    parser.add_argument("--config", type=Path, default=None, help="Path to config file.")
    parser.add_argument("files", nargs="*", type=Path, help="Explicit files to check.")
    args = parser.parse_args(argv)
    return run_linter(args.files, load_config(args.config), Path.cwd())


if __name__ == "__main__":
    sys.exit(main())
