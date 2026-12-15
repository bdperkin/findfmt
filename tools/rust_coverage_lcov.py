"""LCOV path normalization and line-coverage enforcement helpers for `tools/rust_coverage.py`."""

from __future__ import annotations

import sys
from pathlib import Path

__all__ = [
    "_normalize_lcov_records",
    "_normalize_sf_path",
    "_summarize_file_da",
    "verify_lcov_line_coverage",
]


def _normalize_sf_path(raw_sf: str, repo_root: Path | None = None) -> str:
    """Normalize an LCOV `SF:` path (POSIX or Windows) to a portable POSIX repo-relative path."""
    posix_sf = raw_sf.strip().replace("\\", "/")
    if repo_root is not None:
        root_prefix = repo_root.resolve().as_posix().rstrip("/") + "/"
        if posix_sf.startswith(root_prefix):
            return posix_sf[len(root_prefix) :]

    marker = "/findfmt_rs/"
    marker_idx = posix_sf.find(marker)
    if marker_idx != -1:
        return posix_sf[marker_idx + 1 :]

    return posix_sf


def _summarize_file_da(file_da: dict[int, int]) -> tuple[int, int, list[int]]:
    """Return `(lf, lh, missed_lines)` for a single LCOV source file record."""
    covered = 0
    missed: list[int] = []
    for line_no, hits in sorted(file_da.items()):
        if hits > 0:
            covered += 1
        else:
            missed.append(line_no)

    return len(file_da), covered, missed


def _normalize_lcov_records(
    raw_text: str,
    repo_root: Path | None = None,
) -> tuple[str, int, int, dict[str, list[int]]]:
    """Normalize `SF:` paths and recompute per-file LF/LH counters from merged DA records."""
    normalized_lines: list[str] = []
    current_sf = ""
    file_da: dict[int, int] = {}
    total_lines = 0
    covered_lines = 0
    uncovered_by_file: dict[str, list[int]] = {}
    for raw in raw_text.splitlines():
        if raw.startswith("SF:"):
            current_sf = _normalize_sf_path(raw[3:], repo_root=repo_root)
            file_da = {}
            normalized_lines.append(f"SF:{current_sf}")
        elif raw.startswith("DA:"):
            line_str, hit_str, *_ = raw[3:].split(",")
            line_no = int(line_str)
            file_da[line_no] = max(file_da.get(line_no, 0), int(hit_str))
            normalized_lines.append(raw)
        elif raw == "end_of_record":
            lf, lh, missed = _summarize_file_da(file_da)
            if missed:
                uncovered_by_file[current_sf] = missed

            total_lines += lf
            covered_lines += lh
            normalized_lines.extend((f"LF:{lf}", f"LH:{lh}", raw))
        elif not raw.startswith(("LF:", "LH:")):
            normalized_lines.append(raw)

    return (
        "\n".join(normalized_lines) + "\n",
        total_lines,
        covered_lines,
        uncovered_by_file,
    )


def verify_lcov_line_coverage(lcov_path: Path, fail_under_lines: float) -> int:
    """Normalize LF/LH summaries from merged DA records and enforce minimum line coverage."""
    if not lcov_path.is_file():
        sys.stderr.write(f"[-] Missing expected LCOV report: {lcov_path}\n")
        return 1

    normalized_text, total_lines, covered_lines, uncovered_by_file = _normalize_lcov_records(
        lcov_path.read_text(encoding="utf-8"),
        repo_root=Path(__file__).resolve().parent.parent,
    )
    lcov_path.write_text(normalized_text, encoding="utf-8")
    if total_lines == 0:
        sys.stderr.write(f"[-] LCOV report contains 0 measured lines: {lcov_path}\n")
        return 1

    pct = (covered_lines / total_lines) * 100.0
    sys.stdout.write(
        f"\n[+] Unified LCOV Line Coverage: {covered_lines}/{total_lines} lines "
        f"({pct:.2f}%, threshold: {fail_under_lines:g}%)\n",
    )
    sys.stdout.flush()
    if pct + 1e-9 < fail_under_lines:
        sys.stderr.write(
            f"[-] Rust line coverage {pct:.2f}% is below required {fail_under_lines:g}%:\n",
        )
        for sf_path, lines in sorted(uncovered_by_file.items()):
            joined = ", ".join(str(ln) for ln in lines)
            sys.stderr.write(f"    {sf_path}: {joined}\n")

        return 1

    return 0
