"""Behavioral unit tests for SHELL_TARGETS and ci_packaging_smoke.sh (#807, #815)."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from tools.quality_targets import SHELL_TARGETS

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_executable(path: Path, content: str) -> Path:
    """Write a POSIX shell stub and mark it executable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def test_shell_targets_cover_every_tools_script_and_executable_shebang() -> None:
    """Verify SHELL_TARGETS includes all tools/**/*.sh scripts with POSIX shebangs and +x mode."""
    discovered_tools = sorted(
        p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "tools").rglob("*.sh")
    )
    assert len(discovered_tools) >= 8
    assert (".clusterfuzzlite/build.sh", *discovered_tools) == SHELL_TARGETS
    for rel_path in SHELL_TARGETS:
        script_path = REPO_ROOT / rel_path
        assert script_path.is_file(), f"Missing shell target: {rel_path}"
        first_line = script_path.read_text(encoding="utf-8").splitlines()[0]
        if rel_path.startswith("tools/"):
            assert first_line == "#!/bin/sh", f"{rel_path} must use POSIX #!/bin/sh shebang"
        else:
            assert first_line.startswith(
                "#!/bin/",
            ), f"{rel_path} has unexpected shebang {first_line!r}"

        if sys.platform != "win32":
            assert os.access(script_path, os.X_OK), f"{rel_path} must be executable"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_ci_packaging_smoke_modes_and_windows_venv_fallback(tmp_path: Path) -> None:
    """Verify offline --require-hashes installs for pure-wheel, wheel, sdist, and error paths."""
    script_path = REPO_ROOT / "tools" / "workflows" / "ci_packaging_smoke.sh"
    calls_log = tmp_path / "calls.log"
    smoke_stub = _write_executable(
        tmp_path / "smoke_stub.py",
        '#!/bin/sh\nprintf "smoke:%s\\n" "$*" >> "$CALLS_LOG"\n',
    )
    uv_stub = _write_executable(
        tmp_path / "uv_stub",
        "#!/bin/sh\n"
        'printf "uv:%s:disable=%s\\n" "$*" "${HATCH_MATURIN_DISABLE:-}" >> "$CALLS_LOG"\n'
        'if [ "$1" = "build" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "--out-dir" ]; then\n'
        '      mkdir -p "$arg"\n'
        '      printf "pure-bytes" > "$arg/findfmt-1.4.3-py3-none-any.whl"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        'elif [ "$1" = "export" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "--output-file" ]; then\n'
        '      printf "identify==2.6.20 --hash=sha256:%064d\\n" 1 > "$arg"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        'elif [ "$1" = "pip" ] && [ "$2" = "install" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "-r" ] && [ -f "$arg" ]; then\n'
        '      printf "req:%s\\n" "$(cat "$arg")" >> "$CALLS_LOG"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        'elif [ "$1" = "venv" ]; then\n'
        '  last=""\n'
        '  for arg in "$@"; do last="$arg"; done\n'
        '  case "$last" in\n'
        "    *win_smoke)\n"
        '      mkdir -p "$last/Scripts"\n'
        '      printf "#!/bin/sh\\nexec \\"\\$@\\"\\n" > "$last/Scripts/python.exe"\n'
        '      chmod +x "$last/Scripts/python.exe"\n'
        "      ;;\n"
        "    *empty_env)\n"
        '      mkdir -p "$last"\n'
        "      ;;\n"
        "    *)\n"
        '      mkdir -p "$last/bin"\n'
        '      printf "#!/bin/sh\\nexec \\"\\$@\\"\\n" > "$last/bin/python"\n'
        '      chmod +x "$last/bin/python"\n'
        "      ;;\n"
        "  esac\n"
        "fi\n",
    )
    env = {
        **os.environ,
        "UV_BIN": str(uv_stub),
        "FINDFMT_SMOKE_WHEEL_SCRIPT": str(smoke_stub),
        "CALLS_LOG": str(calls_log),
    }
    pure_work = tmp_path / "pure_work"
    res_pure = subprocess.run(
        ["sh", str(script_path), "pure-wheel", str(pure_work)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_pure.returncode == 0, res_pure.stderr
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    native_whl = dist_dir / "findfmt-1.4.3-cp311-abi3-win_amd64.whl"
    native_whl.write_text("whl", encoding="utf-8")
    sdist_tar = dist_dir / "findfmt-1.4.3.tar.gz"
    sdist_tar.write_text("sdist", encoding="utf-8")
    res_win = subprocess.run(
        [
            "sh",
            str(script_path),
            "wheel",
            "--python",
            "3.11",
            "--env",
            str(tmp_path / "win_smoke"),
            str(native_whl),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_win.returncode == 0, res_win.stderr
    res_sdist = subprocess.run(
        [
            "sh",
            str(script_path),
            "sdist",
            "--python",
            "3.15",
            "--env",
            str(tmp_path / "sdist_env"),
            str(sdist_tar),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_sdist.returncode == 0, res_sdist.stderr
    logged = calls_log.read_text(encoding="utf-8")
    pure_sha = hashlib.sha256(b"pure-bytes").hexdigest()
    whl_sha = hashlib.sha256(b"whl").hexdigest()
    sdist_sha = hashlib.sha256(b"sdist").hexdigest()
    assert ":disable=1" in logged
    assert "uv:export --frozen --no-dev --no-emit-project --format=requirements-txt --hashes" in logged
    assert (
        "uv:export --frozen --no-dev --group build --no-emit-project --format=requirements-txt --hashes"
        in logged
    )
    assert f"req:findfmt==1.4.3 --hash=sha256:{pure_sha}" in logged
    assert f"req:findfmt==1.4.3 --hash=sha256:{whl_sha}" in logged
    assert f"req:findfmt==1.4.3 --hash=sha256:{sdist_sha}" in logged
    assert "--no-build-isolation --no-deps --no-index --offline" in logged
    assert f"--wheel {pure_work}/dist-pure/findfmt-1.4.3-py3-none-any.whl --pure-python" in logged
    assert f"smoke:--wheel {native_whl} --expect-rust" in logged
    assert f"smoke:--sdist {sdist_tar} --expect-rust" in logged
    res_missing_py = subprocess.run(
        [
            "sh",
            str(script_path),
            "wheel",
            "--python",
            "3.11",
            "--env",
            str(tmp_path / "empty_env"),
            str(native_whl),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_missing_py.returncode == 1
    assert "no python interpreter found" in res_missing_py.stderr
    res_bad_mode = subprocess.run(
        ["sh", str(script_path), "unknown-mode"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_bad_mode.returncode == 2


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_ci_packaging_smoke_refuse_python_enforces_pip_rejection(
    tmp_path: Path,
) -> None:
    """Verify refuse-python passes --no-index --no-deps and requires Python incompatibility rejection."""
    script_path = REPO_ROOT / "tools" / "workflows" / "ci_packaging_smoke.sh"
    whl = tmp_path / "findfmt-1.4.3-cp311-abi3-linux_x86_64.whl"
    whl.write_text("whl", encoding="utf-8")
    uv_stub = _write_executable(
        tmp_path / "uv_refuse_stub",
        "#!/bin/sh\n"
        'if [ "$1" = "venv" ]; then\n'
        '  last=""\n'
        '  for arg in "$@"; do last="$arg"; done\n'
        '  mkdir -p "$last/bin"\n'
        "  cat > \"$last/bin/python\" <<'EOF'\n"
        "#!/bin/sh\n"
        'expected="-m pip install --disable-pip-version-check --no-index --no-deps"\n'
        'if [ "$1 $2 $3 $4 $5 $6" != "$expected" ] || [ ! -f "$7" ]; then\n'
        '  echo "unexpected pip invocation: $*" >&2\n'
        "  exit 9\n"
        "fi\n"
        'case "${PIP_STUB_MODE:-refuse_req}" in\n'
        "  refuse_req)\n"
        '    echo "ERROR: Package requires a different Python: 3.10.14 not in >=3.11" >&2\n'
        "    exit 1\n"
        "    ;;\n"
        "  refuse_tag)\n"
        '    echo "ERROR: $7 is not a supported wheel on this platform." >&2\n'
        "    exit 1\n"
        "    ;;\n"
        "  accept)\n"
        "    exit 0\n"
        "    ;;\n"
        "  network)\n"
        '    echo "ERROR: Connection reset by peer" >&2\n'
        "    exit 1\n"
        "    ;;\n"
        "esac\n"
        "EOF\n"
        '  chmod +x "$last/bin/python"\n'
        "fi\n",
    )
    for mode, expected_rc in (
        ("refuse_req", 0),
        ("refuse_tag", 0),
        ("accept", 1),
        ("network", 1),
    ):
        proc = subprocess.run(
            [
                "sh",
                str(script_path),
                "refuse-python",
                "--python",
                "3.10",
                "--env",
                str(tmp_path / f"env_{mode}"),
                str(whl),
            ],
            env={**os.environ, "UV_BIN": str(uv_stub), "PIP_STUB_MODE": mode},
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == expected_rc, (mode, proc.stdout, proc.stderr)
