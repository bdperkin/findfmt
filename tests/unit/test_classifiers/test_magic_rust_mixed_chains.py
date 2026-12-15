"""Mixed-chain, synthetic-context, and panic-recovery tests for magic Rust backends (#812)."""

from __future__ import annotations

from pathlib import Path

import pytest

import findfmt
from findfmt import ClassificationOutcome, clear_classifiers, core, register_classifier
from findfmt import classifier as py_classifier
from findfmt.classifiers import (
    classify_with_file_format,
    classify_with_mimetype_detector,
)
from findfmt.classifiers.magic_rust_backends import (
    ACTIVE_RUST_FILE_FORMAT_BUFFER,
    ACTIVE_RUST_FILE_FORMAT_PATH,
    ACTIVE_RUST_MIMETYPE_DETECTOR,
)
from tests.unit.test_classifiers.test_magic_rust_backends import (
    SVG_BYTES,
    _synthetic_ctx,
)


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_mixed_chains_synthetic_contexts_and_panic_recovery(tmp_path: Path) -> None:
    """Verify mixed chains, synthetic contexts, compound extensions, and panic recovery (#812)."""
    svg_file = tmp_path / "vector.dat"
    svg_file.write_bytes(SVG_BYTES)
    txt_file = tmp_path / "note.custom"
    txt_file.write_bytes(b"plain note\n")
    register_classifier(
        "tail_custom",
        lambda _ctx: ClassificationOutcome(
            matched=True,
            tags=frozenset({"custom_hit"}),
            mime_type="text/x-custom",
        ),
    )
    if core.get_file_format_status() == "active" and core.get_mimetype_detector_status() == "active":
        for stage in ("file_format", "mimetype_detector"):
            hit_svg = findfmt.classify_file(
                svg_file,
                classifiers=(stage, "tail_custom"),
            )
            assert hit_svg.mime_type == "image/svg+xml"
            assert "svg" in hit_svg.tags
            hit_txt = findfmt.classify_file(
                txt_file,
                classifiers=(stage, "tail_custom"),
            )
            assert hit_txt.mime_type == "text/x-custom"
            assert "custom_hit" in hit_txt.tags
    # Direct synthetic context coverage (absent entry, `stat_result=None` buffer hook, compound ext)
    absent_ctx = _synthetic_ctx(tmp_path / "absent.bin", exists=False)
    assert classify_with_file_format(absent_ctx).matched is False
    assert classify_with_mimetype_detector(absent_ctx).matched is False
    empty_file = tmp_path / "empty.dat"
    empty_file.write_bytes(b"")
    synth_ctx = _synthetic_ctx(tmp_path / "virtual_only.bin", payload=b"ARCHIVE")
    empty_synth_ctx = _synthetic_ctx(tmp_path / "virtual_empty.bin")
    ff_tok = ACTIVE_RUST_FILE_FORMAT_BUFFER.set(
        lambda buf: ("text/x-archive", ".tar.gz") if buf == b"ARCHIVE" else None,
    )
    md_tok = ACTIVE_RUST_MIMETYPE_DETECTOR.set(
        lambda buf: (
            ("application/x-tar", "tar.gz", ["application/gzip"])
            if buf == b"ARCHIVE"
            else (("image/svg+xml", "svg", ["text/plain"]) if buf in {b"SVG", SVG_BYTES} else None)
        ),
    )
    try:
        ff_out = classify_with_file_format(synth_ctx)
        assert ff_out.matched is True
        assert {"text", "tar.gz", "gz", "mime:text/x-archive"} <= ff_out.tags
        assert (
            classify_with_file_format(
                _synthetic_ctx(
                    svg_file,
                    payload=b"ARCHIVE",
                    stat_result=svg_file.stat(),
                ),
            ).matched
            is True
        )
        assert classify_with_file_format(empty_synth_ctx).matched is False
        md_out = classify_with_mimetype_detector(synth_ctx)
        assert md_out.matched is True
        assert {"binary", "tar.gz", "gz", "mime:application/gzip"} <= md_out.tags
        md_svg = classify_with_mimetype_detector(
            _synthetic_ctx(tmp_path / "v.bin", payload=b"SVG"),
        )
        assert {"text", "svg", "mime:text/plain"} <= md_svg.tags
        assert (
            classify_with_mimetype_detector(
                _synthetic_ctx(tmp_path / "m.bin", payload=b"MISS"),
            ).matched
            is False
        )
        assert classify_with_mimetype_detector(empty_synth_ctx).matched is False
        assert py_classifier.classify_file(
            svg_file,
            classifiers="mimetype_detector",
        ).mime_type == ("image/svg+xml")
        assert py_classifier.classify_file(
            empty_file,
            classifiers=("mimetype_detector", "tail_custom"),
        ).mime_type == ("text/x-custom")
    finally:
        ACTIVE_RUST_MIMETYPE_DETECTOR.reset(md_tok)
        ACTIVE_RUST_FILE_FORMAT_BUFFER.reset(ff_tok)

    path_only_tok = ACTIVE_RUST_FILE_FORMAT_PATH.set(
        lambda p: ("image/png", "png") if Path(p).name == "vector.dat" else None,
    )
    try:
        assert classify_with_file_format(synth_ctx).matched is False
        assert py_classifier.classify_file(svg_file, classifiers="file_format").mime_type == "image/png"
        assert py_classifier.classify_file(
            txt_file,
            classifiers=("file_format", "tail_custom"),
        ).mime_type == ("text/x-custom")
    finally:
        ACTIVE_RUST_FILE_FORMAT_PATH.reset(path_only_tok)
