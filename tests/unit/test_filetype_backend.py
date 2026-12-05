"""Unit and CLI integration tests for the optional `filetype` magic-number classifier (#113)."""

from __future__ import annotations

import importlib
import os
import stat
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
    FILETYPE_HEADER_BYTES,
    NATIVE_CLASSIFIERS,
    ClassifierBackend,
    ClassifierContext,
    classify_with_filetype,
    ensure_classifier_chain_available,
    ensure_filetype_available,
    has_python_only_classifiers,
    normalize_classifier_chain,
    register_classifier,
)
from findfmt.classifiers._inspection import _read_initial_buffer
from findfmt.cli.diagnostics import get_diagnostics
from findfmt.cli.main import app
from findfmt.exceptions import (
    FindFmtError,
    MissingClassifierDependencyError,
    UnsupportedClassifierError,
)
from findfmt.models import TraversalConfig
from findfmt.parsers.engine import classify_file_offline

RUNNER = CliRunner()

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"
ZIP_BYTES = b"PK\x03\x04\x14\x00\x00\x00\x08\x00" + b"\x00" * 32
GZIP_BYTES = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03"
MP3_BYTES = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 32
TAR_BYTES = b"\x00" * 257 + b"ustar\x0000" + b"\x00" * 256


@pytest.mark.parametrize(
    "case",
    [
        ("sample.png", PNG_BYTES, "png", "image/png", "image"),
        ("spoofed_png.txt", PNG_BYTES, "png", "image/png", "image"),
        ("report.pdf", PDF_BYTES, "pdf", "application/pdf", "application"),
        ("archive.zip", ZIP_BYTES, "zip", "application/zip", "application"),
        ("shallow_container.docx", ZIP_BYTES, "zip", "application/zip", "application"),
        ("bundle.tar.gz", GZIP_BYTES, "gz", "application/gzip", "application"),
        ("track.mp3", MP3_BYTES, "mp3", "audio/mpeg", "audio"),
        ("deep_offset.tar", TAR_BYTES, "tar", "application/x-tar", "application"),
    ],
)
def test_filetype_magic_signature_detection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, bytes, str, str, str],
) -> None:
    """Verify binary magic-number detection across `core`, `_fallback`, and `FINDFMT_NO_EXTENSIONS=1`."""
    filename, payload, expected_ext, expected_mime, expected_media = case
    assert FILETYPE_HEADER_BYTES == 8192
    target = tmp_path / filename
    target.write_bytes(payload)

    core_info = core.classify_file(target, root_path=tmp_path, classifiers=("filetype",))
    fallback_info = _fallback.classify_file(target, root_path=tmp_path, classifiers="FILETYPE")
    monkeypatch.setenv("FINDFMT_NO_EXTENSIONS", "1")
    no_ext_info = core.classify_file(target, root_path=tmp_path, classifiers=[ClassifierBackend.FILETYPE])

    assert core_info == fallback_info == no_ext_info
    assert core_info.mime_type == expected_mime
    assert core_info.shebang is None
    assert {"file", "binary", expected_ext, expected_media, f"mime:{expected_mime}"} <= set(core_info.tags)


def test_filetype_priority_chains_and_single_open_header_reuse(tmp_path: Path) -> None:
    """Verify priority-chain short-circuiting, fallthrough, and single-open header sharing."""
    known_txt = tmp_path / "readme.txt"
    known_txt.write_text("hello world\n", encoding="utf-8")
    noext_png = tmp_path / "mystery_asset"
    noext_png.write_bytes(PNG_BYTES)
    noext_script = tmp_path / "deploy_runner"
    noext_script.write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
    noext_script.chmod(noext_script.stat().st_mode | stat.S_IXUSR)
    empty_file = tmp_path / "empty.bin"
    empty_file.write_bytes(b"")

    # Standalone filetype misses plain text and 0-byte files cleanly
    miss_script = core.classify_file(noext_script, classifiers=("filetype",))
    assert miss_script.mime_type is None
    assert miss_script.shebang is None
    assert "python" not in miss_script.tags
    assert core.classify_file(empty_file, classifiers=("filetype",)).mime_type is None
    assert core.classify_file(tmp_path / "missing.png", classifiers=("filetype",)).mime_type is None
    assert core.classify_file(tmp_path, classifiers=("filetype",)).mime_type is None

    # mimetypes -> filetype -> identify: known extension short-circuits before opening file
    with patch("os.open", side_effect=AssertionError("mimetypes stage must short-circuit")):
        short_txt = core.classify_file(known_txt, classifiers=("mimetypes", "filetype", "identify"))

    assert short_txt.mime_type == "text/plain"

    # Extensionless PNG misses mimetypes and matches filetype without invoking identify
    chain_png = core.classify_file(noext_png, classifiers=("mimetypes", "filetype", "identify"))
    assert chain_png.mime_type == "image/png"
    assert {"png", "binary", "image", "mime:image/png"} <= set(chain_png.tags)

    # Extensionless Python script misses mimetypes + filetype and falls through to identify in 1 open()
    open_calls: list[Path] = []
    real_read = _read_initial_buffer

    def _spy_read(p: Path, max_bytes: int = 2048) -> tuple[bytes, os.stat_result | None]:
        open_calls.append(p)
        return real_read(p, max_bytes=max_bytes)

    with patch("findfmt.classifiers.identify_backend._read_initial_buffer", side_effect=_spy_read):
        chain_script = core.classify_file(noext_script, classifiers=("mimetypes", "filetype", "identify"))

    assert open_calls == [noext_script]
    assert chain_script.shebang == "#!/usr/bin/env python3"
    assert "python" in chain_script.tags


def test_filetype_fifo_nonblocking_safety_and_blank_extension_edge_case(tmp_path: Path) -> None:
    """Ensure named pipes never block or emit `file` tags, including TOCTOU FIFO swaps."""
    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "unwritten.pipe"
        os.mkfifo(fifo_path)
        fifo_info = core.classify_file(fifo_path, classifiers=("filetype",))
        assert fifo_info.mime_type is None
        assert "file" not in fifo_info.tags

    # Simulate TOCTOU swap from regular file during initial stat to FIFO on open() across all OSes
    swapped = tmp_path / "swapped_target.bin"
    swapped.write_bytes(PNG_BYTES)
    orig_st = swapped.stat()
    fifo_stat = os.stat_result((stat.S_IFIFO | 0o600, *orig_st[1:]))
    with patch(
        "findfmt.classifiers.identify_backend._read_initial_buffer",
        return_value=(b"", fifo_stat),
    ):
        swapped_info = core.classify_file(swapped, classifiers=("filetype",))

    assert swapped_info.mime_type is None
    assert "file" not in swapped_info.tags

    # Cover synthetic filetype match with blank extension string
    ctx = ClassifierContext(
        path=swapped,
        str_path=str(swapped),
        exists=True,
        is_file=True,
        is_dir=False,
        is_symlink=False,
        is_executable=False,
        follow_symlinks=False,
        symlink_target=None,
        stat_result=orig_st,
        read_header=lambda _n: b"CUSTOM",
    )
    blank_match = SimpleNamespace(extension="   ", mime="application/x-custom")
    fake_mod = SimpleNamespace(guess=lambda _buf: blank_match)
    with patch("findfmt.classifiers.filetype_backend.ensure_filetype_available", return_value=fake_mod):
        outcome = classify_with_filetype(ctx)

    assert outcome.matched is True
    assert outcome.mime_type == "application/x-custom"
    assert {"file", "binary", "application", "mime:application/x-custom"} <= set(outcome.tags)
    assert "" not in outcome.tags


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
        with pytest.raises(MissingClassifierDependencyError, match=r"findfmt\[filetype\]"):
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
            next(core.find_files(TraversalConfig(root_paths=(empty_dir,), classifiers=("filetype",))))

        with pytest.raises(MissingClassifierDependencyError):
            next(_fallback.find_files(TraversalConfig(root_paths=(empty_dir,), classifiers=("filetype",))))

        with pytest.raises(MissingClassifierDependencyError):
            classify_file_offline(sample, relative_path=Path(sample.name), classifiers=("filetype",))

        res_cli = RUNNER.invoke(app, ["--no-config", "--classifier", "filetype", str(empty_dir)])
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
    assert normalize_classifier_chain("filetype, mimetypes, FILETYPE") == ("filetype", "mimetypes")
    assert frozenset({"identify", "mimetypes"}) == NATIVE_CLASSIFIERS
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
        ["--no-config", "--classifier", "filetype", "-t", "png", "--list-tags", str(tmp_path)],
    )
    assert res_find.exit_code == 0
    assert "hidden_png.dat" in res_find.stdout
    assert "mime:image/png" in res_find.stdout
    assert "notes.py" not in res_find.stdout

    # `--from-file` online reads magic bytes; `--offline` returns unmatched for standalone `filetype`
    # and falls through cleanly when chained (`filetype,identify`)
    res_online = RUNNER.invoke(
        app,
        ["--no-config", "--from-file", str(manifest), "--classifier", "filetype", "-t", "png", str(tmp_path)],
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
