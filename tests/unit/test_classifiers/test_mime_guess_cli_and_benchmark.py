"""CLI, `--from-file --offline`, surrogate path, and benchmark tests for `mime_guess` (#810)."""

from __future__ import annotations

import importlib
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from tools.benchmark import (
    BenchmarkMetric,
    build_parser,
    main,
    measure_traversal,
    run_compare_mode,
)
from tools.benchmark_backends import _build_subprocess_cmd
from tools.benchmark_models import load_baseline_classifiers
from typer.testing import CliRunner

import findfmt
from findfmt import clear_classifiers, core, register_classifier
from findfmt.cli.main import app
from findfmt.parsers.engine import classify_file_offline

RUNNER = CliRunner()


@pytest.fixture(autouse=True)
def _reset_registry() -> object:
    """Ensure custom classifier registrations do not leak across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_mime_guess_cli_from_file_offline_and_benchmark_flags(tmp_path: Path) -> None:
    """Verify CLI `--classifier mime-guess`, `--from-file --offline`, config TOML, and benchmark CLI."""
    txt_file = tmp_path / "readme.txt"
    txt_file.write_bytes(b"hello\n")
    json_file = tmp_path / "meta.json"
    json_file.write_bytes(b"{}\n")
    manifest = tmp_path / "manifest.txt"
    manifest.write_bytes(b"readme.txt\nmeta.json\nabsent_virtual.png\n")
    res_cli = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--classifier",
            "mime-guess",
            "-t",
            "application",
            "--list-tags",
            str(tmp_path),
        ],
    )
    assert res_cli.exit_code == 0
    assert "meta.json" in res_cli.stdout
    assert "mime:application/json" in res_cli.stdout
    assert "readme.txt" not in res_cli.stdout
    res_offline = RUNNER.invoke(
        app,
        [
            "--no-config",
            "--from-file",
            str(manifest),
            "--offline",
            "--classifier",
            "mime_guess",
            "-t",
            "image",
            "--list-tags",
            str(tmp_path),
        ],
    )
    assert res_offline.exit_code == 0
    assert "absent_virtual.png" in res_offline.stdout
    assert "mime:image/png" in res_offline.stdout
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    cfg_toml = cfg_dir / "findfmt.toml"
    cfg_toml.write_bytes(b'classifier = ["mime-guess", "identify"]\n')
    res_cfg = RUNNER.invoke(
        app,
        ["--config", str(cfg_toml), "-t", "text", str(tmp_path)],
    )
    assert res_cfg.exit_code == 0
    assert "readme.txt" in res_cfg.stdout
    bench_dir = tmp_path / "bench"
    bench_dir.mkdir()
    (bench_dir / "readme.txt").write_bytes(b"hello\n")
    (bench_dir / "meta.json").write_bytes(b"{}\n")
    parsed = build_parser().parse_args(
        [
            "--target-dir",
            str(bench_dir),
            "--classifier",
            "mime_guess",
            "--tag",
            "application",
        ],
    )
    assert parsed.classifier == "mime_guess"
    assert _build_subprocess_cmd(bench_dir, "auto", "traversal", parsed)[-2:] == [
        "--classifier",
        "mime_guess",
    ]
    metric = measure_traversal(
        bench_dir,
        "unit",
        tag_filter="application",
        classifiers="mime_guess",
    )
    assert metric.files_count == 1


def test_surrogate_escaped_paths_and_benchmark_classifier_guards(
    tmp_path: Path,
) -> None:
    """Verify PEP 383 surrogate paths in `guess_mime_rs` and benchmark classifier validation/baselines."""
    surrogate_png = "bad_\udcff.png"
    if core.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        assert rust_ext.guess_mime_rs(surrogate_png) == "image/png"

    surrogate_info = classify_file_offline(
        Path(surrogate_png),
        relative_path=Path(surrogate_png),
        classifiers="mime_guess",
    )
    assert surrogate_info.mime_type == "image/png"
    assert {"mime:image/png", "image"} <= surrogate_info.tags
    assert findfmt.classify_file(Path(surrogate_png), classifiers="mime_guess").mime_type == "image/png"
    # Empty `--classifier ""` is forwarded in compare mode and rejected cleanly in both modes
    parsed_empty = build_parser().parse_args(
        ["--target-dir", str(tmp_path), "--classifier", ""],
    )
    empty_cmd = _build_subprocess_cmd(tmp_path, "auto", "traversal", parsed_empty)
    assert empty_cmd[-2:] == ["--classifier", ""]
    with patch("sys.stderr", io.StringIO()):
        assert main(["--target-dir", str(tmp_path), "--classifier", ""]) == 1
        assert (
            main(
                [
                    "--backend",
                    "compare",
                    "--target-dir",
                    str(tmp_path),
                    "--classifier",
                    "",
                ],
            )
            == 1
        )
    # Baseline records normalized classifier chain and rejects mismatched classifier comparisons
    (tmp_path / "item.json").write_bytes(b"{}\n")
    base_json = tmp_path / "baseline.json"
    assert (
        main(
            [
                "--target-dir",
                str(tmp_path),
                "--classifier",
                "mime-guess",
                "--save-baseline",
                str(base_json),
            ],
        )
        == 0
    )
    assert load_baseline_classifiers(base_json) == ("mime_guess",)
    err_mismatch = io.StringIO()
    with patch("sys.stderr", err_mismatch):
        assert (
            main(
                [
                    "--target-dir",
                    str(tmp_path),
                    "--classifier",
                    "identify",
                    "--baseline",
                    str(base_json),
                ],
            )
            == 1
        )

    assert "does not match current chain" in err_mismatch.getvalue()
    # Built-in Python-only classifiers mark `rust_backend_status` as `"fallback"`; custom hooks reject compare
    fake_metric = BenchmarkMetric(
        "custom",
        "/p",
        1,
        1,
        0.01,
        100.0,
        100.0,
        0.5,
        512,
        0.5,
        20.0,
        "python",
    )
    ok_proc = subprocess.CompletedProcess(
        ["cmd"],
        0,
        json.dumps({"metrics": [fake_metric.to_dict()]}),
        "",
    )
    args_filetype = build_parser().parse_args(
        [
            "--backend",
            "compare",
            "--target-dir",
            str(tmp_path),
            "--classifier",
            "filetype",
        ],
    )
    with (
        patch(
            "tools.benchmark_backends.is_native_rust_find_available",
            return_value=True,
        ),
        patch("tools.benchmark_backends.subprocess.run", return_value=ok_proc),
        patch("sys.stderr", io.StringIO()),
    ):
        comp_report = run_compare_mode(args_filetype)

    assert comp_report is not None
    assert comp_report.rust_backend_status == "fallback"
    assert comp_report.classifiers == ("filetype",)
    register_classifier("py_only_hook", lambda _ctx: None)
    args_custom = build_parser().parse_args(
        [
            "--backend",
            "compare",
            "--target-dir",
            str(tmp_path),
            "--classifier",
            "py_only_hook",
        ],
    )
    with pytest.raises(RuntimeError, match="Process-local custom classifiers"):
        run_compare_mode(args_custom)

    assert measure_traversal(tmp_path, "py_only", classifiers="py_only_hook").backend == "python"
