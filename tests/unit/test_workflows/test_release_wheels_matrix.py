"""Unit tests for cross-platform PyO3/maturin-action wheel matrix and release publishing (#598)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tests.unit.conftest import REPO_ROOT, load_repo_yaml

ACTION_SHA_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
SMOKE_HELPER = REPO_ROOT / "tools" / "workflows" / "ci_packaging_smoke.sh"
EXPECTED_WHEEL_MATRIX: tuple[dict[str, str], ...] = (
    {
        "label": "linux-manylinux-x86_64",
        "runner": "ubuntu-latest",
        "target": "x86_64-unknown-linux-gnu",
        "manylinux": "2_17",
        "container": "",
        "python_arch": "x64",
        "smoke_mode": "host",
    },
    {
        "label": "linux-manylinux-aarch64",
        "runner": "ubuntu-24.04-arm",
        "target": "aarch64-unknown-linux-gnu",
        "manylinux": "2_17",
        "container": "",
        "python_arch": "arm64",
        "smoke_mode": "host",
    },
    {
        "label": "linux-musllinux-x86_64",
        "runner": "ubuntu-latest",
        "target": "x86_64-unknown-linux-musl",
        "manylinux": "musllinux_1_2",
        "container": "quay.io/pypa/musllinux_1_2_x86_64:latest",
        "python_arch": "x64",
        "smoke_mode": "musl",
    },
    {
        "label": "linux-musllinux-aarch64",
        "runner": "ubuntu-24.04-arm",
        "target": "aarch64-unknown-linux-musl",
        "manylinux": "musllinux_1_2",
        "container": "quay.io/pypa/musllinux_1_2_aarch64:latest",
        "python_arch": "arm64",
        "smoke_mode": "musl",
    },
    {
        "label": "macos-x86_64",
        "runner": "macos-15-intel",
        "target": "x86_64-apple-darwin",
        "manylinux": "",
        "container": "",
        "python_arch": "x64",
        "smoke_mode": "host",
    },
    {
        "label": "macos-arm64",
        "runner": "macos-latest",
        "target": "aarch64-apple-darwin",
        "manylinux": "",
        "container": "",
        "python_arch": "arm64",
        "smoke_mode": "host",
    },
    {
        "label": "windows-x64",
        "runner": "windows-latest",
        "target": "x86_64-pc-windows-msvc",
        "manylinux": "",
        "container": "",
        "python_arch": "x64",
        "smoke_mode": "host",
    },
    {
        "label": "windows-arm64",
        "runner": "windows-11-arm",
        "target": "aarch64-pc-windows-msvc",
        "manylinux": "",
        "container": "",
        "python_arch": "arm64",
        "smoke_mode": "host",
    },
)


def test_maturin_pyproject_mo_inclusion_and_dependabot_group() -> None:
    """Verify [tool.maturin] packages compiled .mo catalogs and Dependabot tracks maturin-action (#598)."""
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        pyproject = tomllib.load(f)

    maturin_cfg = pyproject["tool"]["maturin"]
    assert maturin_cfg["module-name"] == "findfmt._rust_ext"
    assert maturin_cfg["python-source"] == "src"
    assert maturin_cfg["include"] == [
        {"path": "src/findfmt/locale/*/LC_MESSAGES/*.mo", "format": "wheel"},
    ]
    assert set(maturin_cfg["exclude"]) == {"**/*.po", "**/*.pot"}
    dependabot = load_repo_yaml(".github/dependabot.yml")
    gha_entry = next(u for u in dependabot["updates"] if u["package-ecosystem"] == "github-actions")
    assert gha_entry["groups"]["maturin"] == {"patterns": ["PyO3/maturin-action*"]}


def test_release_wheels_matrix_targets_pinning_and_verifiers() -> None:
    """Validate all 8 PyO3/maturin-action release targets, SHA pinning, and smoke checks (#598)."""
    rel = load_repo_yaml(".github/workflows/release.yml")
    caller = rel["jobs"]["build-distributions"]
    assert caller["needs"] == "verify-release"
    assert caller["permissions"] == {"contents": "read"}
    assert caller["uses"] == "./.github/workflows/_release-wheels.yml"
    wf = load_repo_yaml(".github/workflows/_release-wheels.yml")
    assert wf["permissions"] == {"contents": "read"}
    assert wf["env"] == {"RELEASE_TAG": "${{ inputs.release_tag }}"}
    for job_id, job in wf["jobs"].items():
        assert isinstance(
            job.get("timeout-minutes"),
            int,
        ), f"{job_id} missing timeout-minutes"
        for step in job["steps"]:
            if "uses" in step:
                uses = str(step["uses"])
                assert ACTION_SHA_RE.fullmatch(uses) is not None, f"Unpinned action in {job_id}: {uses!r}"

    build_job = wf["jobs"]["build-wheels"]
    assert build_job["strategy"]["fail-fast"] is False
    matrix_items = [
        {k: str(v) for k, v in item.items()} for item in build_job["strategy"]["matrix"]["include"]
    ]
    assert tuple(matrix_items) == EXPECTED_WHEEL_MATRIX
    steps = build_job["steps"]
    names = [str(s.get("name")) for s in steps]
    i18n_idx = names.index("Compile Message Catalogs for Wheel Packaging")
    maturin_idx = names.index("Build Native Wheel via Maturin")
    ver_idx = names.index("Verify Built Wheel Version Matches Release Tag")
    twine_idx = names.index("Verify Wheel Metadata with Twine")
    contents_idx = names.index("Verify Wheel Contents")
    host_smoke_idx = names.index("Smoke-Test Native Wheel on Host OS")
    musl_smoke_idx = names.index("Smoke-Test Musllinux Wheel in Container")
    upload_idx = names.index("Upload Platform Wheel Artifact")
    assert i18n_idx < maturin_idx < ver_idx < twine_idx < contents_idx < host_smoke_idx < upload_idx
    assert contents_idx < musl_smoke_idx < upload_idx
    assert (
        steps[contents_idx]["run"]
        == "uv run --no-sync python tools/workflows/verify_wheel_contents.py dist-wheel"
    )
    maturin_step = steps[maturin_idx]
    assert str(maturin_step["uses"]).startswith("PyO3/maturin-action@")
    maturin_with = maturin_step["with"]
    assert re.fullmatch(r"v\d+\.\d+\.\d+", str(maturin_with["maturin-version"])) is not None
    assert maturin_with["target"] == "${{ matrix.target }}"
    assert maturin_with["manylinux"] == "${{ matrix.manylinux }}"
    assert maturin_with["container"] == "${{ matrix.container }}"
    maturin_args = str(maturin_with["args"])
    for flag in (
        "--release",
        "--locked",
        "--compatibility pypi",
        "--manifest-path findfmt_rs/Cargo.toml",
    ):
        assert flag in maturin_args


def test_assemble_distributions_publishes_native_pure_and_sdist_artifacts() -> None:
    """Verify assemble-distributions combines 8 native wheels + pure wheel + sdist for PyPI/GHCR (#598)."""
    wf = load_repo_yaml(".github/workflows/_release-wheels.yml")
    assemble = wf["jobs"]["assemble-distributions"]
    assert assemble["needs"] == "build-wheels"
    steps_by_name = {str(s.get("name")): s for s in assemble["steps"]}
    dl = steps_by_name["Download Platform Wheel Artifacts"]["with"]
    assert dl == {"pattern": "wheel-*", "merge-multiple": True, "path": "dist"}
    build_run = str(
        steps_by_name["Build Pure-Python Fallback Wheel and Source Distribution"]["run"],
    )
    assert "HATCH_MATURIN_DISABLE=1 uv build --wheel --out-dir dist" in build_run
    assert "uv build --sdist --out-dir dist" in build_run
    smoke_run = str(
        steps_by_name["Smoke-Test Pure-Python Fallback Wheel and Source Distribution"]["run"],
    )
    assert "pure-wheel-archive" in smoke_run
    assert "dist/*-py3-none-any.whl" in smoke_run
    assert "sdist --python 3.15 --env sdist_env dist/*.tar.gz" in smoke_run
    ver_run = str(steps_by_name["Verify Built Version Matches Release Tag"]["run"])
    assert "--expect-wheels 9" in ver_run
    rel_jobs = load_repo_yaml(".github/workflows/release.yml")["jobs"]
    for consumer in (
        "publish-testpypi",
        "publish-pypi",
        "create-github-release",
        "containerize",
    ):
        needs = rel_jobs[consumer]["needs"]
        needs_set = {needs} if isinstance(needs, str) else set(needs)
        assert "build-distributions" in needs_set


def _make_exec(path: Path, body: str) -> Path:
    """Write an executable POSIX shell stub script at `path`."""
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell smoke helper test")
def test_ci_packaging_smoke_pure_wheel_archive_and_musl_wheel_modes(
    tmp_path: Path,
) -> None:
    """Exercise pure-wheel-archive and musl-wheel modes in ci_packaging_smoke.sh with stubs (#598)."""
    call_log = tmp_path / "calls.log"
    pure_whl = tmp_path / "findfmt-1.4.4-py3-none-any.whl"
    pure_whl.write_text("pure-wheel-bytes", encoding="utf-8")
    musl_whl = tmp_path / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl"
    musl_whl.write_text("musl-wheel-bytes", encoding="utf-8")
    uv_stub = _make_exec(
        tmp_path / "uv-stub",
        "#!/bin/sh\n"
        'printf "uv:%s\\n" "$*" >> "$SMOKE_CALL_LOG"\n'
        'if [ "$1" = "venv" ]; then\n'
        '  last=""\n'
        '  for a in "$@"; do last="$a"; done\n'
        '  mkdir -p "$last/bin"\n'
        '  printf "#!/bin/sh\\nprintf \\"venv-py:%%s\\\\n\\" \\"\\$*\\" >> \\"\\$SMOKE_CALL_LOG\\"\\n"'
        ' > "$last/bin/python"\n'
        '  chmod +x "$last/bin/python"\n'
        'elif [ "$1" = "export" ]; then\n'
        '  prev=""\n'
        '  for a in "$@"; do\n'
        '    [ "$prev" = "--output-file" ] && printf "identify==2.6.20 --hash=sha256:aa\\n" > "$a"\n'
        '    prev="$a"\n'
        "  done\n"
        "fi\n",
    )
    docker_stub = _make_exec(
        tmp_path / "docker-stub",
        '#!/bin/sh\nprintf "docker:%s\\n" "$*" >> "$SMOKE_CALL_LOG"\n',
    )
    env = {
        **os.environ,
        "UV_BIN": str(uv_stub),
        "DOCKER_BIN": str(docker_stub),
        "FINDFMT_SMOKE_WHEEL_SCRIPT": "tools/smoke_wheel.py",
        "SMOKE_CALL_LOG": str(call_log),
    }
    proc_pure = subprocess.run(
        [
            "sh",
            str(SMOKE_HELPER),
            "pure-wheel-archive",
            "--python",
            "3.15",
            "--env",
            str(tmp_path / "p"),
            str(pure_whl),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_pure.returncode == 0, proc_pure.stderr
    proc_musl = subprocess.run(
        [
            "sh",
            str(SMOKE_HELPER),
            "musl-wheel",
            "--image",
            "quay.io/pypa/musllinux_1_2_x86_64:latest",
            str(musl_whl),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_musl.returncode == 0, proc_musl.stderr
    logged = call_log.read_text(encoding="utf-8")
    assert f"venv-py:tools/smoke_wheel.py --wheel {pure_whl} --pure-python" in logged
    assert "docker:run --rm" in logged
    assert "quay.io/pypa/musllinux_1_2_x86_64:latest /bin/sh /smoke_work/musl-inner.sh" in logged
    bad_usage = subprocess.run(
        ["sh", str(SMOKE_HELPER), "musl-wheel", "--bad"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_usage.returncode == 2
