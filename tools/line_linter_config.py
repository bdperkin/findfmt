"""Configuration models, default thresholds, and TOML loader for tools/line_linter.py."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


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
        return LinterConfig(
            include=DEFAULT_INCLUDE,
            exclude=DEFAULT_EXCLUDE,
            overrides={},
        )

    tool_table = data.get("tool", {}).get("line-linter", {})
    include = _parse_patterns(tool_table.get("include"), DEFAULT_INCLUDE)
    exclude = _parse_patterns(tool_table.get("exclude"), DEFAULT_EXCLUDE)
    overrides = _parse_threshold_map(tool_table.get("overrides", {}))
    file_line_overrides = _parse_threshold_map(
        tool_table.get("file_line_overrides", {}),
    )
    file_line_exclude = _parse_patterns(tool_table.get("file_line_exclude"), ())
    return LinterConfig(
        include=include,
        exclude=exclude,
        overrides=overrides,
        file_line_overrides=file_line_overrides,
        file_line_exclude=file_line_exclude,
    )
