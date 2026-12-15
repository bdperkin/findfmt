"""Build the hybrid Python/Rust container image and verify runtime behavior (#328, #593).

Slow, and needs a container engine and uv, so it runs only when ``FINDFMT_CONTAINER_TESTS=1`` is
set, as in CI's container smoke test. Once opted in, a missing engine is a failure, not a skip.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REAL_HOME = str(Path.home())
ENGINE = shutil.which("docker") or shutil.which("podman")
UV = shutil.which("uv")
SOURCE_BUILD_VERSION = "1.4.3a0"
pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        os.environ.get("FINDFMT_CONTAINER_TESTS") != "1",
        reason="set FINDFMT_CONTAINER_TESTS=1 to build and run the container image",
    ),
]


def _clean_env(*, real_home: bool = False) -> dict[str, str]:
    """Return a clean subprocess environment; set real HOME only for container engine storage."""
    env = dict(os.environ)
    if real_home:
        # Rootless Podman/Docker stores local image layers under ~/.local/share/containers.
        env["HOME"] = REAL_HOME
        env.pop("XDG_CONFIG_HOME", None)

    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env.pop("CARGO_TARGET_DIR", None)
    for key, subdir in (("CARGO_HOME", ".cargo"), ("RUSTUP_HOME", ".rustup")):
        val = env.get(key)
        if val is None or not Path(val).is_dir():
            fallback = Path(REAL_HOME) / subdir
            if fallback.is_dir():
                env[key] = str(fallback)
            else:
                env.pop(key, None)

    return env


def _run(*args: str) -> str:
    proc = subprocess.run(
        args,
        check=False,
        capture_output=True,
        text=True,
        env=_clean_env(real_home=True),
    )
    assert proc.returncode == 0, (
        f"Command {args!r} failed with exit code {proc.returncode}:\n"
        f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    return proc.stdout.strip()


def _populate_clean_build_tree(dest: Path) -> None:
    """Populate a temporary source copy so host uv builds never write .mo files into ROOT."""
    for name in (
        "Dockerfile",
        ".dockerignore",
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "LICENSE",
        "THIRD_PARTY_LICENSES.md",
    ):
        shutil.copy(ROOT / name, dest / name)

    shutil.copytree(
        ROOT / "src",
        dest / "src",
        ignore=shutil.ignore_patterns(
            "*.so",
            "*.pyd",
            "*.dylib",
            "*.mo",
            "__pycache__",
        ),
    )
    (dest / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        ROOT / "tools" / "container_install_wheel.sh",
        dest / "tools" / "container_install_wheel.sh",
    )
    shutil.copy2(ROOT / "tools" / "hatch_build.py", dest / "tools" / "hatch_build.py")
    rs_dest = dest / "findfmt_rs"
    rs_dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "findfmt_rs" / "Cargo.toml", rs_dest / "Cargo.toml")
    shutil.copy(ROOT / "findfmt_rs" / "Cargo.lock", rs_dest / "Cargo.lock")
    shutil.copytree(ROOT / "findfmt_rs" / "src", rs_dest / "src")


def _populate_source_context(context: Path) -> None:
    """Populate a repository-shaped build context exercising .dockerignore filtering (#593)."""
    _populate_clean_build_tree(context)
    # Plant a corrupt host .so and stale target artifact to verify .dockerignore excludes both.
    (context / "src" / "findfmt" / "_rust_ext.abi3.so").write_bytes(
        b"corrupt-host-extension",
    )
    (context / "findfmt_rs" / "target").mkdir(parents=True, exist_ok=True)
    (context / "findfmt_rs" / "target" / "stale-artifact").write_text(
        "ignored\n",
        encoding="utf-8",
    )


@pytest.fixture(scope="module")
def image(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str]]:
    """Compile findfmt._rust_ext inside the multi-stage builder from source context (#593)."""
    assert ENGINE is not None, "FINDFMT_CONTAINER_TESTS=1 needs docker or podman"
    context = tmp_path_factory.mktemp("source_context")
    _populate_source_context(context)
    tag = f"localhost/findfmt-test-src:{uuid.uuid4().hex[:12]}"
    _run(
        ENGINE,
        "build",
        "--build-arg",
        f"FINDFMT_VERSION={SOURCE_BUILD_VERSION}",
        "--tag",
        tag,
        str(context),
    )
    yield tag, SOURCE_BUILD_VERSION
    subprocess.run(
        [ENGINE, "rmi", "--force", tag],
        check=False,
        capture_output=True,
        env=_clean_env(real_home=True),
    )


def test_container_version_matches_build_version(image: tuple[str, str]) -> None:
    """The image reports the version compiled into the wheel, not the pyproject fallback."""
    tag, version = image
    assert _run(str(ENGINE), "run", "--rm", tag, "--version") == f"findfmt {version}"


def test_container_excludes_toolchains_and_runs_unprivileged(
    image: tuple[str, str],
) -> None:
    """The runtime image excludes uv and Rust/C toolchains, and runs as unprivileged appuser."""
    tag, _ = image
    script = (
        "set -eu; "
        "for tool in uv uvx pip pip3 cargo rustc rustup gcc cc; do "
        'if command -v "$tool" >/dev/null 2>&1; then echo "leaked:$tool"; exit 1; fi; '
        "done; "
        "if [ -d /usr/local/cargo ] || [ -d /usr/local/rustup ]; then echo 'leaked:rust-dir'; exit 1; fi; "
        "if [ -d /usr/local/lib/python3.14/ensurepip ]; then echo 'leaked:ensurepip'; exit 1; fi; "
        "id -un && "
        "python3 -c 'import findfmt; print(findfmt.__file__)'"
    )
    out = _run(
        str(ENGINE),
        "run",
        "--rm",
        "--entrypoint",
        "sh",
        tag,
        "-c",
        script,
    ).splitlines()
    assert out[0] == "appuser", f"unexpected user or leaked toolchain: {out}"
    assert out[1].startswith("/opt/findfmt/lib/")


def test_container_activates_compiled_rust_extension(image: tuple[str, str]) -> None:
    """The compiled findfmt._rust_ext extension is importable and active inside the container."""
    tag, _ = image
    probe = (
        "import json, findfmt, findfmt._rust_ext as ext; "
        "print(json.dumps({"
        "'loaded': findfmt.is_rust_extension_loaded(), "
        "'active': findfmt.is_rust_backend_active(), "
        "'backend': findfmt.get_active_backend(), "
        "'ext_file': ext.__file__, "
        "'ext_backend': ext.backend_name()"
        "}))"
    )
    raw = _run(str(ENGINE), "run", "--rm", "--entrypoint", "python3", tag, "-c", probe)
    payload = json.loads(raw)
    assert payload["loaded"] is True
    assert payload["active"] is True
    assert payload["backend"] == "rust"
    assert payload["ext_backend"] == "rust"
    assert str(payload["ext_file"]).startswith("/opt/findfmt/lib/")
    assert str(payload["ext_file"]).endswith(".so")
    diag_out = _run(str(ENGINE), "run", "--rm", tag, "--diagnostics")
    assert "Backend: rust" in diag_out.splitlines()


def test_container_classifies_a_mounted_tree(
    image: tuple[str, str],
    tmp_path: Path,
) -> None:
    """A mounted workspace is traversed and classified by the container CLI."""
    tag, _ = image
    app_py = tmp_path / "app.py"
    app_py.write_text("print('hi')\n", encoding="utf-8")
    app_py.chmod(0o644)
    run_tool = tmp_path / "run_tool"
    run_tool.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
    run_tool.chmod(0o755)
    notes_txt = tmp_path / "notes.txt"
    notes_txt.write_text("hi\n", encoding="utf-8")
    notes_txt.chmod(0o644)
    tmp_path.chmod(0o755)
    mount = f"{tmp_path}:/workspace:ro"
    if Path("/sys/fs/selinux/enforce").exists():
        mount += ",Z"

    out = _run(str(ENGINE), "run", "--rm", "-v", mount, tag, "-t", "python", "-l")
    assert out.splitlines() == ["app.py"]
    shell_out = _run(str(ENGINE), "run", "--rm", "-v", mount, tag, "-t", "shell", "-l")
    assert shell_out.splitlines() == ["run_tool"]


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="host-built Linux wheel fast-path requires Linux host",
)
def test_container_installs_prebuilt_native_wheel_from_dist(tmp_path: Path) -> None:
    """When dist/ provides a compatible native Linux wheel, builder installs it directly."""
    assert ENGINE is not None
    assert UV is not None
    build_src = tmp_path / "wheel_build_src"
    build_src.mkdir()
    _populate_clean_build_tree(build_src)
    context = tmp_path / "wheel_context"
    context.mkdir()
    _populate_source_context(context)
    wheel_env = _clean_env()
    wheel_env["SETUPTOOLS_SCM_PRETEND_VERSION_FOR_FINDFMT"] = "1.4.3b0"
    wheel_env["SETUPTOOLS_SCM_PRETEND_VERSION"] = "1.4.3b0"
    proc = subprocess.run(
        [UV, "build", "--wheel", "--out-dir", str(context / "dist"), str(build_src)],
        check=False,
        capture_output=True,
        text=True,
        env=wheel_env,
    )
    assert proc.returncode == 0, f"uv build --wheel failed:\n{proc.stdout}\n{proc.stderr}"
    (wheel,) = (context / "dist").glob("findfmt-*.whl")
    assert "none-any" not in wheel.name
    expected_version = wheel.name.split("-")[1]
    assert expected_version == "1.4.3b0"
    tag = f"localhost/findfmt-test-whl:{uuid.uuid4().hex[:12]}"
    try:
        _run(ENGINE, "build", "--tag", tag, str(context))
        assert _run(ENGINE, "run", "--rm", tag, "--version") == f"findfmt {expected_version}"
        active = _run(
            ENGINE,
            "run",
            "--rm",
            "--entrypoint",
            "python3",
            tag,
            "-c",
            "import findfmt; print(findfmt.is_rust_backend_active())",
        )
        assert active == "True"
    finally:
        subprocess.run(
            [ENGINE, "rmi", "--force", tag],
            check=False,
            capture_output=True,
            env=_clean_env(real_home=True),
        )


def test_container_compiles_release_sdist_when_only_pure_wheel_present(
    tmp_path: Path,
) -> None:
    """When dist/ holds sdist + py3-none-any.whl (pre-#598 releases), builder compiles native Rust."""
    assert ENGINE is not None
    assert UV is not None
    build_src = tmp_path / "sdist_build_src"
    build_src.mkdir()
    _populate_clean_build_tree(build_src)
    context = tmp_path / "sdist_context"
    context.mkdir()
    _populate_source_context(context)
    pure_env = _clean_env()
    pure_env["HATCH_MATURIN_DISABLE"] = "1"
    pure_env["SETUPTOOLS_SCM_PRETEND_VERSION_FOR_FINDFMT"] = "1.4.3rc0"
    pure_env["SETUPTOOLS_SCM_PRETEND_VERSION"] = "1.4.3rc0"
    proc = subprocess.run(
        [UV, "build", "--out-dir", str(context / "dist"), str(build_src)],
        check=False,
        capture_output=True,
        text=True,
        env=pure_env,
    )
    assert proc.returncode == 0, f"uv build failed:\n{proc.stdout}\n{proc.stderr}"
    (pure_whl,) = (context / "dist").glob("findfmt-*-py3-none-any.whl")
    (sdist,) = (context / "dist").glob("findfmt-*.tar.gz")
    assert sdist.is_file()
    expected_version = pure_whl.name.split("-")[1]
    assert expected_version == "1.4.3rc0"
    tag = f"localhost/findfmt-test-sdist:{uuid.uuid4().hex[:12]}"
    try:
        _run(ENGINE, "build", "--tag", tag, str(context))
        assert _run(ENGINE, "run", "--rm", tag, "--version") == f"findfmt {expected_version}"
        active = _run(
            ENGINE,
            "run",
            "--rm",
            "--entrypoint",
            "python3",
            tag,
            "-c",
            "import findfmt; print(findfmt.is_rust_backend_active())",
        )
        assert active == "True"
    finally:
        subprocess.run(
            [ENGINE, "rmi", "--force", tag],
            check=False,
            capture_output=True,
            env=_clean_env(real_home=True),
        )
