"""Audit Python and Rust source files for unjustified lint suppressions and `unsafe` blocks."""

from __future__ import annotations

import io
import re
import sys
import tokenize
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import pathspec
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

_repo_root = Path(__file__).resolve().parent.parent
if str(_repo_root) not in sys.path:
    sys.path.insert(0, str(_repo_root))

from tools.rust_suppression_scanner import (  # noqa: E402 - repo root added to sys.path for pre-commit
    MIN_JUSTIFICATION_WORDS,
    scan_rust_suppressions,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tools.rust_suppression_scanner import RustSuppressionCandidate

app = typer.Typer(help="Audit Python and Rust files for unjustified lint suppressions and unsafe code.")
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
        type:\s*ignore(?:\[[^\]]*\])?|mypy:\s*ignore-errors\b|pyright:\s*ignore(?:\[[^\]]*\])?|
        pytype:\s*disable=[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*|pyre-(?:ignore|fixme)(?:\[\d+\])?\b|
        nosec\b(?:\s+[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?|
        pragma:\s*no\s+(?:cover|branch)\b|pragma:\s*[A-Za-z0-9_-]+|doctest:\s*[+\-][A-Za-z0-9_]+
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)


@dataclass(frozen=True)
class AllowedSuppression:
    """Whitelisted inline suppression entry configured in pyproject.toml."""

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

    raw_line, raw_code, raw_reason = item.get("line"), item.get("code"), item.get("reason")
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
        console.print(f"[yellow]Warning: Failed to parse {pyproject_path}: {exc}[/yellow]")
        return AuditorConfig()

    tool_section = data.get("tool", {})
    raw_cfg = tool_section.get("findfmt", {}).get("suppression_auditor") or tool_section.get(
        "suppression-auditor",
        {},
    )
    if not isinstance(raw_cfg, dict):
        return AuditorConfig()

    return AuditorConfig(
        strict=bool(raw_cfg.get("strict", False)),
        include=_parse_str_tuple(raw_cfg.get("include"), DEFAULT_INCLUDE_PATTERNS),
        ignore_paths=_parse_str_tuple(raw_cfg.get("ignore_paths"), DEFAULT_IGNORE_PATHS),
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


def is_whitelisted(
    file_path: Path,
    line_no: int,
    directive: str,
    allowed: Sequence[AllowedSuppression],
    root: Path,
) -> bool:
    """Check whether a specific file, line, and directive match an allowed entry."""
    resolved_target, rel_target = file_path.resolve(), _rel_posix(file_path, root)
    return any(
        ((root / entry.file).resolve() == resolved_target or entry.file == rel_target)
        and (entry.line is None or entry.line == line_no)
        and (entry.code is None or entry.code.lower() in directive.lower())
        for entry in allowed
    )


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


def _audit_python_content(
    file_path: Path,
    content: str,
    lines: list[str],
    config: AuditorConfig,
    root: Path,
) -> tuple[int, list[SuppressionViolation]]:
    """Audit Python source text for unjustified inline suppression comments."""
    checked = 0
    violations: list[SuppressionViolation] = []
    for line_no, comment_text in extract_comments(content):
        match = GRAND_UNIFIED_SUPPRESSION_REGEX.search(comment_text)
        if not match:
            continue

        checked += 1
        directive = match.group("directive").strip()
        if is_whitelisted(file_path, line_no, directive, config.allowed, root):
            continue

        if not has_justification(comment_text):
            raw_line = lines[line_no - 1].strip() if 1 <= line_no <= len(lines) else comment_text
            violations.append(SuppressionViolation(str(file_path), line_no, raw_line, directive))

    return checked, violations


def _is_rust_lint_allowed(
    file_path: Path,
    line_no: int,
    lint_name: str,
    allowed: Sequence[AllowedSuppression],
    root: Path,
) -> bool:
    """Return True when a single Rust lint identifier matches an allowed entry."""
    resolved_target, rel_target = file_path.resolve(), _rel_posix(file_path, root)
    return any(
        ((root / entry.file).resolve() == resolved_target or entry.file == rel_target)
        and (entry.line is None or entry.line == line_no)
        and (entry.code is None or entry.code.lower() == lint_name.lower())
        for entry in allowed
    )


def _is_rust_candidate_allowed(
    file_path: Path,
    cand: RustSuppressionCandidate,
    allowed: Sequence[AllowedSuppression],
    root: Path,
) -> bool:
    """Return True when every lint in a Rust suppression candidate (or `unsafe`) is allowed."""
    if not cand.lints:
        return is_whitelisted(file_path, cand.line, cand.directive, allowed, root)

    return all(_is_rust_lint_allowed(file_path, cand.line, lint, allowed, root) for lint in cand.lints)


def _audit_rust_content(
    file_path: Path,
    content: str,
    lines: list[str],
    config: AuditorConfig,
    root: Path,
) -> tuple[int, list[SuppressionViolation]]:
    """Audit Rust source text for unjustified `#[allow]`/`#[expect]` attributes and `unsafe`."""
    candidates = scan_rust_suppressions(content)
    violations: list[SuppressionViolation] = []
    for cand in candidates:
        if cand.justified or _is_rust_candidate_allowed(file_path, cand, config.allowed, root):
            continue

        raw_line = lines[cand.line - 1].strip() if 1 <= cand.line <= len(lines) else cand.directive
        violations.append(SuppressionViolation(str(file_path), cand.line, raw_line, cand.directive))

    return len(candidates), violations


def audit_file(file_path: Path, config: AuditorConfig, root: Path) -> tuple[int, list[SuppressionViolation]]:
    """Audit a single `.py` or `.rs` file and return `(checked_count, violations)`."""
    try:
        content = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        console.print(f"[red]Invalid UTF-8 in {file_path}: {exc}[/red]")
        return 1, [SuppressionViolation(str(file_path), 1, "<invalid UTF-8>", "invalid-utf8")]
    except OSError as exc:
        console.print(f"[red]Error reading {file_path}: {exc}[/red]")
        return 0, []

    if file_path.suffix == ".rs":
        rs_lines = [line.rstrip("\r") for line in content.split("\n")]
        return _audit_rust_content(file_path, content, rs_lines, config, root)

    return _audit_python_content(file_path, content, content.splitlines(), config, root)


def _expand_explicit_files(explicit_files: Sequence[Path]) -> list[Path]:
    """Expand explicit file or directory paths into existing `.py` and `.rs` files."""
    candidates: list[Path] = []
    for item in explicit_files:
        expanded = sorted({*item.rglob("*.py"), *item.rglob("*.rs")}) if item.is_dir() else [item]
        candidates.extend(p for p in expanded if p.is_file() and p.suffix in SUPPORTED_SUFFIXES)

    return candidates


def _collect_candidate_files(
    explicit_files: Sequence[Path] | None,
    include_patterns: tuple[str, ...],
    root: Path,
) -> list[Path]:
    """Collect candidate `.py` and `.rs` files from explicit CLI paths or include globs."""
    if explicit_files is not None and len(explicit_files) > 0:
        return _expand_explicit_files(explicit_files)

    seen: dict[Path, None] = {}
    for pattern in include_patterns:
        for p in sorted(root.glob(pattern)):
            if p.is_file() and p.suffix in SUPPORTED_SUFFIXES:
                seen[p] = None

    return list(seen)


def discover_files(explicit_files: Sequence[Path] | None, config: AuditorConfig, root: Path) -> list[Path]:
    """Resolve target `.py` and `.rs` files from explicit arguments or repository globs."""
    ignore_spec = pathspec.PathSpec.from_lines("gitignore", config.ignore_paths)
    candidates = _collect_candidate_files(explicit_files, config.include, root)
    return [
        p
        for p in candidates
        if not ignore_spec.match_file(_rel_posix(p, root)) and not ignore_spec.match_file(p.as_posix())
    ]


@app.command()
def audit(
    files: Annotated[list[Path] | None, typer.Argument(help="Python or Rust files to audit.")] = None,
    *,
    strict: Annotated[bool | None, typer.Option("--strict/--no-strict")] = None,
    config_file: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Scan Python and Rust files for unjustified lint suppressions and `unsafe` blocks."""
    root = Path.cwd()
    config = load_config(config_file)
    is_strict = strict if strict is not None else config.strict
    violations: list[SuppressionViolation] = []
    total_checked = 0
    for file_path in discover_files(files, config, root):
        checked, file_violations = audit_file(file_path, config, root)
        total_checked += checked
        violations.extend(file_violations)

    if violations:
        console.print(f"\n[bold red]Found {len(violations)} unjustified suppression(s):[/bold red]")
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("File", overflow="fold")
        table.add_column("Line")
        table.add_column("Suppression Line", overflow="fold")
        for violation in violations:
            table.add_row(escape(violation.file), str(violation.line), escape(violation.content))

        console.print(table)
        console.print(f"\n[yellow]Configured strict mode: {is_strict}[/yellow]")
        console.print("[yellow]Action required: Add inline reason or pyproject.toml rule.[/yellow]")
        raise typer.Exit(code=1)

    console.print(
        f"[bold green]Successfully audited {total_checked} suppression(s). All checks passed![/bold green]",
    )
    raise typer.Exit(code=0)


if __name__ == "__main__":
    app()
