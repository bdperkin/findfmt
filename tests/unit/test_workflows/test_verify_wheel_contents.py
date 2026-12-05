"""Unit tests for `tools/workflows/verify_wheel_contents.py` (#598)."""

from __future__ import annotations

import base64
import hashlib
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
    all_entries[f"{dist_info}/RECORD"] = ("\n".join(record_lines) + "\n").encode("utf-8")

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in sorted(all_entries.items()):
            zf.writestr(name, data)

    return path


def test_build_check_command_strict_vs_musllinux_auditwheel_libs(tmp_path: Path) -> None:
    """Only `*musllinux*.whl` archives containing `findfmt.libs/` receive `--toplevel`/`--ignore W010`."""
    manylinux_whl = _write_synthetic_wheel(
        tmp_path / "findfmt-1.4.4-cp311-abi3-manylinux_2_17_x86_64.whl",
        {"findfmt/__init__.py": b'"""pkg."""\n', "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext"},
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
        {"findfmt/__init__.py": b'"""pkg."""\n', "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext"},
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


def test_verify_wheels_in_dir_accepts_valid_bundle_and_sys_argv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid native, pure-Python, and musllinux (`findfmt.libs/`) wheels pass end-to-end."""
    bundle = tmp_path / "dist"
    _write_synthetic_wheel(
        bundle / "findfmt-1.4.4-cp311-abi3-manylinux_2_17_x86_64.whl",
        {"findfmt/__init__.py": b'"""pkg."""\n', "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext"},
    )
    _write_synthetic_wheel(
        bundle / "findfmt-1.4.4-py3-none-any.whl",
        {"findfmt/__init__.py": b'"""pkg."""\n'},
        tag="py3-none-any",
        purelib=True,
    )
    _write_synthetic_wheel(
        bundle / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
        tag="cp311-abi3-musllinux_1_2_x86_64",
    )

    monkeypatch.setattr(sys, "argv", ["verify_wheel_contents.py", str(bundle)])
    assert verify_wheel_contents.main() == 0


def test_verify_wheels_in_dir_rejects_empty_rogue_musl_and_libs_on_non_musl(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Missing/empty directories, rogue top-level dirs in musllinux, and `.libs/` in manylinux fail."""
    missing = tmp_path / "does-not-exist"
    assert verify_wheel_contents.main([str(missing)]) == 1
    assert "No wheel files found" in capsys.readouterr().err

    empty = tmp_path / "empty"
    empty.mkdir()
    assert verify_wheel_contents.main([str(empty)]) == 1

    rogue_musl = tmp_path / "rogue-musl"
    _write_synthetic_wheel(
        rogue_musl / "findfmt-1.4.4-cp311-abi3-musllinux_1_2_x86_64.whl",
        {
            "findfmt/__init__.py": b'"""pkg."""\n',
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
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
            "findfmt/_rust_ext.abi3.so": b"\x7fELF_ext",
            "findfmt.libs/libgcc_s-1234abcd.so.1": b"\x7fELF_libgcc",
        },
    )
    assert verify_wheel_contents.main([str(manylinux_with_libs)]) == 1
