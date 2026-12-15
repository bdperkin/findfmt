"""CLI, missing-extra diagnostic, `--offline`, and Rust-bridge routing tests for `filetype` (#113)."""

from __future__ import annotations

import importlib
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import _fallback, core
from findfmt.classifiers import (
    NATIVE_CLASSIFIERS,
    ensure_classifier_chain_available,
    ensure_filetype_available,
    has_python_only_classifiers,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt.cli.diagnostics import get_diagnostics
from findfmt.cli.main import app
from findfmt.exceptions import (
    FindFmtError,
    MissingClassifierDependencyError,
    UnsupportedClassifierError,
)
from findfmt.models import TraversalConfig
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_filetype_backend import PDF_BYTES, PNG_BYTES

RUNNER = CliRunner()


def test_missing_filetype_extra_errors_cli_diagnostics_and_config_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify eager MissingClassifierDependencyError, localized CLI exit 2, and `--diagnostics`."""
    assert "filetype: " in get_diagnostics()
    with patch("findfmt.cli.diagnostics.version", side_effect=PackageNotFoundError):
        diag_missing = get_diagnostics()
        assert "identify: not installed" in diag_missing
        assert "filetype: not installed" in diag_missing

    empty_dir = tmp_path / "empty_scan"
    empty_dir.mkdir()
    sample = empty_dir / "doc.pdf"
    sample.write_bytes(PDF_BYTES)
    # Broken module lacking callable `guess` also raises MissingClassifierDependencyError
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "filetype", ModuleType("filetype"))
        with pytest.raises(
            MissingClassifierDependencyError,
            match=r"findfmt\[filetype\]",
        ):
            ensure_filetype_available()

    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "filetype", None)
        with pytest.raises(MissingClassifierDependencyError) as exc_info:
            ensure_classifier_chain_available(("mimetypes", "filetype"))

        err = exc_info.value
        assert isinstance(err, FindFmtError)
        assert isinstance(err, ImportError)
        assert err.classifier == "filetype"
        assert err.package == "filetype"
        assert err.extra == "filetype"
        assert "pip install 'findfmt[filetype]'" in str(err)
        with pytest.raises(MissingClassifierDependencyError):
            core.classify_file(sample, classifiers=("filetype",))

        with pytest.raises(MissingClassifierDependencyError):
            _fallback.classify_file(sample, classifiers=("filetype",))

        with pytest.raises(MissingClassifierDependencyError):
            next(
                core.find_files(
                    TraversalConfig(root_paths=(empty_dir,), classifiers=("filetype",)),
                ),
            )

        with pytest.raises(MissingClassifierDependencyError):
            next(
                _fallback.find_files(
                    TraversalConfig(root_paths=(empty_dir,), classifiers=("filetype",)),
                ),
            )

        with pytest.raises(MissingClassifierDependencyError):
            classify_file_offline(
                sample,
                relative_path=Path(sample.name),
                classifiers=("filetype",),
            )

        res_cli = RUNNER.invoke(
            app,
            ["--no-config", "--classifier", "filetype", str(empty_dir)],
        )
        assert res_cli.exit_code == 2
        assert "findfmt[filetype]" in res_cli.stderr
        cfg_file = tmp_path / "custom.toml"
        cfg_file.write_text('classifier = ["filetype"]\n', encoding="utf-8")
        res_cfg_fail = RUNNER.invoke(app, ["--config", str(cfg_file), str(empty_dir)])
        assert res_cfg_fail.exit_code == 2
        assert "findfmt[filetype]" in res_cfg_fail.stderr
        # Overriding config file `filetype` with `--classifier identify` succeeds without `filetype`
        res_cfg_override = RUNNER.invoke(
            app,
            ["--config", str(cfg_file), "--classifier", "identify", str(empty_dir)],
        )
        assert res_cfg_override.exit_code == 0
        assert "doc.pdf" in res_cfg_override.stdout


def test_filetype_cli_traversal_offline_and_rust_bridge_routing(tmp_path: Path) -> None:
    """Verify CLI traversal, `--from-file` / `--offline`, registry guards, and `_rust_ext` delegation."""
    assert normalize_classifier_chain("filetype, mimetypes, FILETYPE") == (
        "filetype",
        "mimetypes",
    )
    assert (
        frozenset(
            {
                "file_format",
                "identify",
                "infer",
                "magika",
                "mime_guess",
                "mimetype_detector",
                "mimetypes",
                "tree_magic",
            },
        )
        == NATIVE_CLASSIFIERS
    )
    assert has_python_only_classifiers(("identify", "mimetypes")) is False
    assert has_python_only_classifiers(("filetype",)) is True
    assert has_python_only_classifiers(("mimetypes", "filetype")) is True
    with pytest.raises(ValueError, match="built-in"):
        register_classifier("filetype", lambda _ctx: None)

    img = tmp_path / "hidden_png.dat"
    img.write_bytes(PNG_BYTES)
    txt = tmp_path / "notes.py"
    txt.write_text("x = 1\n", encoding="utf-8")
    manifest = tmp_path / "paths.txt"
    manifest.write_text("hidden_png.dat\nnotes.py\n", encoding="utf-8")
    # CLI traversal filtering by `png` tag emitted by `filetype`
    res_find = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--classifier",
            "filetype",
            "-t",
            "png",
            "--list-tags",
            str(tmp_path),
        ],
    )
    assert res_find.exit_code == 0
    assert "hidden_png.dat" in res_find.stdout
    assert "mime:image/png" in res_find.stdout
    assert "notes.py" not in res_find.stdout
    # `--from-file` online reads magic bytes; `--offline` returns unmatched for standalone `filetype`
    # and falls through cleanly when chained (`filetype,identify`)
    res_online = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--classifier",
            "filetype",
            "-t",
            "png",
            str(tmp_path),
        ],
    )
    assert res_online.exit_code == 0
    assert res_online.stdout.strip() == "hidden_png.dat"
    res_offline_alone = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "filetype",
            "-t",
            "png",
            "--exit-status",
            str(tmp_path),
        ],
    )
    assert res_offline_alone.exit_code == 1
    res_offline_chain = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "filetype,identify",
            "-t",
            "python",
            str(tmp_path),
        ],
    )
    assert res_offline_chain.exit_code == 0
    assert res_offline_chain.stdout.strip() == "notes.py"
    absent_png_offline = classify_file_offline(
        tmp_path / "absent_photo.png",
        relative_path=Path("absent_photo.png"),
        classifiers=("filetype", "identify"),
    )
    assert absent_png_offline.mime_type == "image/png"
    assert {"png", "image", "mime:image/png"} <= set(absent_png_offline.tags)
    # Direct `_rust_ext` calls: `find_files` delegates via WalkPrep::PythonFallback; `classify_file` rejects
    if findfmt.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        cfg = TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"png"}),
            classifiers=("filetype",),
        )
        assert [f.path.name for f in rust_ext.find_files(cfg)] == ["hidden_png.dat"]
        with pytest.raises(UnsupportedClassifierError):
            rust_ext.classify_file(img, classifiers=("filetype",))
