"""CLI, localized `--diagnostics` & fallback warnings, `--offline`, and pure-Python tests (#813)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import ClassificationOutcome, clear_classifiers, core, register_classifier
from findfmt.cli import _tree_magic_diagnostics as tm_diag
from findfmt.cli._tree_magic_diagnostics import (
    emit_tree_magic_fallback_warning,
    format_tree_magic_fallback_warning,
)
from findfmt.cli.diagnostics import get_diagnostics
from findfmt.cli.main import app
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_tree_magic_backend import SVG_BYTES

RUNNER = CliRunner()


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_tree_magic_diagnostics_labels_and_fallback_warnings(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify `--diagnostics` status labels and localized stderr warnings across all 4 states."""
    assert format_tree_magic_fallback_warning(("identify",)) is None
    emit_tree_magic_fallback_warning(("identify",))
    assert capsys.readouterr().err == ""
    with monkeypatch.context() as mp:
        mp.setattr(
            tm_diag,
            "get_tree_magic_status",
            lambda: ("active", "/usr/share/mime/magic"),
        )
        diag_active = get_diagnostics()
        assert "tree_magic: active (/usr/share/mime/magic)" in diag_active
        assert format_tree_magic_fallback_warning(("tree_magic",)) is None

    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_tree_magic_status", lambda: ("missing_db", None))
        diag_missing = get_diagnostics()
        assert "tree_magic: missing host shared-mime-info database" in diag_missing
        warn_missing = format_tree_magic_fallback_warning(("tree_magic",))
        assert warn_missing is not None
        assert "shared-mime-info" in warn_missing
        assert "falling back to 'identify'" in warn_missing

    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_tree_magic_status", lambda: ("not_compiled", None))
        diag_nc = get_diagnostics()
        assert "tree_magic: not compiled (enable Cargo feature 'classifier-tree-magic')" in diag_nc
        warn_chain = format_tree_magic_fallback_warning(("tree_magic", "mime_guess"))
        assert warn_chain is not None
        assert "classifier-tree-magic" in warn_chain
        assert "skipping to next classifier in chain" in warn_chain
        emit_tree_magic_fallback_warning(("tree_magic", "mime_guess"))
        assert "skipping to next classifier in chain" in capsys.readouterr().err

    with monkeypatch.context() as mp:
        mp.setattr(tm_diag, "get_tree_magic_status", lambda: ("disabled", None))
        diag_dis = get_diagnostics()
        assert "tree_magic: disabled (native extension inactive)" in diag_dis
        warn_dis = format_tree_magic_fallback_warning(("tree_magic",))
        assert warn_dis is not None
        assert "native Rust extension is inactive" in warn_dis


def test_tree_magic_cli_traversal_offline_and_pure_python_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CLI runs, active subclass filtering, `--offline`, and `FINDFMT_NO_EXTENSIONS=1`."""
    svg_doc = tmp_path / "icon.unknown"
    svg_doc.write_bytes(SVG_BYTES)
    py_script = tmp_path / "tool.py"
    py_script.write_bytes(b"#!/usr/bin/env python3\nx = 1\n")
    manifest = tmp_path / "files.txt"
    manifest.write_bytes(b"icon.unknown\ntool.py\nbanner.svg\n")
    # Simulate active `tree_magic` in CLI with ancestor MIME tag filtering (`-t mime:application/xml`)
    fake_active_ext = SimpleNamespace(
        tree_magic_status_rs=lambda: ("active", "/usr/share/mime/magic"),
        tree_magic_buffer_rs=lambda buf: (
            ("image/svg+xml", ["application/xml", "text/plain"]) if b"<!DOCTYPE svg" in buf else None
        ),
    )
    with monkeypatch.context() as mp:
        mp.setattr(core, "_get_rust_ext", lambda: fake_active_ext)
        mp.setattr(core, "_get_rust_ext_for_chain", lambda _c, _cc=None: None)
        res_active = RUNNER.invoke(
            app,
            [
                "--no-config",
                "--classifier",
                "tree-magic-mini",
                "-t",
                "mime:application/xml",
                "--list-tags",
                str(tmp_path),
            ],
        )
        assert res_active.exit_code == 0
        assert res_active.stderr == ""
        assert "icon.unknown" in res_active.stdout
        assert "mime:image/svg+xml" in res_active.stdout
        assert "mime:application/xml" in res_active.stdout
    # `--from-file --offline` emits no host-DB warning and falls back cleanly
    res_offline = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "tree_magic,mime_guess",
            "-t",
            "image",
            str(tmp_path),
        ],
    )
    assert res_offline.exit_code == 0
    assert res_offline.stderr == ""
    assert res_offline.stdout.strip() == "banner.svg"
    # Pure-Python fallback (`FINDFMT_NO_EXTENSIONS=1`) emits localized stderr warning & falls back
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    res_fb_cli = RUNNER.invoke(
        app,
        ["--no-config", "--classifier", "tree_magic", "-t", "python", str(tmp_path)],
    )
    assert res_fb_cli.exit_code == 0
    assert "Warning: classifier 'tree_magic' unavailable" in res_fb_cli.stderr
    assert "tool.py" in res_fb_cli.stdout
    fb_sole = findfmt.classify_file(py_script, classifiers="tree_magic")
    assert "python" in fb_sole.tags
    assert fb_sole.shebang == "#!/usr/bin/env python3"
    fb_sole_offline = classify_file_offline(
        Path("tool.py"),
        relative_path=Path("tool.py"),
        classifiers="tree_magic",
    )
    assert "python" in fb_sole_offline.tags
    fb_chained = findfmt.classify_file(
        tmp_path / "photo.png",
        classifiers=("tree_magic", "mimetypes"),
    )
    assert fb_chained.mime_type == "image/png"
    register_classifier(
        "miss_always",
        lambda _ctx: ClassificationOutcome(matched=False),
    )
    fb_miss = findfmt.classify_file(
        py_script,
        classifiers=("tree_magic", "miss_always"),
    )
    assert fb_miss.mime_type is None
    assert "file" in fb_miss.tags
