"""CLI diagnostics, warning, and end-to-end traversal tests for ``--classifier magika`` (#814)."""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, BinaryIO

import pytest
from typer.testing import CliRunner

from findfmt.classifiers.magika_backend import reset_python_magika_cache
from findfmt.cli import _tree_magic_diagnostics as opt_diag
from findfmt.cli import app
from findfmt.cli.diagnostics import get_diagnostics

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

RUNNER = CliRunner()


@pytest.fixture(autouse=True)
def _clean_magika_cache() -> Iterator[None]:
    """Reset cached Python Magika client before and after each CLI test."""
    reset_python_magika_cache()
    yield
    reset_python_magika_cache()


def _install_fake_cli_magika(monkeypatch: pytest.MonkeyPatch) -> None:
    """Install a deterministic Python ``magika`` test double into ``sys.modules``."""

    class FakeMagika:
        def identify_stream(self, stream: BinaryIO) -> SimpleNamespace:
            return self.identify_bytes(stream.read())

        def identify_bytes(self, data: bytes) -> SimpleNamespace:
            txt = data.decode("utf-8", errors="ignore")
            if txt.lstrip().startswith("{"):
                out = SimpleNamespace(
                    label="json",
                    mime_type="application/json",
                    extensions=["json"],
                    is_text=True,
                )
            elif "def " in txt:
                out = SimpleNamespace(
                    label="python",
                    mime_type="text/x-python",
                    extensions=["py"],
                    is_text=True,
                )
            else:
                out = SimpleNamespace(
                    label="txt",
                    mime_type="text/plain",
                    extensions=["txt"],
                    is_text=True,
                )

            return SimpleNamespace(ok=True, output=out)

    mod = ModuleType("magika")
    mod.__dict__["Magika"] = FakeMagika
    monkeypatch.setitem(sys.modules, "magika", mod)


def test_magika_diagnostics_labels_and_fallback_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ``get_magika_status_label``, ``--diagnostics``, and localized fallback warnings."""
    monkeypatch.setitem(sys.modules, "magika", None)
    monkeypatch.setattr(opt_diag, "get_magika_status", lambda: "active")
    assert opt_diag.get_magika_status_label() == "active"
    assert opt_diag.format_magic_rust_fallback_warnings(("magika",)) == []
    monkeypatch.setattr(opt_diag, "get_magika_status", lambda: "not_compiled")
    assert "classifier-magika" in opt_diag.get_magika_status_label()
    standalone_warn = opt_diag.format_magic_rust_fallback_warnings(("magika",))
    assert len(standalone_warn) == 1
    assert "falling back to 'identify'" in standalone_warn[0]
    assert "classifier-magika" in standalone_warn[0]
    chained_warn = opt_diag.format_magic_rust_fallback_warnings(
        ("mime_guess", "magika", "identify"),
    )
    assert len(chained_warn) == 1
    assert "skipping to next classifier in chain" in chained_warn[0]
    monkeypatch.setattr(opt_diag, "get_magika_status", lambda: "disabled")
    assert "inactive" in opt_diag.get_magika_status_label()
    disabled_warn = opt_diag.format_magic_rust_fallback_warnings(("magika",))
    assert len(disabled_warn) == 1
    assert "native Rust extension is inactive" in disabled_warn[0]
    # When Python magika is installed, uncompiled/disabled Rust status delegates silently.
    _install_fake_cli_magika(monkeypatch)
    assert opt_diag.get_magika_status_label() == "active (Python magika fallback)"
    assert opt_diag.format_magic_rust_fallback_warnings(("magika",)) == []
    diag_text = get_diagnostics()
    assert "magika: active (Python magika fallback)" in diag_text
    de_res = RUNNER.invoke(app, ["--locale", "de", "--diagnostics"])
    assert de_res.exit_code == 0
    assert "magika: aktiv (Python-magika-Rückfall)" in de_res.stdout


def test_magika_cli_traversal_from_file_and_offline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify end-to-end CLI traversal, ``--from-file``, and ``--offline`` with ``--classifier magika``."""
    extless_py = tmp_path / "worker_script"
    extless_py.write_text("def run_worker() -> int:\n    return 7\n", encoding="utf-8")
    extless_json = tmp_path / "payload_blob"
    extless_json.write_text('{"status": "ok", "count": 3}\n', encoding="utf-8")
    makefile = tmp_path / "Makefile"
    makefile.write_text("just plain words\n", encoding="utf-8")
    # 1. Degraded mode (neither native classifier-magika nor Python magika active): warns & falls back.
    monkeypatch.setitem(sys.modules, "magika", None)
    monkeypatch.setattr(opt_diag, "get_magika_status", lambda: "not_compiled")
    degraded_res = RUNNER.invoke(
        app,
        ["--no-config", "--classifier", "magika", "-t", "makefile", str(tmp_path)],
    )
    assert degraded_res.exit_code == 0
    assert "Makefile" in degraded_res.stdout
    # 2. Active Python magika fallback: identifies extensionless Python and JSON files accurately.
    _install_fake_cli_magika(monkeypatch)
    py_res = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--classifier",
            "mime_guess,magika,identify",
            "-t",
            "python",
            str(tmp_path),
        ],
    )
    assert py_res.exit_code == 0
    assert "worker_script" in py_res.stdout
    assert "payload_blob" not in py_res.stdout
    json_res = RUNNER.invoke(
        app,
        ["--no-config", "--classifier", "magika,identify", "-t", "json", str(tmp_path)],
    )
    assert json_res.exit_code == 0
    assert "payload_blob" in json_res.stdout
    # 3. --from-file --offline degrades standalone magika to identify without disk reads.
    manifest = tmp_path / "paths.txt"
    manifest.write_text("virtual_app.py\nvirtual_blob\n", encoding="utf-8")
    offline_res = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "magika",
            "-t",
            "python",
            str(tmp_path),
        ],
    )
    assert offline_res.exit_code == 0
    assert "virtual_app.py" in offline_res.stdout
