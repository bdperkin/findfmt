"""CLI, `--offline`, and pure-Python (`FINDFMT_NO_EXTENSIONS=1`) fallback tests for `infer` (#811)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import (
    ClassificationOutcome,
    clear_classifiers,
    register_classifier,
)
from findfmt.classifiers import is_filetype_installed
from findfmt.cli.main import app
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_filetype_backend import PNG_BYTES

RUNNER = CliRunner()


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_infer_pure_python_fallback_with_and_without_filetype_and_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `FINDFMT_NO_EXTENSIONS=1` fallback with `filetype` installed vs. absent, plus CLI."""
    spoofed = tmp_path / "hidden_png.txt"
    spoofed.write_bytes(PNG_BYTES)
    py_script = tmp_path / "worker.py"
    py_script.write_bytes(b"#!/usr/bin/env python3\nx = 1\n")
    manifest = tmp_path / "list.txt"
    manifest.write_bytes(b"hidden_png.txt\nworker.py\nvirtual_img.png\n")

    # CLI traversal & `--from-file --offline` chained fallback
    res_cli = RUNNER.invoke(
        app,
        ["--no-config", "--classifier", "infer", "-t", "png", "--list-tags", str(tmp_path)],
    )
    assert res_cli.exit_code == 0
    assert "hidden_png.txt" in res_cli.stdout
    assert "mime:image/png" in res_cli.stdout

    res_offline_chain = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "infer,mime_guess",
            "-t",
            "image",
            str(tmp_path),
        ],
    )
    assert res_offline_chain.exit_code == 0
    assert res_offline_chain.stdout.strip() == "virtual_img.png"

    # Pure-Python fallback (`FINDFMT_NO_EXTENSIONS=1`) with `filetype` installed
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    assert is_filetype_installed() is True
    fb_png = findfmt.classify_file(spoofed, classifiers="infer")
    assert fb_png.mime_type == "image/png"
    assert {"png", "binary", "image", "mime:image/png"} <= fb_png.tags

    # Pure-Python fallback (`FINDFMT_NO_EXTENSIONS=1`) WITHOUT `filetype` installed
    monkeypatch.setitem(sys.modules, "filetype", None)
    assert is_filetype_installed() is False

    # Standalone `infer` degrades gracefully to `identify` (online & `--offline`)
    fb_sole = findfmt.classify_file(py_script, classifiers="infer")
    assert "python" in fb_sole.tags
    assert fb_sole.shebang == "#!/usr/bin/env python3"
    fb_sole_offline = classify_file_offline(
        Path("worker.py"),
        relative_path=Path("worker.py"),
        classifiers="infer",
    )
    assert "python" in fb_sole_offline.tags

    # Chained `("infer", "mimetypes")` passes (`matched=False`) on `infer` and resolves via `mimetypes`
    fb_chained = findfmt.classify_file(tmp_path / "photo.png", classifiers=("infer", "mimetypes"))
    assert fb_chained.mime_type == "image/png"
    fb_chained_offline = classify_file_offline(
        Path("photo.png"),
        relative_path=Path("photo.png"),
        classifiers=("infer", "mimetypes"),
    )
    assert fb_chained_offline.mime_type == "image/png"

    # Chained where downstream also misses returns structural tags without error
    register_classifier("miss_always", lambda _ctx: ClassificationOutcome(matched=False))
    fb_miss = findfmt.classify_file(py_script, classifiers=("infer", "miss_always"))
    assert fb_miss.mime_type is None
    assert "file" in fb_miss.tags
