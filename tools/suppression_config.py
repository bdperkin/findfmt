"""Configuration loading, suppression regex, and comment extraction for `tools/suppression_auditor.py`."""

from __future__ import annotations

import io
import re
import tokenize
import tomllib
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from tools.rust_suppression_scanner import MIN_JUSTIFICATION_WORDS

__all__ = [
    "DEFAULT_IGNORE_PATHS",
    "DEFAULT_INCLUDE_PATTERNS",
    "GRAND_UNIFIED_SUPPRESSION_REGEX",
    "SUPPORTED_SUFFIXES",
    "AllowedSuppression",
    "AuditorConfig",
    "SuppressionViolation",
    "_parse_allowed_entries",
    "_parse_single_allowed_entry",
    "_parse_str_tuple",
    "_rel_posix",
    "console",
    "extract_comments",
    "has_justification",
    "load_config",
]
console = Console(width=200)
SUPPORTED_SUFFIXES: frozenset[str] = frozenset({".py", ".rs"})
DEFAULT_INCLUDE_PATTERNS: tuple[str, ...] = (
    "src/**/*.py",
    "tests/**/*.py",
    "tools/**/*.py",
    "findfmt_rs/**/*.rs",
)
DEFAULT_IGNORE_PATHS: tuple[str, ...] = (
    "dist/**",
    "build/**",
    "vendor/**",
    ".venv/**",
    ".git/**",
    "__pycache__/**",
    "findfmt_rs/target/**",
    "findfmt_rs/fuzz/target/**",
)
GRAND_UNIFIED_SUPPRESSION_REGEX = re.compile(
    r"""
    \#\s*(?P<directive>
        (?:flake8:\s*noqa|ruff:\s*(?:noqa|ignore|disable|enable|no-qa)(?:\[[^\]]*\])?)|
        \bnoqa\b(?::\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?|
        pylint:\s*(?:disable|enable)(?:=[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*)?|
        (?:fmt|yapf):\s*(?:skip|off|on|disable|enable)\b|
        type:\s*ignore(?:\[[^\]]*\])?|ty:\s*ignore(?:\[[^\]]*\])?|
        mypy:\s*ignore-errors\b|pyright:\s*ignore(?:\[[^\]]*\])?|
        pytype:\s*disable=[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*|pyre-(?:ignore|fixme)(?:\[\d+\])?\b|
        nosec\b(?:\s+[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?|
        pragma:\s*no\s+(?:cover|branch)\b|pragma:\s*[A-Za-z0-9_-]+|doctest:\s*[+\-][A-Za-z0-9_]+
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)


@dataclass(frozen=True)
class AllowedSuppression:
    """Allowlisted inline suppression entry configured in pyproject.toml."""

    file: str
    line: int | None = None
    code: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class AuditorConfig:
    """Configuration options for the inline suppression auditor."""

    strict: bool = False
    include: tuple[str, ...] = DEFAULT_INCLUDE_PATTERNS
    ignore_paths: tuple[str, ...] = DEFAULT_IGNORE_PATHS
    allowed: tuple[AllowedSuppression, ...] = ()


@dataclass(frozen=True)
class SuppressionViolation:
    """Recorded unjustified inline suppression or `unsafe` construct."""

    file: str
    line: int
    content: str
    directive: str


def _parse_str_tuple(raw_val: object, default: tuple[str, ...]) -> tuple[str, ...]:
    """Parse a list of string patterns from TOML configuration."""
    return tuple(str(item) for item in raw_val) if isinstance(raw_val, list | tuple) else default


def _parse_single_allowed_entry(item: object) -> AllowedSuppression | None:
    """Convert one raw TOML table dictionary into an AllowedSuppression if valid."""
    if not isinstance(item, dict):
        return None

    file_val = item.get("file")
    if not isinstance(file_val, str) or not file_val:
        return None

    raw_line, raw_code, raw_reason = (
        item.get("line"),
        item.get("code"),
        item.get("reason"),
    )
    line_int = raw_line if isinstance(raw_line, int) and not isinstance(raw_line, bool) else None
    code_str = str(raw_code) if isinstance(raw_code, str) and raw_code else None
    reason_str = str(raw_reason).strip() if isinstance(raw_reason, str) else ""
    return AllowedSuppression(file_val, line_int, code_str, reason_str)


def _parse_allowed_entries(raw_allowed: object) -> tuple[AllowedSuppression, ...]:
    """Parse allowed suppression table entries from TOML configuration."""
    if not isinstance(raw_allowed, list):
        return ()

    return tuple(parsed for item in raw_allowed if (parsed := _parse_single_allowed_entry(item)) is not None)


def load_config(config_path: Path | None = None) -> AuditorConfig:
    """Load suppression auditor configuration from pyproject.toml if available."""
    pyproject_path = config_path or Path("pyproject.toml")
    if not pyproject_path.is_file():
        return AuditorConfig()

    try:
        with pyproject_path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        console.print(
            f"[yellow]Warning: Failed to parse {pyproject_path}: {exc}[/yellow]",
        )
        return AuditorConfig()

    tool_section = data.get("tool", {})
    raw_cfg = tool_section.get("findfmt", {}).get(
        "suppression_auditor",
    ) or tool_section.get(
        "suppression-auditor",
        {},
    )
    if not isinstance(raw_cfg, dict):
        return AuditorConfig()

    return AuditorConfig(
        strict=bool(raw_cfg.get("strict", False)),
        include=_parse_str_tuple(raw_cfg.get("include"), DEFAULT_INCLUDE_PATTERNS),
        ignore_paths=_parse_str_tuple(
            raw_cfg.get("ignore_paths"),
            DEFAULT_IGNORE_PATHS,
        ),
        allowed=_parse_allowed_entries(raw_cfg.get("allowed")),
    )


def has_justification(comment_text: str) -> bool:
    """Check whether a comment containing a suppression directive includes a justification."""
    remaining = GRAND_UNIFIED_SUPPRESSION_REGEX.sub("", comment_text)
    return len(remaining.lstrip(" \t#-—:;").strip().split()) >= MIN_JUSTIFICATION_WORDS


def _rel_posix(path: Path, root: Path) -> str:
    """Return path relative to root as a normalized POSIX string when possible."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def extract_comments(content: str) -> list[tuple[int, str]]:
    """Extract (line_number, comment_text) pairs from Python source using tokenize."""
    reader = io.StringIO(content).readline
    try:
        return [
            (tok.start[0], tok.string)
            for tok in tokenize.generate_tokens(reader)
            if tok.type == tokenize.COMMENT
        ]
    except (tokenize.TokenError, IndentationError):
        return [
            (line_no, line[line.find("#") :])
            for line_no, line in enumerate(content.splitlines(), start=1)
            if "#" in line
        ]
