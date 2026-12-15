"""Behavioral unit tests for ci_matrix_helpers.sh and run_rust_fuzz_corpus.sh (#807)."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_executable(path: Path, content: str) -> Path:
    """Write a POSIX shell stub and mark it executable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_ci_matrix_helpers_hermetic_gitignore_summary_and_tree(tmp_path: Path) -> None:
    """Verify setup-hermetic-gitignore precedence, record-summary table, and capture-tree headings."""
    script_path = REPO_ROOT / "tools" / "workflows" / "ci_matrix_helpers.sh"
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"XDG_CONFIG_HOME", "USERPROFILE", "CELL_ID", "FORK_STRATEGY"}
    }
    home_dir = tmp_path / "home"
    r1 = subprocess.run(
        ["sh", str(script_path), "setup-hermetic-gitignore"],
        env={**clean_env, "HOME": str(home_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r1.returncode == 0, r1.stderr
    assert (home_dir / ".config" / "git" / "ignore").read_text(
        encoding="utf-8",
    ) == "*\n"
    xdg_dir = tmp_path / "xdg"
    r2 = subprocess.run(
        ["sh", str(script_path), "setup-hermetic-gitignore"],
        env={**clean_env, "HOME": str(home_dir), "XDG_CONFIG_HOME": str(xdg_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r2.returncode == 0, r2.stderr
    assert (xdg_dir / "git" / "ignore").read_text(encoding="utf-8") == "*\n"
    summary_file = tmp_path / "step_summary.md"
    uv_tree_stub = _write_executable(
        tmp_path / "uv_tree_stub",
        '#!/bin/sh\necho "findfmt v1.4.3"\nexit 1\n',
    )
    r3 = subprocess.run(
        ["sh", str(script_path), "record-summary"],
        env={
            **clean_env,
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "CELL_ID": "M1",
            "RESOLUTION": "lowest-direct",
            "PRERELEASE": "disallow",
            "FORK_STRATEGY": "fewest",
            "JOB_STATUS": "success",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert r3.returncode == 0, r3.stderr
    r4 = subprocess.run(
        ["sh", str(script_path), "capture-tree", "smoke_env"],
        env={
            **clean_env,
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "UV_BIN": str(uv_tree_stub),
            "RESOLUTION": "lowest-direct",
            "PRERELEASE": "disallow",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert r4.returncode == 0, r4.stderr
    r5 = subprocess.run(
        ["sh", str(script_path), "capture-tree", "matrix_env"],
        env={
            **clean_env,
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "UV_BIN": str(uv_tree_stub),
            "CELL_ID": "M1",
            "RESOLUTION": "lowest-direct",
            "PRERELEASE": "disallow",
            "FORK_STRATEGY": "fewest",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert r5.returncode == 0, r5.stderr
    summary_text = summary_file.read_text(encoding="utf-8")
    assert "### Dependency Matrix Result: M1" in summary_text
    assert "| `M1` | `lowest-direct` | `disallow` | `fewest` | **success** |" in summary_text
    assert "### Dependency Tree (lowest-direct / disallow)" in summary_text
    assert "### Dependency Tree (M1: lowest-direct / disallow / fewest)" in summary_text
    assert "findfmt v1.4.3" in summary_text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_run_rust_fuzz_corpus_discovers_targets_and_wires_perf_workflow(
    tmp_path: Path,
) -> None:
    """Verify perf-and-fuzz.yml delegates to run_rust_fuzz_corpus.sh and executes discovered targets."""
    perf_wf = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "perf-and-fuzz.yml").read_text("utf-8"),
    )
    fuzz_steps = perf_wf["jobs"]["rust-proptest-fuzz"]["steps"]
    corpus_step = next(s for s in fuzz_steps if "Seed Corpus" in str(s.get("name", "")))
    assert corpus_step["run"] == "./tools/workflows/run_rust_fuzz_corpus.sh"
    script_path = REPO_ROOT / "tools" / "workflows" / "run_rust_fuzz_corpus.sh"
    fuzz_dir = tmp_path / "fuzz"
    (fuzz_dir / "fuzz_targets").mkdir(parents=True)
    (fuzz_dir / "seed_corpus").mkdir(parents=True)
    (fuzz_dir / "Cargo.toml").write_text("[package]\nname = 'stub'\n", encoding="utf-8")
    (fuzz_dir / "seed_corpus" / "a.txt").write_text("seed-a", encoding="utf-8")
    (fuzz_dir / "seed_corpus" / "b.txt").write_text("seed-b", encoding="utf-8")
    for target in ("fuzz_alpha", "fuzz_beta"):
        (fuzz_dir / "fuzz_targets" / f"{target}.rs").write_text(
            "// harness\n",
            encoding="utf-8",
        )

    target_dir = tmp_path / "custom_target"
    run_log = tmp_path / "fuzz_runs.log"
    cargo_stub = _write_executable(
        tmp_path / "cargo_stub",
        "#!/bin/sh\n"
        'printf "cargo:%s\\n" "$*" >> "$FUZZ_RUN_LOG"\n'
        'mkdir -p "$CARGO_TARGET_DIR/debug"\n'
        "for t in fuzz_alpha fuzz_beta; do\n"
        '  printf "#!/bin/sh\\nprintf \\"%s:%%s\\\\n\\" \\"\\$*\\" >> \\"\\$FUZZ_RUN_LOG\\"\\n" "$t" '
        '> "$CARGO_TARGET_DIR/debug/$t"\n'
        '  chmod +x "$CARGO_TARGET_DIR/debug/$t"\n'
        "done\n",
    )
    proc = subprocess.run(
        ["sh", str(script_path)],
        env={
            **os.environ,
            "FINDFMT_FUZZ_DIR": str(fuzz_dir),
            "CARGO_BIN": str(cargo_stub),
            "CARGO_TARGET_DIR": str(target_dir),
            "FUZZ_RUN_LOG": str(run_log),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    logged = run_log.read_text(encoding="utf-8").splitlines()
    assert logged[0] == f"cargo:build --manifest-path {fuzz_dir}/Cargo.toml --locked --bins"
    assert any(line.startswith("fuzz_alpha:") and "a.txt" in line and "b.txt" in line for line in logged)
    assert any(line.startswith("fuzz_beta:") and "a.txt" in line and "b.txt" in line for line in logged)
    shutil.rmtree(fuzz_dir / "seed_corpus")
    (fuzz_dir / "seed_corpus").mkdir()
    empty_proc = subprocess.run(
        ["sh", str(script_path)],
        env={
            **os.environ,
            "FINDFMT_FUZZ_DIR": str(fuzz_dir),
            "CARGO_BIN": str(tmp_path / "cargo_must_not_run_on_empty_corpus"),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert empty_proc.returncode == 1
    assert "no seed corpus files found" in empty_proc.stderr
