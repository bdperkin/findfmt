"""Run exhaustive code quality, linting, typing, testing, and dependency matrix checks."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

try:
    from tools.dep_matrix import (
        FULL_MATRIX,
        MatrixCell,
        capture_diagnostics,
        load_supported_pythons,
        select_cells,
    )
    from tools.quality_steps import QUALITY_STEPS, build_parser, prepare_step_execution
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.dep_matrix import (
        FULL_MATRIX,
        MatrixCell,
        capture_diagnostics,
        load_supported_pythons,
        select_cells,
    )
    from tools.quality_steps import QUALITY_STEPS, build_parser, prepare_step_execution


def run_step(name: str, cmd: Sequence[str]) -> bool:
    """Run a quality check step and print output."""
    sys.stdout.write(f"\n[+] Running {name}: {' '.join(cmd)}\n")
    sys.stdout.flush()
    resolved_cmd, step_env = prepare_step_execution(cmd)
    proc = subprocess.run(resolved_cmd, env=step_env, check=False)
    if proc.returncode != 0:
        sys.stderr.write(f"[-] Step '{name}' failed with exit code {proc.returncode}\n")
        return False

    return True


def run_quality_suite() -> int:
    """Execute the standard Python, Rust, and repository verification suite."""
    for name, cmd in QUALITY_STEPS:
        if not run_step(name, cmd):
            return 1

    sys.stdout.write("\n[✓] All quality verification steps passed successfully!\n")
    return 0


def resolve_venv_python(env_dir: Path) -> Path:
    """Resolve the Python interpreter binary inside a virtual environment."""
    posix_py = env_dir / "bin" / "python"
    win_py = env_dir / "Scripts" / "python.exe"
    return win_py if not posix_py.exists() and win_py.exists() else posix_py


def run_matrix_cell(
    cell: MatrixCell,
    python_spec: str,
    repo_root: Path,
    pytest_args: Sequence[str] = (),
) -> bool:
    """Execute a single dependency resolution permutation in a clean temporary virtualenv."""
    resolved_root = repo_root.resolve()
    sys.stdout.write(f"\n[+] Matrix Cell {cell.label}\n")
    sys.stdout.flush()
    with tempfile.TemporaryDirectory(
        prefix=f"findfmt-matrix-{cell.cell_id.lower()}-",
    ) as tmp_dir:
        env_dir = Path(tmp_dir) / "venv"
        venv_proc = subprocess.run(
            ["uv", "venv", "--python", python_spec, str(env_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        if venv_proc.returncode != 0:
            sys.stderr.write(f"[-] Failed to create virtualenv for {cell.cell_id}:\n")
            sys.stderr.write(venv_proc.stderr or venv_proc.stdout)
            return False

        install_cmd = [
            "uv",
            "pip",
            "install",
            "--python",
            str(env_dir),
            "--group",
            "test",
            "-e",
            str(resolved_root),
            "--resolution",
            cell.resolution,
            "--prerelease",
            cell.prerelease,
            "--fork-strategy",
            cell.fork_strategy,
        ]
        install_proc = subprocess.run(
            install_cmd,
            cwd=resolved_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if install_proc.returncode != 0:
            err_text = f"{install_proc.stdout or ''}\n{install_proc.stderr or ''}"
            sys.stderr.write(
                f"[-] Dependency resolution failed for {cell.cell_id}:\n{err_text}",
            )
            sys.stderr.write(
                capture_diagnostics(cell, env_dir, resolved_root, err_text),
            )
            return False

        test_cmd = [str(resolve_venv_python(env_dir)), "-m", "pytest", *pytest_args]
        test_proc = subprocess.run(
            test_cmd,
            cwd=resolved_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if test_proc.returncode != 0:
            err_text = f"{test_proc.stdout or ''}\n{test_proc.stderr or ''}"
            sys.stderr.write(f"[-] Pytest failed for {cell.cell_id}:\n{err_text}")
            sys.stderr.write(
                capture_diagnostics(cell, env_dir, resolved_root, err_text),
            )
            return False

        sys.stdout.write(f"[✓] Cell {cell.cell_id} passed.\n")
        return True


def run_matrix(
    cells: Sequence[MatrixCell],
    python_spec: str,
    repo_root: Path,
    pytest_args: Sequence[str] = (),
) -> int:
    """Run all selected dependency resolution matrix cells and return exit code."""
    failed = [
        cell.cell_id for cell in cells if not run_matrix_cell(cell, python_spec, repo_root, pytest_args)
    ]
    if failed:
        sys.stderr.write(
            f"\n[-] Dependency matrix failed in cell(s): {', '.join(failed)}\n",
        )
        return 1

    sys.stdout.write(f"\n[✓] All {len(cells)} dependency matrix cell(s) passed!\n")
    return 0


def list_sessions(repo_root: Path) -> int:
    """Print supported multi-Python sessions and dependency matrix cells."""
    pythons = load_supported_pythons(repo_root / "pyproject.toml")
    sys.stdout.write("Supported Python Interpreter Sessions (pyproject.toml):\n")
    for ver in pythons:
        sys.stdout.write(f"  - py{ver} (python={ver})\n")

    sys.stdout.write("\nDependency Resolution Matrix Cells:\n")
    for cell in FULL_MATRIX:
        sys.stdout.write(f"  - {cell.label}\n")

    return 0


def is_python_available(python_spec: str) -> bool:
    """Return True if `uv python find <python_spec>` locates an installed interpreter."""
    proc = subprocess.run(
        ["uv", "python", "find", python_spec],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def run_python_session(
    python_spec: str,
    repo_root: Path,
    pytest_args: Sequence[str] = (),
) -> str:
    """Run pytest for a single Python version (`passed`, `skipped`, or `failed`)."""
    sys.stdout.write(f"\n[+] Python Session py{python_spec}\n")
    sys.stdout.flush()
    if not is_python_available(python_spec):
        sys.stdout.write(
            f"[~] Skipping Python {python_spec} (interpreter not installed locally)\n",
        )
        return "skipped"

    cell = MatrixCell(f"py{python_spec}", "highest", "disallow", "fewest")
    return "passed" if run_matrix_cell(cell, python_spec, repo_root, pytest_args) else "failed"


def run_multi_python(
    versions: Sequence[str],
    repo_root: Path,
    pytest_args: Sequence[str] = (),
) -> int:
    """Run pytest across all requested Python interpreter versions."""
    passed: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []
    for ver in versions:
        outcome = run_python_session(ver, repo_root, pytest_args)
        if outcome == "passed":
            passed.append(ver)
        elif outcome == "skipped":
            skipped.append(ver)
        else:
            failed.append(ver)

    if failed or not passed:
        sys.stderr.write(
            f"\n[-] Multi-Python matrix failed (passed={passed}, skipped={skipped}, failed={failed})\n",
        )
        return 1

    sys.stdout.write(
        f"\n[✓] Multi-Python matrix passed ({len(passed)} passed: {', '.join(passed)}; "
        f"{len(skipped)} skipped: {', '.join(skipped) or 'none'})!\n",
    )
    return 0


def _resolve_python_versions(pythons_arg: str | None, root: Path) -> list[str]:
    """Parse explicit comma-separated Python versions or load all supported versions."""
    if pythons_arg is not None and pythons_arg != "":
        return [v.strip() for v in pythons_arg.split(",") if v.strip()]

    return list(load_supported_pythons(root / "pyproject.toml"))


def main(argv: Sequence[str] | None = None, repo_root: Path | None = None) -> int:
    """Execute standard verification suite, multi-Python matrix, or dependency matrix."""
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    root = repo_root or Path(__file__).resolve().parent.parent
    if args.list_sessions:
        return list_sessions(root)

    if args.all_pythons or args.pythons:
        return run_multi_python(_resolve_python_versions(args.pythons, root), root)

    if not any(
        (args.smoke, args.full, args.resolution, args.prerelease, args.fork_strategy),
    ):
        return run_quality_suite()

    cells = select_cells(
        smoke=args.smoke,
        full=args.full,
        resolution=args.resolution,
        prerelease=args.prerelease,
        fork_strategy=args.fork_strategy,
    )
    return run_matrix(cells, args.python, root)


if __name__ == "__main__":
    sys.exit(main())
