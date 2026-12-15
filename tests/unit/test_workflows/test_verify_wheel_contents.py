"""Unit tests for `tools/workflows/verify_wheel_contents.py` (#598)."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from tools.workflows import verify_wheel_contents


def _write_synthetic_wheel(
    path: Path,
    entries: dict[str, bytes],
    *,
    tag: str = "cp311-abi3-manylinux_2_17_x86_64",
    purelib: bool = False,
) -> Path:
    """Create a valid PEP 427 wheel archive with SHA-256 `RECORD` digests."""
    dist_info = "findfmt-1.4.4.dist-info"
    all_entries = dict(entries)
    all_entries[f"{dist_info}/METADATA"] = b"Metadata-Version: 2.1\nName: findfmt\nVersion: 1.4.4\n"
    purelib_str = "true" if purelib else "false"
    all_entries[f"{dist_info}/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: maturin\nRoot-Is-Purelib: {purelib_str}\nTag: {tag}\n"
    ).encode()
    record_lines: list[str] = []
    for name, data in sorted(all_entries.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        record_lines.append(f"{name},sha256={digest},{len(data)}")

    record_lines.append(f"{dist_info}/RECORD,,")
    all_entries[f"{dist_info}/RECORD"] = ("\n".join(record_lines) + "\n").encode(
        "utf-8",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in sorted(all_entries.items()):
            zf.writestr(name, data)

    return path


def test_build_check_command_strict_vs_musllinux_auditwheel_libs(
    tmp_path: Path,
) -> None:
    """Only `*musllinux*.whl` archives containing `findfmt.libs/` receive `--toplevel`/`--ignore W010`."""
    manylinux_whl = _write_synthetic_wheel(
        tmp_path / "findfmt-1.4.4-cp311-abi3-manylinux_2_17_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
        },
    )
    assert verify_wheel_contents.build_check_command(manylinux_whl) == [
        sys.executable,
        "-m",
        "check_wheel_contents",
        "--no-config",
        str(manylinux_whl),
    ]
    musl_no_libs = _write_synthetic_wheel(
        tmp_path / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_aarch64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
        },
        tag="cp311-abi3-musllinux_1_2_aarch64",
    )
    assert verify_wheel_contents.build_check_command(musl_no_libs) == [
        sys.executable,
        "-m",
        "check_wheel_contents",
        "--no-config",
        str(musl_no_libs),
    ]
    musl_with_libs = _write_synthetic_wheel(
        tmp_path / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )
    assert verify_wheel_contents.build_check_command(musl_with_libs) == [
        sys.executable,
        "-m",
        "check_wheel_contents",
        "--no-config",
        "--toplevel",
        "findfmt,findfmt.libs",
        "--ignore",
        "W010",
        str(musl_with_libs),
    ]


def test_verify_wheels_dispatch_and_module_guard_without_lint_deps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify CLI dispatch, subprocess exit propagation, and `findfmt/*.py` guard deterministically."""
    assert verify_wheel_contents.main([str(tmp_path / "missing")]) == 1
    assert "No wheel files found" in capsys.readouterr().err
    empty = tmp_path / "empty"
    empty.mkdir()
    assert verify_wheel_contents.main([str(empty)]) == 1
    calls: list[list[str]] = []

    def _ok_run(
        cmd: list[str],
        *,
        check: bool = False,
    ) -> subprocess.CompletedProcess[bytes]:
        assert check is False
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", _ok_run)
    bundle = tmp_path / "bundle"
    _write_synthetic_wheel(
        bundle / "findfmt-1.4.4-cp311-abi3-manylinux_2_17_x86_64.whl",
        {"findfmt/__init__.py": b'"""pkg."""\n'},
    )
    _write_synthetic_wheel(
        bundle / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )
    monkeypatch.setattr(sys, "argv", ["verify_wheel_contents.py", str(bundle)])
    assert verify_wheel_contents.main() == 0
    assert len(calls) == 2
    # Musllinux wheel with findfmt.libs/ but zero .py files under findfmt/ must fail W010 equivalent
    no_py_musl = tmp_path / "no-py-musl"
    _write_synthetic_wheel(
        no_py_musl / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/py.typed": b"",
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )
    assert verify_wheel_contents.main([str(no_py_musl)]) == 1
    assert "contains no Python modules" in capsys.readouterr().err

    def _fail_run(
        cmd: list[str],
        *,
        check: bool = False,
    ) -> subprocess.CompletedProcess[bytes]:
        assert check is False
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(subprocess, "run", _fail_run)
    assert verify_wheel_contents.main([str(bundle)]) == 1


@pytest.mark.skipif(
    importlib.util.find_spec("check_wheel_contents") is None,
    reason="check-wheel-contents is installed only in the lint dependency group",
)
def test_verify_wheels_end_to_end_with_check_wheel_contents(tmp_path: Path) -> None:
    """Exercise real `check-wheel-contents` against valid and invalid wheel layouts."""
    valid_dir = tmp_path / "valid"
    _write_synthetic_wheel(
        valid_dir / "findfmt-1.4.4-py3-none-any.whl",
        {"findfmt/__init__.py": b'"""pkg."""\n'},
        tag="py3-none-any",
        purelib=True,
    )
    _write_synthetic_wheel(
        valid_dir / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )
    assert verify_wheel_contents.main([str(valid_dir)]) == 0
    rogue_musl = tmp_path / "rogue-musl"
    _write_synthetic_wheel(
        rogue_musl / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
            "rogue_pkg/__init__.py": b'"""rogue."""\n',
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )
    assert verify_wheel_contents.main([str(rogue_musl)]) == 1
    manylinux_with_libs = tmp_path / "bad-manylinux"
    _write_synthetic_wheel(
        manylinux_with_libs / "findfmt-1.4.4-cp311-abi3-manylinux_2_17_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
    )
    assert verify_wheel_contents.main([str(manylinux_with_libs)]) == 1
