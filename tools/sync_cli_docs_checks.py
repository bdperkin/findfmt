"""Auxiliary repository-path, format, and version checks for ``tools/sync_cli_docs.py``."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from findfmt import _FALLBACK_VERSION
from findfmt.formatters.base import OutputFormat

if TYPE_CHECKING:
    from pathlib import Path

FLAG_PATTERN = re.compile(r"(?<![\w/-])--?[A-Za-z0-9][\w-]*")
CODE_SPAN_PATTERN = re.compile(r"`([^`\n]+)`")
FINDFMT_INVOCATION_PATTERN = re.compile(r"\bfindfmt\s+([^\n`|;&>#]+)")
POSIX_TERMINATOR_PATTERN = re.compile(r"(?:^|\s)--(?:\s|$)")
REPO_PATH_PATTERN = re.compile(r"^(?:src/findfmt|tools|tests)(?:/[\w.*-]+)+/?$")
DEPRECATED_ROOT_SHIMS = frozenset(
    {
        "src/findfmt/cli.py",
        "src/findfmt/diagnostics.py",
        "src/findfmt/entrypoints.py",
        "src/findfmt/summary.py",
        "src/findfmt/terminal.py",
    },
)


def strip_after_posix_terminator(text: str) -> str:
    """Return text preceding a standalone POSIX ``--`` option terminator."""
    match = POSIX_TERMINATOR_PATTERN.search(text)
    return text[: match.start()] if match is not None else text


def check_cli_ref_unknown_flags(cli_ref_text: str, registered_flags: set[str]) -> list[str]:
    """Verify option code spans and ``findfmt`` invocations in ``cli/index.md`` use real flags."""
    errors: list[str] = []
    options_section = (
        cli_ref_text.split("## 3. Options", 1)[1].split("\n## ", 1)[0]
        if "## 3. Options" in cli_ref_text
        else cli_ref_text
    )
    for span in CODE_SPAN_PATTERN.findall(options_section):
        stripped = span.strip()
        if stripped.startswith("-") and not stripped.startswith(("-rw", "->")):
            head = strip_after_posix_terminator(stripped)
            unknown = sorted(set(FLAG_PATTERN.findall(head)) - registered_flags)
            if unknown:
                errors.append(f"docs/source/cli/index.md: unknown flag in `{span}`: {unknown}")

    for match in FINDFMT_INVOCATION_PATTERN.finditer(cli_ref_text):
        head = strip_after_posix_terminator(match.group(1))
        unknown = sorted(set(FLAG_PATTERN.findall(head)) - registered_flags)
        if unknown:
            errors.append(
                f"docs/source/cli/index.md: unknown flags in findfmt invocation: {unknown}",
            )

    return errors


def check_documented_output_formats(repo: Path) -> list[str]:
    """Verify the ``format`` row in ``configuration.md`` lists every canonical ``OutputFormat``."""
    config_path = repo / "docs" / "source" / "guides" / "configuration.md"
    if not config_path.is_file():
        return []

    config_text = config_path.read_text(encoding="utf-8")
    format_line = next(
        (line for line in config_text.splitlines() if line.startswith("| `format`")),
        "",
    )
    mentioned_formats = set(CODE_SPAN_PATTERN.findall(format_line))
    missing_formats = sorted({fmt.value for fmt in OutputFormat} - mentioned_formats)
    if missing_formats:
        return [
            f"docs/source/guides/configuration.md (format): missing output formats {missing_formats}",
        ]

    return []


def check_referenced_repo_paths(repo: Path) -> list[str]:
    """Verify code-span repository paths in governance and Sphinx Markdown docs exist on disk."""
    doc_paths = [repo / "AGENTS.md", repo / "SECURITY.md"]
    docs_source = repo / "docs" / "source"
    if docs_source.is_dir():
        doc_paths.extend(sorted(docs_source.rglob("*.md")))

    errors: list[str] = []
    for doc_path in doc_paths:
        rel_name = doc_path.relative_to(repo).as_posix()
        text = doc_path.read_text(encoding="utf-8")
        for span in CODE_SPAN_PATTERN.findall(text):
            candidate = span.strip()
            if not REPO_PATH_PATTERN.match(candidate) or "*" in candidate or "..." in candidate:
                continue

            normalized = candidate.rstrip("/")
            if normalized in DEPRECATED_ROOT_SHIMS:
                errors.append(
                    f"{rel_name}: references deprecated root shim `{candidate}`",
                )
            elif not (repo / normalized).exists():
                errors.append(
                    f"{rel_name}: referenced path `{candidate}` does not exist",
                )

    return errors


def check_module_paths_and_tools_inventory(repo: Path) -> list[str]:
    """Verify referenced module paths exist on disk and ``tools/*.py`` is cataloged in AGENTS.md."""
    errors = check_referenced_repo_paths(repo)
    agents_text = (repo / "AGENTS.md").read_text(encoding="utf-8")
    tools_section = agents_text.split("- `tools/`:", 1)[1].split("\n- `tests/`:", 1)[0]
    documented_tools = {
        span.removeprefix("tools/")
        for span in CODE_SPAN_PATTERN.findall(tools_section)
        if span.endswith(".py")
    }
    actual_tools = {
        p.relative_to(repo / "tools").as_posix()
        for p in (repo / "tools").rglob("*.py")
        if "__pycache__" not in p.parts and p.name != "__init__.py"
    }
    missing_tools = sorted(actual_tools - documented_tools)
    extra_tools = sorted(documented_tools - actual_tools)
    if missing_tools:
        errors.append(f"AGENTS.md: missing tools/*.py scripts {missing_tools}")

    if extra_tools:
        errors.append(f"AGENTS.md: lists non-existent tools/*.py scripts {extra_tools}")

    return errors


def check_security_supported_version_sync(repo: Path) -> list[str]:
    """Verify ``SECURITY.md`` Supported Versions table matches ``_FALLBACK_VERSION`` series."""
    base_version = _FALLBACK_VERSION.removesuffix(".dev0")
    major, minor, _ = base_version.split(".")
    expected_series = f"{major}.{minor}.x"
    expected_floor = f"{major}.{minor}.0"
    security_text = (repo / "SECURITY.md").read_text(encoding="utf-8")
    errors: list[str] = []
    if f"| {expected_series}" not in security_text:
        errors.append(
            f"SECURITY.md: Supported Versions table missing series {expected_series}",
        )

    if f"| < {expected_floor}" not in security_text:
        errors.append(
            f"SECURITY.md: Supported Versions table missing floor < {expected_floor}",
        )

    return errors
