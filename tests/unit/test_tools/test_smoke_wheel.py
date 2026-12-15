"""Tests for the installed-wheel smoke test, tools/smoke_wheel.py (#496, #594)."""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from tools import smoke_wheel
from tools.smoke_wheel import (
    SmokeError,
    check_backend,
    check_commands,
    check_installed,
    check_translations,
    is_pure_python_wheel,
    main,
    resolve_expected_backend,
    run,
    script,
    sdist_version,
    wheel_version,
)

from tests.unit.conftest import REPO_ROOT


def test_wheel_version_and_pure_tag_detection() -> None:
    """Parse version and distinguish pure-Python none-any wheels from native platform wheels."""
    pure_whl = Path("dist/findfmt-1.4.3-py3-none-any.whl")
    native_whl = Path("dist/findfmt-1.4.3-cp311-abi3-manylinux_2_34_x86_64.whl")
    assert wheel_version(pure_whl) == "1.4.3"
    assert wheel_version(Path("findfmt-1.1.1.dev3+gabc-py3-none-any.whl")) == "1.1.1.dev3+gabc"
    assert is_pure_python_wheel(pure_whl) is True
    assert is_pure_python_wheel(native_whl) is False
    with pytest.raises(SmokeError, match="not a wheel"):
        wheel_version(Path("findfmt-1.1.0.tar.gz"))


def test_resolve_expected_backend_flags_and_wheel_tag_conflicts() -> None:
    """Infer backend from wheel tags and reject conflicting --expect-rust / --pure-python flags."""
    pure_whl = Path("findfmt-1.4.3-py3-none-any.whl")
    native_whl = Path("findfmt-1.4.3-cp311-abi3-linux_x86_64.whl")
    assert resolve_expected_backend(expect_rust=False, pure_python=False, wheel=None) is None
    assert resolve_expected_backend(expect_rust=True, pure_python=False, wheel=None) == "rust"
    assert resolve_expected_backend(expect_rust=False, pure_python=True, wheel=None) == "python"
    assert resolve_expected_backend(expect_rust=False, pure_python=False, wheel=pure_whl) == "python"
    assert resolve_expected_backend(expect_rust=False, pure_python=False, wheel=native_whl) == "rust"
    with pytest.raises(SmokeError, match="pure-Python wheel, but --expect-rust"):
        resolve_expected_backend(expect_rust=True, pure_python=False, wheel=pure_whl)

    with pytest.raises(SmokeError, match="native platform wheel, but --pure-python"):
        resolve_expected_backend(expect_rust=False, pure_python=True, wheel=native_whl)


def test_sdist_version_parses_sdist_file_names() -> None:
    """The version is extracted between 'findfmt-' and '.tar.gz' (#358)."""
    assert sdist_version(Path("dist/findfmt-1.1.0.tar.gz")) == "1.1.0"
    assert sdist_version(Path("findfmt-1.1.3.dev4+gabc.tar.gz")) == "1.1.3.dev4+gabc"
    with pytest.raises(SmokeError, match="not an sdist"):
        sdist_version(Path("findfmt-1.1.0-py3-none-any.whl"))

    with pytest.raises(SmokeError, match="not an sdist"):
        sdist_version(Path("findfmt-.tar.gz"))


def test_smoke_test_passes_on_the_development_install(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Every check passes against the console scripts installed in this environment."""
    assert main(["--allow-source"]) == 0
    out = capsys.readouterr().out
    for check in ("installed package", "backend", "console scripts", "translations"):
        assert f"ok: {check}" in out


def test_smoke_test_expect_rust_passes_when_extension_is_active(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """When the editable Rust extension is active, --expect-rust succeeds end-to-end."""
    if not smoke_wheel.findfmt.is_rust_backend_active():
        pytest.skip("Editable Rust extension is disabled in FINDFMT_NO_EXTENSIONS mode")

    assert main(["--allow-source", "--expect-rust"]) == 0
    assert "ok: backend" in capsys.readouterr().out


def test_check_backend_rust_and_pure_python_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify check_backend enforces both --expect-rust and --pure-python invariants."""

    # --expect-rust failure branches
    def _raise_import_error(_name: str) -> object:
        raise ImportError

    monkeypatch.setattr(smoke_wheel.importlib, "import_module", _raise_import_error)
    with pytest.raises(SmokeError, match="not importable"):
        check_backend("rust")

    monkeypatch.setattr(smoke_wheel.importlib, "import_module", lambda _name: object())
    monkeypatch.setattr(smoke_wheel.findfmt, "is_rust_extension_loaded", lambda: True)
    monkeypatch.setattr(smoke_wheel.findfmt, "is_rust_backend_active", lambda: False)
    monkeypatch.setattr(smoke_wheel.findfmt, "get_active_backend", lambda: "python")
    with pytest.raises(SmokeError, match="expected active rust backend"):
        check_backend("rust")

    monkeypatch.setattr(smoke_wheel.findfmt, "is_rust_backend_active", lambda: True)
    monkeypatch.setattr(smoke_wheel.findfmt, "get_active_backend", lambda: "rust")
    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "Backend: python\n")
    with pytest.raises(SmokeError, match="does not report Backend: rust"):
        check_backend("rust")

    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "Backend: rust\n")
    check_backend("rust")
    # --pure-python failure (present on disk even when loader raises ImportError) and success branches
    monkeypatch.setattr(smoke_wheel.importlib, "import_module", _raise_import_error)
    monkeypatch.setattr(smoke_wheel.importlib.util, "find_spec", lambda _name: object())
    with pytest.raises(SmokeError, match="is present; expected pure-Python"):
        check_backend("python")

    monkeypatch.setattr(smoke_wheel.importlib.util, "find_spec", lambda _name: None)
    monkeypatch.setattr(smoke_wheel.importlib, "import_module", lambda _name: None)
    with pytest.raises(SmokeError, match="expected active python fallback backend"):
        check_backend("python")

    monkeypatch.setattr(smoke_wheel.findfmt, "is_rust_extension_loaded", lambda: False)
    monkeypatch.setattr(smoke_wheel.findfmt, "is_rust_backend_active", lambda: False)
    monkeypatch.setattr(smoke_wheel.findfmt, "get_active_backend", lambda: "python")
    with pytest.raises(SmokeError, match="does not report Backend: python"):
        check_backend("python")

    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "Backend: python\n")
    check_backend("python")
    # Unspecified backend diagnostic mismatch
    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "Backend: stale\n")
    with pytest.raises(SmokeError, match="does not report Backend: python"):
        check_backend(None)


def test_smoke_test_rejects_the_source_tree(capsys: pytest.CaptureFixture[str]) -> None:
    """Without --allow-source, importing findfmt from src/ fails: the wheel was not tested."""
    assert main([]) == 1
    assert "imported from the source tree" in capsys.readouterr().err


def test_smoke_test_checks_the_wheel_and_sdist_versions(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A wheel or sdist whose version differs from the installed package fails the smoke test."""
    assert main(["--allow-source", "--wheel", "findfmt-0.0.1-py3-none-any.whl"]) == 1
    assert "expected 0.0.1" in capsys.readouterr().err
    assert main(["--allow-source", "--sdist", "findfmt-0.0.1.tar.gz"]) == 1
    assert "expected 0.0.1" in capsys.readouterr().err


def test_defensive_error_branches_in_installed_commands_and_translations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise remaining SmokeError guards in script, check_installed, check_commands, and translations."""
    with pytest.raises(SmokeError, match="no-such-script"):
        script("no-such-script")

    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "findfmt 0.0.0\n")
    with pytest.raises(SmokeError, match="--version does not report"):
        check_installed(None, allow_source=True)

    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: "Python: 0.0.0\n")
    t1 = tmp_path / "t1"
    t1.mkdir()
    with pytest.raises(SmokeError, match="does not report the running Python"):
        check_commands(t1)

    responses = iter(
        ["", f"Python: {smoke_wheel.platform.python_version()}\n", "wrong.py\n"],
    )
    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: next(responses))
    t2 = tmp_path / "t2"
    t2.mkdir()
    with pytest.raises(SmokeError, match=r"did not list exactly script\.py"):
        check_commands(t2)

    responses2 = iter(
        [
            "",
            f"Python: {smoke_wheel.platform.python_version()}\n",
            "script.py\n",
            "no-size\n",
        ],
    )
    monkeypatch.setattr(smoke_wheel, "run", lambda *_a, **_kw: next(responses2))
    t3 = tmp_path / "t3"
    t3.mkdir()
    with pytest.raises(SmokeError, match="IEC size labels"):
        check_commands(t3)

    monkeypatch.setattr(smoke_wheel, "set_locale", lambda _loc: "C")
    with pytest.raises(SmokeError, match="German message catalog is not installed"):
        check_translations()

    monkeypatch.setattr(smoke_wheel, "set_locale", lambda _loc: "de")
    monkeypatch.setattr(
        smoke_wheel,
        "get_current_translation",
        smoke_wheel.gettext.GNUTranslations,
    )
    monkeypatch.setattr(smoke_wheel, "_", lambda s: s)
    with pytest.raises(SmokeError, match="does not translate"):
        check_translations()


@pytest.mark.parametrize(
    ("returncode", "stderr", "message"),
    [
        (0, "Traceback (most recent call last):", "traceback"),
        (2, "Error: bad", "exited 2"),
    ],
)
def test_run_rejects_tracebacks_and_unexpected_status(
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    stderr: str,
    message: str,
) -> None:
    """A traceback, or an exit status other than the expected one, fails the check."""
    monkeypatch.setattr(
        smoke_wheel.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            [],
            returncode,
            "",
            stderr,
        ),
    )
    with pytest.raises(SmokeError, match=message):
        run("findfmt", "--help")


def _executable_lines(run_block: str) -> list[str]:
    """Join backslash-continued lines and strip blank/comment lines from a shell `run:` block."""
    joined = run_block.replace("\\\n", " ")
    return [
        " ".join(line.split())
        for line in joined.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_ci_workflow_exercises_both_expect_rust_and_pure_python_smoke_flags() -> None:
    """Verify CI smoke-tests native wheels/sdist with --expect-rust and pure wheels with --pure-python."""
    ci = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "_ci-packaging.yml").read_text(
            encoding="utf-8",
        ),
    )
    pure_step = next(
        s for s in ci["jobs"]["package-check"]["steps"] if "pure-Python wheel" in str(s.get("name", ""))
    )
    assert "if" not in pure_step
    assert _executable_lines(str(pure_step["run"])) == [
        './tools/workflows/ci_packaging_smoke.sh pure-wheel "$RUNNER_TEMP"',
    ]
    smoke_steps = {str(s.get("name", "")): s for s in ci["jobs"]["packaging-smoke-test"]["steps"]}
    wheel_step = smoke_steps["Install and Smoke-Test the Installed Wheel"]
    assert "if" not in wheel_step
    assert _executable_lines(str(wheel_step["run"])) == [
        './tools/workflows/ci_packaging_smoke.sh wheel --python "$PYTHON_VERSION" --env smoke_env dist/*.whl',
    ]
    sdist_step = smoke_steps["Install and Smoke-Test the Source Distribution"]
    assert sdist_step.get("if") == "runner.os == 'Linux'"
    assert _executable_lines(str(sdist_step["run"])) == [
        (
            "./tools/workflows/ci_packaging_smoke.sh sdist"
            ' --python "$PYTHON_VERSION" --env sdist_env dist/*.tar.gz'
        ),
    ]
    helper_text = (REPO_ROOT / "tools" / "workflows" / "ci_packaging_smoke.sh").read_text(encoding="utf-8")
    assert '"$venv_py" "$smoke_script" --wheel "$pure_whl" --pure-python' in helper_text
    assert '"$venv_py" "$smoke_script" --wheel "$OPT_ARCHIVE" --expect-rust' in helper_text
    assert '"$venv_py" "$smoke_script" --sdist "$OPT_ARCHIVE" --expect-rust' in helper_text


def test_smoke_wheel_bootstrap_adds_repo_root_to_sys_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify standalone import of tools/smoke_wheel.py inserts REPO_ROOT on sys.path."""
    trimmed = [p for p in sys.path if Path(p or ".").resolve() != REPO_ROOT.resolve()]
    monkeypatch.setattr(sys, "path", trimmed)
    importlib.reload(smoke_wheel)
    assert str(REPO_ROOT) in sys.path
