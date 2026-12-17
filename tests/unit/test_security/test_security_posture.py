"""Regression tests for dependency hash pinning, packaging security, SECURITY.md, and FIFO safety."""

from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
import tomllib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from findfmt.classifier import extract_shebang
from tests.unit.conftest import REPO_ROOT

ROOT = REPO_ROOT
IMAGE_DIGEST_RE = re.compile(r"^FROM\s+\S+@sha256:[0-9a-f]{64}(?:\s+AS\s+\S+)?$")
HASH_FLAG_RE = re.compile(r"--hash=sha256:[0-9a-f]{64}\b")


def _join_shell_continuations(script_text: str) -> list[str]:
    """Collapse trailing-backslash shell line continuations into logical command lines."""
    logical_lines: list[str] = []
    buffer = ""
    for raw_line in script_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.endswith("\\"):
            buffer = f"{buffer} {stripped[:-1].strip()}".strip()
        else:
            logical_lines.append(f"{buffer} {stripped}".strip())
            buffer = ""

    if buffer:
        logical_lines.append(buffer)

    return logical_lines


def test_extract_shebang_fifo_never_blocks(tmp_path: Path) -> None:
    """Verify standalone extract_shebang opens with O_NONBLOCK + fstat and skips FIFOs."""
    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "shebang.pipe"
        os.mkfifo(fifo_path)
        with (
            patch("os.open", wraps=os.open) as spy_open,
            patch("os.read", wraps=os.read) as spy_read,
        ):
            assert extract_shebang(fifo_path) is None

        assert spy_open.called
        assert (spy_open.call_args.args[1] & getattr(os, "O_NONBLOCK", 0)) != 0
        spy_read.assert_not_called()

    mock_path = tmp_path / "mock_shebang.pipe"
    mock_path.write_text("#!/bin/sh\necho 1\n", encoding="utf-8")
    mock_stat = MagicMock(spec=os.stat_result)
    mock_stat.st_mode = stat.S_IFIFO | 0o600
    with (
        patch("os.open", return_value=77),
        patch("os.fstat", return_value=mock_stat),
        patch("os.read") as mock_read,
        patch("os.close") as mock_close,
    ):
        assert extract_shebang(mock_path) is None

    mock_read.assert_not_called()
    mock_close.assert_called_once_with(77)


def test_clusterfuzzlite_dockerfile_pins_all_dependencies_by_hash() -> None:
    """Verify .clusterfuzzlite/Dockerfile has no unpinned curl|sh or pip commands (#85, #86)."""
    dockerfile = (ROOT / ".clusterfuzzlite" / "Dockerfile").read_text(encoding="utf-8")
    from_lines = [
        line.strip() for line in dockerfile.splitlines() if line.strip().upper().startswith("FROM ")
    ]
    assert len(from_lines) >= 2
    for line in from_lines:
        assert IMAGE_DIGEST_RE.match(line), f"Unpinned Dockerfile stage: {line!r}"

    assert "sh.rustup.rs" not in dockerfile
    assert "curl " not in dockerfile
    assert "wget " not in dockerfile
    for line in dockerfile.splitlines():
        if "pip install" in line:
            assert "--require-hashes" in line, f"pip install missing --require-hashes: {line!r}"

    build_reqs = (ROOT / ".clusterfuzzlite" / "build-requirements.txt").read_text(
        encoding="utf-8",
    )
    assert re.search(r"^maturin==\d+\.\d+\.\d+", build_reqs, re.MULTILINE)
    assert HASH_FLAG_RE.search(build_reqs)


def test_build_dependency_group_mirrors_build_system_and_is_locked() -> None:
    """Verify [dependency-groups].build mirrors [build-system].requires and is hash-locked (#815)."""
    with (ROOT / "pyproject.toml").open("rb") as f:
        pyproject = tomllib.load(f)

    build_requires = sorted(pyproject["build-system"]["requires"])
    build_group = sorted(pyproject["dependency-groups"]["build"])
    assert build_group == build_requires
    assert {"include-group": "build"} in pyproject["dependency-groups"]["dev"]
    with (ROOT / "uv.lock").open("rb") as f:
        uv_lock = tomllib.load(f)

    locked_with_hashes: set[str] = set()
    for pkg in uv_lock.get("package", []):
        wheels = pkg.get("wheel", [])
        sdist = pkg.get("sdist", {})
        has_hash = any("hash" in w for w in wheels) or ("hash" in sdist)
        if has_hash:
            locked_with_hashes.add(str(pkg["name"]).lower())

    for spec in build_requires:
        pkg_name = spec.split(";")[0].split(">=")[0].split("==")[0].strip().lower()
        assert pkg_name in locked_with_hashes, f"{pkg_name!r} missing SHA-256 hashes in uv.lock"


def test_container_and_ci_packaging_scripts_enforce_offline_hash_pinning() -> None:
    """Guard Dockerfile, container_install_wheel.sh, and ci_packaging_smoke.sh (#87-#91, #815)."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "pip install" not in dockerfile, "Dockerfile must delegate wheel installs to helper script"
    container_lines = [
        line
        for line in _join_shell_continuations(
            (ROOT / "tools" / "container_install_wheel.sh").read_text(encoding="utf-8"),
        )
        if "pip install" in line
    ]
    assert len(container_lines) >= 1
    for cmd in container_lines:
        for required_flag in (
            "--no-config",
            "--no-deps",
            "--no-index",
            "--offline",
            "--only-binary findfmt",
            "--require-hashes",
            "-r ",
        ):
            assert required_flag in cmd, f"container_install_wheel.sh missing {required_flag!r}: {cmd!r}"

    smoke_lines = [
        line
        for line in _join_shell_continuations(
            (ROOT / "tools" / "workflows" / "ci_packaging_smoke.sh").read_text(
                encoding="utf-8",
            ),
        )
        if "pip install" in line
    ]
    assert len(smoke_lines) == 6
    stdlib_pip_cmds = [cmd for cmd in smoke_lines if "-m pip install" in cmd]
    uv_pip_cmds = [cmd for cmd in smoke_lines if "-m pip install" not in cmd]
    assert len(stdlib_pip_cmds) == 3
    refuse_cmds = [cmd for cmd in stdlib_pip_cmds if "--require-hashes" not in cmd]
    musl_pip_cmds = [cmd for cmd in stdlib_pip_cmds if "--require-hashes" in cmd]
    assert len(refuse_cmds) == 1
    assert "--disable-pip-version-check" in refuse_cmds[0]
    assert "--no-index" in refuse_cmds[0]
    assert "--no-deps" in refuse_cmds[0]
    assert len(musl_pip_cmds) == 2
    for cmd in musl_pip_cmds:
        for required_flag in (
            "--isolated",
            "--disable-pip-version-check",
            "--no-deps",
            "--require-hashes",
            "-r ",
        ):
            assert required_flag in cmd, f"musl-wheel pip install missing {required_flag!r}: {cmd!r}"

    musl_wheel_cmd = next(cmd for cmd in musl_pip_cmds if "--find-links" in cmd)
    assert "--no-index" in musl_wheel_cmd
    assert "--only-binary findfmt" in musl_wheel_cmd
    local_archive_cmds = [cmd for cmd in uv_pip_cmds if "--find-links" in cmd]
    assert len(local_archive_cmds) == 2
    for cmd in uv_pip_cmds:
        for required_flag in ("--no-config", "--no-deps", "--require-hashes", "-r "):
            assert required_flag in cmd, f"ci_packaging_smoke.sh missing {required_flag!r}: {cmd!r}"

    for cmd in local_archive_cmds:
        assert "--no-index" in cmd
        assert "--offline" in cmd


def test_security_md_documents_disclosure_sla_and_hybrid_rust_posture() -> None:
    """Verify SECURITY.md documents coordinated disclosure timelines and hybrid Rust controls."""
    security_md = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    for required in (
        "48 hours",
        "90-day coordinated disclosure",
        "findfmt_rs",
        "#![forbid(unsafe_code)]",
        "PanicException",
        "2,048",
        "O_NONBLOCK",
        "proptest",
        "cargo-fuzz",
        "cargo-audit",
        "pip-audit",
        "tools/workflows/ci_security_audit.sh",
    ):
        assert required in security_md, (
            f"SECURITY.md missing expected security governance detail: {required!r}"
        )


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_ci_security_audit_script_behavior_and_error_paths(tmp_path: Path) -> None:
    """Verify tools/workflows/ci_security_audit.sh runs cargo audit, cargo deny check, and pip-audit."""
    script_path = ROOT / "tools" / "workflows" / "ci_security_audit.sh"
    calls_log = tmp_path / "audit_calls.log"
    manifest = tmp_path / "Cargo.toml"
    lockfile = tmp_path / "Cargo.lock"
    fuzz_lockfile = tmp_path / "fuzz.Cargo.lock"
    manifest.write_text("[package]\nname = 'stub'\n", encoding="utf-8")
    lockfile.write_text("version = 4\n", encoding="utf-8")
    fuzz_lockfile.write_text("version = 4\n", encoding="utf-8")
    cargo_stub = tmp_path / "cargo_stub"
    cargo_stub.write_text(
        "#!/bin/sh\n"
        'printf "cargo:%s\\n" "$*" >> "$CALLS_LOG"\n'
        'if [ "${FAIL_STAGE:-}" = "$1" ]; then exit 7; fi\n',
        encoding="utf-8",
    )
    cargo_stub.chmod(0o755)
    uv_stub = tmp_path / "uv_stub"
    uv_stub.write_text(
        "#!/bin/sh\n"
        'printf "uv:%s\\n" "$*" >> "$CALLS_LOG"\n'
        'if [ "${FAIL_STAGE:-}" = "$1" ]; then exit 8; fi\n'
        'if [ "$1" = "export" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "--output-file" ]; then\n'
        '      printf "identify==2.6.20 --hash=sha256:%064d\\n" 1 > "$arg"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        'elif [ "$1" = "run" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "-r" ] && [ -f "$arg" ]; then\n'
        '      printf "req:%s\\n" "$(cat "$arg")" >> "$CALLS_LOG"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        "fi\n",
        encoding="utf-8",
    )
    uv_stub.chmod(0o755)
    work_dir = tmp_path / "tmp_work"
    work_dir.mkdir()
    base_env = {
        **os.environ,
        "CALLS_LOG": str(calls_log),
        "CARGO_BIN": str(cargo_stub),
        "UV_BIN": str(uv_stub),
        "FINDFMT_CARGO_MANIFEST": str(manifest),
        "FINDFMT_CARGO_LOCK": str(lockfile),
        "FINDFMT_FUZZ_CARGO_LOCK": str(fuzz_lockfile),
        "TMPDIR": str(work_dir),
    }
    ok = subprocess.run(
        ["sh", str(script_path)],
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr
    assert list(work_dir.iterdir()) == []
    recorded = calls_log.read_text(encoding="utf-8").splitlines()
    assert recorded[0] == f"cargo:audit --file {lockfile} --deny warnings --ignore RUSTSEC-2024-0436"
    assert recorded[1] == f"cargo:audit --file {fuzz_lockfile} --deny warnings"
    assert recorded[2] == f"cargo:deny --manifest-path {manifest} check"
    assert recorded[3] == "uv:sync --locked --all-groups"
    assert recorded[4].startswith(
        "uv:export --quiet --frozen --all-groups --no-emit-project --format=requirements-txt --hashes "
        "--output-file ",
    )
    assert recorded[5].startswith(
        "uv:run --no-sync pip-audit --strict --require-hashes --disable-pip --progress-spinner off -r ",
    )
    assert recorded[6].startswith("req:identify==2.6.20 --hash=sha256:")
    bad_arg = subprocess.run(
        ["sh", str(script_path), "--extra"],
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_arg.returncode == 2
    assert "usage:" in bad_arg.stderr
    no_manifest = subprocess.run(
        ["sh", str(script_path)],
        env={**base_env, "FINDFMT_CARGO_MANIFEST": str(tmp_path / "missing.toml")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert no_manifest.returncode == 1
    assert "Cargo manifest not found" in no_manifest.stderr
    no_lock = subprocess.run(
        ["sh", str(script_path)],
        env={**base_env, "FINDFMT_CARGO_LOCK": str(tmp_path / "missing.lock")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert no_lock.returncode == 1
    assert "Cargo lockfile not found" in no_lock.stderr
    no_fuzz_lock = subprocess.run(
        ["sh", str(script_path)],
        env={**base_env, "FINDFMT_FUZZ_CARGO_LOCK": str(tmp_path / "missing-fuzz.lock")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert no_fuzz_lock.returncode == 1
    assert "Fuzz Cargo lockfile not found" in no_fuzz_lock.stderr
    for fail_stage, expected_calls in (
        ("audit", 1),
        ("deny", 3),
        ("sync", 4),
        ("export", 5),
        ("run", 6),
    ):
        calls_log.unlink(missing_ok=True)
        failed = subprocess.run(
            ["sh", str(script_path)],
            env={**base_env, "FAIL_STAGE": fail_stage},
            capture_output=True,
            text=True,
            check=False,
        )
        assert failed.returncode in {7, 8}
        assert len(calls_log.read_text(encoding="utf-8").splitlines()) == expected_calls
        assert list(work_dir.iterdir()) == []
