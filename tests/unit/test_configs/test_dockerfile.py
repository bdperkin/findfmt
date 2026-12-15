"""Container image build: hybrid uv + Rust builder, helper script, and clean runtime (#328, #593)."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from tools.quality_targets import SHELL_TARGETS

from tests.unit.conftest import REPO_ROOT

ROOT = REPO_ROOT
INSTALL_SCRIPT = ROOT / "tools" / "container_install_wheel.sh"
IMAGE_DIGEST_RE = re.compile(r"^FROM\s+\S+@sha256:[0-9a-f]{64}\s+AS\s+(\w+)$")


def _stages() -> dict[str, str]:
    """Return ``{stage name: instructions}`` for the Dockerfile's named stages."""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    parts = re.split(r"^FROM \S+ AS (\w+)$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _containerize_steps() -> list[dict[str, Any]]:
    with (ROOT / ".github" / "workflows" / "release.yml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)["jobs"]["containerize"]["steps"]


def test_dockerfile_all_stages_are_digest_pinned_and_share_debian_release() -> None:
    """Every stage in Dockerfile is pinned by sha256 digest, with no unpinned curl|sh (#86, #593)."""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    from_lines = [line.strip() for line in text.splitlines() if line.strip().upper().startswith("FROM ")]
    stage_names: list[str] = []
    for line in from_lines:
        match = IMAGE_DIGEST_RE.match(line)
        assert match is not None, f"Unpinned or unnamed Dockerfile stage: {line!r}"
        stage_names.append(match.group(1))
        assert "bookworm" in line, f"Stage must share Debian bookworm glibc baseline: {line!r}"

    assert stage_names == ["rust_toolchain", "builder", "runtime"]
    assert "sh.rustup.rs" not in text
    assert "curl " not in text
    assert "wget " not in text


def test_dockerfile_uses_locked_install_and_wheel_helper_script() -> None:
    """Dependencies come from uv.lock and Cargo.lock, and builder delegates to container_install_wheel.sh."""
    builder = _stages()["builder"]
    assert "COPY --from=rust_toolchain /usr/local/cargo /usr/local/cargo" in builder
    assert "COPY --from=rust_toolchain /usr/local/rustup /usr/local/rustup" in builder
    assert "COPY pyproject.toml uv.lock ./" in builder
    assert "uv sync --locked --no-dev --no-install-project" in builder
    assert "COPY findfmt_rs/Cargo.toml findfmt_rs/Cargo.lock ./findfmt_rs/" in builder
    assert "cargo fetch --locked --manifest-path findfmt_rs/Cargo.toml" in builder
    assert "RUN /src/tools/container_install_wheel.sh" in builder
    assert not re.search(
        r"uv pip install[^\n]*\s\.(\s|$)",
        builder,
    ), "must install built wheel --no-deps"
    assert INSTALL_SCRIPT.is_file()
    assert "tools/container_install_wheel.sh" in SHELL_TARGETS
    script_text = INSTALL_SCRIPT.read_text(encoding="utf-8")
    assert "--only-binary findfmt" in script_text
    assert "--no-deps" in script_text
    assert "--no-index" in script_text
    assert "--offline" in script_text
    assert "--require-hashes" in script_text
    assert "import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()" in script_text


def test_dockerfile_runtime_stage_excludes_uv_and_rust_toolchains() -> None:
    """The runtime stage copies only /opt/findfmt, excluding uv, pip, cargo, and rustup (#328, #818)."""
    runtime = _stages()["runtime"]
    copies = re.findall(r"^COPY .*$", runtime, flags=re.MULTILINE)
    assert copies == ["COPY --from=builder /opt/findfmt /opt/findfmt"]
    assert "apt-get upgrade -y --no-install-recommends" in runtime
    assert "/usr/local/bin/pip*" in runtime
    assert "/usr/local/lib/python*/ensurepip" in runtime
    assert "rust_toolchain" not in runtime
    assert "/usr/local/cargo" not in runtime
    assert "/usr/local/rustup" not in runtime
    assert 'ENV PATH="/opt/findfmt/bin:${PATH}"' in runtime
    assert "USER appuser" in runtime


def test_dockerignore_includes_rust_crate_and_filters_artifacts() -> None:
    """The build context keeps findfmt_rs sources, container/fuzz scripts, and dist artifacts (#593)."""
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "findfmt_rs" not in lines
    assert "findfmt_rs/src" not in lines
    assert "findfmt_rs/target" in lines
    assert "findfmt_rs/fuzz" in lines
    assert ".clusterfuzzlite" not in lines
    assert "tests" not in lines
    assert lines.index("tests/*") < lines.index("!tests/__init__.py")
    assert lines.index("tests/*") < lines.index("!tests/fuzz")
    assert "**/*.so" in lines
    assert "**/*.dylib" in lines
    assert lines.index("tools/*") < lines.index("!tools/container_install_wheel.sh")
    assert lines.index("tools/*") < lines.index("!tools/hatch_build.py")
    assert "dist" not in lines
    assert lines.index("dist/*") < lines.index("!dist/*.whl")
    assert lines.index("dist/*") < lines.index("!dist/*.tar.gz")


def test_release_container_installs_and_verifies_the_release_wheel() -> None:
    """The release image is built, verified for version, no toolchains, and active Rust (#328, #593, #807)."""
    steps = _containerize_steps()
    names = [step.get("name") for step in steps]
    download = steps[names.index("Download Distribution Artifacts")]
    assert download["with"] == {"name": "dist", "path": "dist"}
    verify = steps[names.index("Verify Image Version and Contents")]["run"]
    assert verify == './tools/workflows/verify_container_image.sh findfmt:verify "$RELEASE_TAG"'
    assert "tools/workflows/verify_container_image.sh" in SHELL_TARGETS
    verify_script = (ROOT / "tools" / "workflows" / "verify_container_image.sh").read_text(encoding="utf-8")
    assert 'expected="findfmt ${raw_version#v}"' in verify_script
    assert "for tool in uv uvx pip pip3 cargo rustc rustup; do" in verify_script
    assert "if command -v" in verify_script
    assert "import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()" in verify_script
    assert (
        names.index("Download Distribution Artifacts")
        < names.index("Build Image for Verification")
        < names.index("Verify Image Version and Contents")
        < names.index("Build and Push Docker Image")
    )


def test_release_container_publishes_sbom_and_provenance() -> None:
    """The pushed image carries an SBOM and provenance, and a signed attestation of its digest."""
    steps = _containerize_steps()
    push = next(step for step in steps if step.get("name") == "Build and Push Docker Image")
    assert push["with"]["provenance"] == "mode=max"
    assert push["with"]["sbom"] is True
    attest = next(s for s in steps if "actions/attest@" in str(s.get("uses")))
    assert attest["with"]["subject-digest"] == "${{ steps.push.outputs.digest }}"
    assert attest["with"]["push-to-registry"] is True


def _setup_mock_builder_env(tmp_path: Path) -> tuple[Path, Path, Path, dict[str, str]]:
    """Create stub uv and venv python3 binaries recording invocations for container_install_wheel.sh."""
    src_dir = tmp_path / "src"
    (src_dir / "dist").mkdir(parents=True)
    venv_dir = tmp_path / "venv"
    (venv_dir / "bin").mkdir(parents=True)
    work_dir = tmp_path / "work"
    log_file = tmp_path / "calls.log"
    venv_py = venv_dir / "bin" / "python3"
    venv_py.write_text('#!/bin/sh\necho "py:$*" >> "$MOCK_LOG"\n', encoding="utf-8")
    venv_py.chmod(0o755)
    uv_stub = tmp_path / "uv-stub"
    uv_stub.write_text(
        "#!/bin/sh\n"
        'echo "uv:$*:pretend=${SETUPTOOLS_SCM_PRETEND_VERSION_FOR_FINDFMT:-}" >> "$MOCK_LOG"\n'
        'if [ "$1" = "build" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "--out-dir" ]; then\n'
        '      printf "built-native" > "$arg/findfmt-1.4.3-cp311-abi3-linux_x86_64.whl"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        'elif [ "$1" = "pip" ] && [ "$2" = "install" ]; then\n'
        '  prev=""\n'
        '  for arg in "$@"; do\n'
        '    if [ "$prev" = "-r" ] && [ -f "$arg" ]; then\n'
        '      printf "req:%s\\n" "$(cat "$arg")" >> "$MOCK_LOG"\n'
        "    fi\n"
        '    prev="$arg"\n'
        "  done\n"
        "fi\n",
        encoding="utf-8",
    )
    uv_stub.chmod(0o755)
    env = dict(os.environ)
    env.update(
        {
            "FINDFMT_CONTAINER_SRC_DIR": str(src_dir),
            "UV_PROJECT_ENVIRONMENT": str(venv_dir),
            "UV_PYTHON": "/usr/local/bin/python3",
            "FINDFMT_CONTAINER_UV_BIN": str(uv_stub),
            "FINDFMT_CONTAINER_WORK_DIR": str(work_dir),
            "MOCK_LOG": str(log_file),
        },
    )
    env.pop("FINDFMT_VERSION", None)
    return src_dir, work_dir, log_file, env


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX container helper script")
def test_container_install_script_prefers_native_wheel_and_cleans_work_dir(
    tmp_path: Path,
) -> None:
    """When dist/ contains pure and native wheels, hashed native wheels are installed offline (#815)."""
    src_dir, work_dir, log_file, env = _setup_mock_builder_env(tmp_path)
    (src_dir / "dist" / "findfmt-1.4.3-py3-none-any.whl").write_text(
        "pure",
        encoding="utf-8",
    )
    (src_dir / "dist" / "findfmt-1.4.3-cp311-abi3-linux_x86_64.whl").write_text(
        "native",
        encoding="utf-8",
    )
    (src_dir / "dist" / "findfmt-1.4.3-cp311-abi3-macosx_11_0_arm64.whl").write_text(
        "mac",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["sh", str(INSTALL_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not work_dir.exists(), "cleanup trap must remove temporary work directory"
    calls = log_file.read_text(encoding="utf-8")
    linux_sha = hashlib.sha256(b"native").hexdigest()
    mac_sha = hashlib.sha256(b"mac").hexdigest()
    pure_sha = hashlib.sha256(b"pure").hexdigest()
    assert "--no-config" in calls
    assert "--no-index --offline" in calls
    assert "--only-binary findfmt --require-hashes -r" in calls
    assert f"req:findfmt==1.4.3 --hash=sha256:{linux_sha} --hash=sha256:{mac_sha}" in calls
    assert pure_sha not in calls
    assert "uv:build " not in calls
    assert "uv:pip check" in calls
    assert "py:-c import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()" in calls


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX container helper script")
def test_container_install_script_skips_pure_wheel_and_builds_sdist_or_source(
    tmp_path: Path,
) -> None:
    """Pure wheels are ignored; sdist/source builds verify wheel hashes and reject version/sdist conflicts."""
    # Case 1: Only pure wheel + FINDFMT_VERSION -> compiles workspace source and installs with SHA-256 hash.
    src_dir, work_dir, log_file, env = _setup_mock_builder_env(tmp_path / "src_mode")
    (src_dir / "dist" / "findfmt-1.4.3-py3-none-any.whl").write_text(
        "pure",
        encoding="utf-8",
    )
    env["FINDFMT_VERSION"] = "1.4.3a1"
    proc = subprocess.run(
        ["sh", str(INSTALL_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not work_dir.exists()
    src_calls = log_file.read_text(encoding="utf-8")
    built_sha = hashlib.sha256(b"built-native").hexdigest()
    assert f"{src_dir}:pretend=1.4.3a1" in src_calls
    assert f"req:findfmt==1.4.3 --hash=sha256:{built_sha}" in src_calls
    # Case 2: Multiple sdists in dist/ -> fails fast with descriptive message.
    src_dir2, work_dir2, _, env2 = _setup_mock_builder_env(tmp_path / "multi_sdist")
    (src_dir2 / "dist" / "findfmt-1.4.2.tar.gz").write_text("a", encoding="utf-8")
    (src_dir2 / "dist" / "findfmt-1.4.3.tar.gz").write_text("b", encoding="utf-8")
    proc2 = subprocess.run(
        ["sh", str(INSTALL_SCRIPT)],
        env=env2,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 1
    assert "expected at most one findfmt sdist in dist/" in proc2.stderr
    assert not work_dir2.exists()
    # Case 3: Mismatched native wheel versions in dist/ -> fails fast with descriptive message.
    src_dir3, work_dir3, _, env3 = _setup_mock_builder_env(tmp_path / "mismatch_whl")
    (src_dir3 / "dist" / "findfmt-1.4.2-cp311-abi3-linux_x86_64.whl").write_text(
        "old",
        encoding="utf-8",
    )
    (src_dir3 / "dist" / "findfmt-1.4.3-cp311-abi3-linux_x86_64.whl").write_text(
        "new",
        encoding="utf-8",
    )
    proc3 = subprocess.run(
        ["sh", str(INSTALL_SCRIPT)],
        env=env3,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc3.returncode == 1
    assert "mismatched findfmt wheel versions" in proc3.stderr
    assert not work_dir3.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX container helper script")
def test_container_install_script_defaults_work_dir_via_mktemp(tmp_path: Path) -> None:
    """When FINDFMT_CONTAINER_WORK_DIR is unset, mktemp -d creates and cleans a private dir (#926)."""
    src_dir, _, log_file, env = _setup_mock_builder_env(tmp_path)
    tmp_root = tmp_path / "tmpdir"
    tmp_root.mkdir()
    env.pop("FINDFMT_CONTAINER_WORK_DIR", None)
    env["TMPDIR"] = str(tmp_root)
    (src_dir / "dist" / "findfmt-1.4.3-cp311-abi3-linux_x86_64.whl").write_text(
        "native",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["sh", str(INSTALL_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert list(tmp_root.iterdir()) == [], "mktemp work directory must be removed on exit"
    calls = log_file.read_text(encoding="utf-8")
    assert "/tmp/findfmt-wheel-work/" not in calls
    assert f"{tmp_root}/findfmt-wheel-work." in calls
