"""Unit tests for tools/benchmark.py compare-mode error paths, isolation, and bootstrap (#586)."""

from __future__ import annotations

import io
import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from tools.benchmark import (
    BenchmarkMetric,
    build_parser,
    main,
    measure_traversal,
    run_compare_mode,
)
from tools.benchmark_backends import ALL_FORMATS, _measure_scenario_subprocess

from tests.unit.conftest import REPO_ROOT


def test_compare_mode_error_paths_and_output_variants(tmp_path: Path) -> None:
    """Verify missing target-dir, output variants, and subprocess error handling."""
    err_missing = io.StringIO()
    with patch("sys.stderr", err_missing):
        assert main(["--backend", "compare", "--target-dir", str(tmp_path / "nope")]) == 1

    assert "does not exist" in err_missing.getvalue()
    parser = build_parser()
    fake_metric = BenchmarkMetric(
        "custom",
        "/p",
        4,
        1,
        0.01,
        400.0,
        100.0,
        0.5,
        512,
        0.5,
        20.0,
        "python",
    )
    ok_proc = subprocess.CompletedProcess(
        args=["cmd"],
        returncode=0,
        stdout=json.dumps({"metrics": [fake_metric.to_dict()]}),
        stderr="",
    )
    args_native = parser.parse_args(
        ["--backend", "compare", "--tier", "small", "--files", "4"],
    )
    with (
        patch(
            "tools.benchmark_backends.is_native_rust_find_available",
            return_value=True,
        ),
        patch("tools.benchmark_backends.subprocess.run", return_value=ok_proc),
    ):
        report = run_compare_mode(args_native)

    assert report is not None
    assert report.rust_backend_status == "native"
    only_out = tmp_path / "only_out.json"
    with patch.dict(
        main.__globals__,
        {"run_compare_mode": MagicMock(return_value=report)},
    ):
        assert main(["--backend", "compare", "--output", str(only_out)]) == 0
        assert only_out.is_file()
        json_buf = io.StringIO()
        with patch("sys.stdout", json_buf):
            assert main(["--backend", "compare", "--json"]) == 0

        assert json.loads(json_buf.getvalue())["rust_backend_status"] == "native"

    args_sub = parser.parse_args(["--backend", "compare", "--files", "2"])
    bad_proc = subprocess.CompletedProcess(
        args=["cmd"],
        returncode=1,
        stdout="",
        stderr="boom",
    )
    with (
        patch("tools.benchmark_backends.subprocess.run", return_value=bad_proc),
        pytest.raises(RuntimeError, match="Subprocess benchmark failed"),
    ):
        _measure_scenario_subprocess(
            tmp_path,
            "python",
            ("traversal", "small"),
            "python",
            args_sub,
        )

    bad_json_proc = subprocess.CompletedProcess(
        args=["cmd"],
        returncode=0,
        stdout="{bad",
        stderr="",
    )
    with (
        patch("tools.benchmark_backends.subprocess.run", return_value=bad_json_proc),
        pytest.raises(RuntimeError, match="Invalid JSON output"),
    ):
        _measure_scenario_subprocess(
            tmp_path,
            "python",
            ("traversal", "small"),
            "python",
            args_sub,
        )

    err_sub = io.StringIO()
    with (
        patch.dict(
            main.__globals__,
            {"run_compare_mode": MagicMock(side_effect=RuntimeError("sub crash"))},
        ),
        patch("sys.stderr", err_sub),
    ):
        assert main(["--backend", "compare", "--files", "2"]) == 1

    assert "sub crash" in err_sub.getvalue()


def test_compare_mode_rejects_baseline_and_isolates_formats(tmp_path: Path) -> None:
    """Verify baseline option rejection (exit 2) and per-format subprocess RSS isolation."""
    for bad_flag in (
        ["--save-baseline", str(tmp_path / "b.json")],
        ["--baseline", str(tmp_path / "b.json")],
        ["--threshold", "5.0"],
    ):
        err_base = io.StringIO()
        mock_run = MagicMock()
        with (
            patch.dict(main.__globals__, {"run_compare_mode": mock_run}),
            patch("sys.stderr", err_base),
        ):
            assert main(["--backend", "compare", *bad_flag]) == 2
            mock_run.assert_not_called()

        assert "not supported with --backend compare" in err_base.getvalue()

    parser = build_parser()
    fake_metric = BenchmarkMetric(
        "custom",
        "/p",
        2,
        1,
        0.01,
        200.0,
        100.0,
        0.5,
        512,
        0.5,
        20.0,
        "python",
    )
    ok_proc = subprocess.CompletedProcess(
        args=["cmd"],
        returncode=0,
        stdout=json.dumps({"metrics": [fake_metric.to_dict()]}),
        stderr="",
    )
    args_all_fmt = parser.parse_args(
        ["--backend", "compare", "--tier", "small", "--format", "all", "--files", "2"],
    )
    with (
        patch(
            "tools.benchmark_backends.is_native_rust_find_available",
            return_value=True,
        ),
        patch(
            "tools.benchmark_backends.subprocess.run",
            return_value=ok_proc,
        ) as mock_sub,
    ):
        all_fmt_report = run_compare_mode(args_all_fmt)

    assert all_fmt_report is not None
    assert mock_sub.call_count == 2 * len(ALL_FORMATS)
    invoked_cmds = [c.args[0] for c in mock_sub.call_args_list]
    assert len({cmd[cmd.index("--target-dir") + 1] for cmd in invoked_cmds}) == 1
    assert {cmd[cmd.index("--format") + 1] for cmd in invoked_cmds} == set(ALL_FORMATS)


def test_benchmark_script_bootstrap_and_empty_stream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify empty streaming formatter latency and direct script sys.path bootstrap."""
    empty_dir = tmp_path / "empty_fmt"
    empty_dir.mkdir()
    empty_metric = measure_traversal(empty_dir, "empty_text", output_format="text")
    assert empty_metric.files_count == 0
    assert empty_metric.first_file_latency_ms == 0.0
    bench_script = REPO_ROOT / "tools" / "benchmark.py"
    repo_root_resolved = bench_script.parent.parent.resolve()
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "--target-dir", str(empty_dir)])
    monkeypatch.setattr(
        sys,
        "path",
        [p for p in sys.path if Path(p).resolve() != repo_root_resolved],
    )
    monkeypatch.delitem(sys.modules, "tools", raising=False)
    monkeypatch.delitem(sys.modules, "tools.benchmark_backends", raising=False)
    with patch("sys.stdout", io.StringIO()), pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(bench_script), run_name="__main__")

    assert exc_info.value.code == 0
