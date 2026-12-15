"""CLI, Python-3.12 gating, missing-extra diagnostic, and `--offline` tests for `puremagic` (#114)."""

from __future__ import annotations

import importlib
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import _fallback, core
from findfmt.classifiers import (
    NATIVE_CLASSIFIERS,
    PUREMAGIC_MIN_PYTHON,
    ensure_classifier_chain_available,
    ensure_puremagic_available,
    has_python_only_classifiers,
    normalize_classifier_chain,
    puremagic_backend,
    register_classifier,
)
from findfmt.cli.diagnostics import get_diagnostics
from findfmt.cli.main import app
from findfmt.exceptions import (
    FindFmtError,
    MissingClassifierDependencyError,
    UnsupportedClassifierError,
    UnsupportedClassifierRuntimeError,
)
from findfmt.models import TraversalConfig
from findfmt.parsers.engine import classify_file_offline
from tests.unit.test_classifiers.test_puremagic_backend import (
    PDF_BYTES,
    PNG_BYTES,
    _make_fake_puremagic,
)

RUNNER = CliRunner()


def test_puremagic_python_311_runtime_gating_and_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Python <3.12 raises UnsupportedClassifierRuntimeError and CLI exits with code 2."""
    assert PUREMAGIC_MIN_PYTHON == (3, 12)
    sample = tmp_path / "doc.pdf"
    sample.write_bytes(PDF_BYTES)
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 11))
    monkeypatch.setattr(
        "findfmt.cli.diagnostics.get_python_version_pair",
        lambda: (3, 11),
    )
    diag_py311 = get_diagnostics()
    assert "puremagic: requires Python >=3.12" in diag_py311
    with pytest.raises(UnsupportedClassifierRuntimeError) as exc_info:
        ensure_classifier_chain_available(("mimetypes", "puremagic"))

    err = exc_info.value
    assert isinstance(err, FindFmtError)
    assert isinstance(err, RuntimeError)
    assert err.classifier == "puremagic"
    assert err.min_python == "3.12"
    assert err.current_python == "3.11"
    assert ">=3.12" in str(err)
    res_cli = RUNNER.invoke(
        app,
        ["--no-config", "--classifier", "puremagic", str(tmp_path)],
    )
    assert res_cli.exit_code == 2
    assert ">=3.12" in res_cli.stderr
    # Overriding config file `puremagic` with `--classifier identify` succeeds on Python 3.11
    cfg_file = tmp_path / "py311.toml"
    cfg_file.write_text('classifier = ["puremagic"]\n', encoding="utf-8")
    res_override = RUNNER.invoke(
        app,
        ["--config", str(cfg_file), "--classifier", "identify", str(tmp_path)],
    )
    assert res_override.exit_code == 0
    assert "doc.pdf" in res_override.stdout


def test_missing_puremagic_extra_errors_and_diagnostics_on_py312_plus(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify MissingClassifierDependencyError and `--diagnostics` when `puremagic` is absent."""
    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    monkeypatch.setattr(
        "findfmt.cli.diagnostics.get_python_version_pair",
        lambda: (3, 12),
    )
    with patch("findfmt.cli.diagnostics.version", return_value="2.3.0"):
        assert "puremagic: 2.3.0" in get_diagnostics()

    with patch("findfmt.cli.diagnostics.version", side_effect=PackageNotFoundError):
        assert "puremagic: not installed" in get_diagnostics()

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    sample = empty_dir / "doc.pdf"
    sample.write_bytes(PDF_BYTES)
    # Broken module lacking callable `magic_stream` raises MissingClassifierDependencyError
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "puremagic", ModuleType("puremagic"))
        with pytest.raises(
            MissingClassifierDependencyError,
            match=r"findfmt\[puremagic\]",
        ):
            ensure_puremagic_available()

    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "puremagic", None)
        with pytest.raises(MissingClassifierDependencyError) as exc_info:
            ensure_classifier_chain_available(("puremagic",))

        err = exc_info.value
        assert err.classifier == "puremagic"
        assert err.package == "puremagic"
        assert err.extra == "puremagic"
        assert "pip install 'findfmt[puremagic]'" in str(err)
        with pytest.raises(MissingClassifierDependencyError):
            core.classify_file(sample, classifiers=("puremagic",))

        with pytest.raises(MissingClassifierDependencyError):
            _fallback.classify_file(sample, classifiers=("puremagic",))

        with pytest.raises(MissingClassifierDependencyError):
            next(
                core.find_files(
                    TraversalConfig(root_paths=(empty_dir,), classifiers=("puremagic",)),
                ),
            )

        with pytest.raises(MissingClassifierDependencyError):
            next(
                _fallback.find_files(
                    TraversalConfig(root_paths=(empty_dir,), classifiers=("puremagic",)),
                ),
            )

        with pytest.raises(MissingClassifierDependencyError):
            classify_file_offline(
                sample,
                relative_path=Path(sample.name),
                classifiers=("puremagic",),
            )

        res_cli = RUNNER.invoke(
            app,
            ["--no-config", "--classifier", "puremagic", str(empty_dir)],
        )
        assert res_cli.exit_code == 2
        assert "findfmt[puremagic]" in res_cli.stderr


def test_puremagic_cli_traversal_offline_and_rust_bridge_routing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CLI traversal, `--from-file` / `--offline`, registry guards, and `_rust_ext` delegation."""
    assert normalize_classifier_chain("puremagic, mimetypes, PUREMAGIC") == (
        "puremagic",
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
    assert has_python_only_classifiers(("puremagic",)) is True
    assert has_python_only_classifiers(("mimetypes", "puremagic")) is True
    with pytest.raises(ValueError, match="built-in"):
        register_classifier("puremagic", lambda _ctx: None)

    monkeypatch.setattr(puremagic_backend, "get_python_version_pair", lambda: (3, 12))
    monkeypatch.setitem(
        sys.modules,
        "puremagic",
        _make_fake_puremagic(
            lambda data, _fn: (
                [SimpleNamespace(extension=".png", mime_type="image/png")]
                if data.startswith(b"\x89PNG")
                else []
            ),
        ),
    )
    img = tmp_path / "hidden_png.dat"
    img.write_bytes(PNG_BYTES)
    txt = tmp_path / "notes.py"
    txt.write_text("x = 1\n", encoding="utf-8")
    manifest = tmp_path / "paths.txt"
    manifest.write_text("hidden_png.dat\nnotes.py\n", encoding="utf-8")
    res_find = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--classifier",
            "puremagic",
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
    res_offline_alone = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "puremagic",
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
            "puremagic,identify",
            "-t",
            "python",
            str(tmp_path),
        ],
    )
    assert res_offline_chain.exit_code == 0
    assert res_offline_chain.stdout.strip() == "notes.py"
    if findfmt.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        cfg = TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"png"}),
            classifiers=("puremagic",),
        )
        assert [f.path.name for f in rust_ext.find_files(cfg)] == ["hidden_png.dat"]
        with pytest.raises(UnsupportedClassifierError):
            rust_ext.classify_file(img, classifiers=("puremagic",))
