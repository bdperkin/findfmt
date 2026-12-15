"""CLI, `--offline`, and pure-Python (`FINDFMT_NO_EXTENSIONS=1`) fallback tests for `infer` (#811)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import (
    ClassificationOutcome,
    TraversalConfig,
    clear_classifiers,
    core,
    register_classifier,
)
from findfmt.classifiers import is_filetype_installed
from findfmt.cli.main import app
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_filetype_backend import PNG_BYTES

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
        [
            "--no-config",
            "--classifier",
            "infer",
            "-t",
            "png",
            "--list-tags",
            str(tmp_path),
        ],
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
    fb_chained = findfmt.classify_file(
        tmp_path / "photo.png",
        classifiers=("infer", "mimetypes"),
    )
    assert fb_chained.mime_type == "image/png"
    fb_chained_offline = classify_file_offline(
        Path("photo.png"),
        relative_path=Path("photo.png"),
        classifiers=("infer", "mimetypes"),
    )
    assert fb_chained_offline.mime_type == "image/png"
    # Chained where downstream also misses returns structural tags without error
    register_classifier(
        "miss_always",
        lambda _ctx: ClassificationOutcome(matched=False),
    )
    fb_miss = findfmt.classify_file(py_script, classifiers=("infer", "miss_always"))
    assert fb_miss.mime_type is None
    assert "file" in fb_miss.tags


def test_infer_zstd_skippable_frame_and_mixed_chain_panic_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify crafted Zstd skippable frames and mixed-chain Rust hook panic recovery (#811)."""
    zstd_skip = tmp_path / "crafted.bin"
    zstd_skip.write_bytes(b"\x50\x2a\x4d\x18\xff\xff\xff\xff")
    second_png = tmp_path / "valid.txt"
    second_png.write_bytes(PNG_BYTES)
    info_zst = findfmt.classify_file(
        zstd_skip,
        classifiers="infer",
        custom_classifier=lambda _ctx: None,
    )
    assert info_zst.mime_type is None
    assert "file" in info_zst.tags
    fake_panic_cls = type(
        "PanicException",
        (BaseException,),
        {"__module__": "pyo3_runtime"},
    )

    def _panicking_infer(_buf: bytes) -> tuple[str, str] | None:
        msg = "panic"
        raise fake_panic_cls(msg)

    def _raising_infer(_buf: bytes) -> tuple[str, str] | None:
        msg = "non-panic failure"
        raise ValueError(msg)

    with monkeypatch.context() as mp:
        mp.setattr(
            core,
            "_get_rust_ext",
            lambda: SimpleNamespace(infer_buffer_rs=_panicking_infer),
        )
        recovered = core.classify_file(
            second_png,
            classifiers="infer",
            custom_classifier=lambda _ctx: None,
        )
        assert recovered.mime_type == "image/png"
        walk_recovered = list(
            core.find_files(
                TraversalConfig(
                    root_paths=(tmp_path,),
                    classifiers=("infer",),
                    custom_classifier=lambda _ctx: None,
                ),
            ),
        )
        assert sorted(item.relative_path.name for item in walk_recovered) == [
            "crafted.bin",
            "valid.txt",
        ]

    with monkeypatch.context() as mp:
        mp.setattr(
            core,
            "_get_rust_ext",
            lambda: SimpleNamespace(infer_buffer_rs=_raising_infer),
        )
        with pytest.raises(ValueError, match="non-panic failure"):
            core.classify_file(
                second_png,
                classifiers="infer",
                custom_classifier=lambda _ctx: None,
            )

        with pytest.raises(ValueError, match="non-panic failure"):
            list(
                core.find_files(
                    TraversalConfig(
                        root_paths=(tmp_path,),
                        classifiers=("infer",),
                        custom_classifier=lambda _ctx: None,
                    ),
                ),
            )
