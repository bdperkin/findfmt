"""Unit tests for multi-Python session runners and verify_quality/dep_matrix entrypoints."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from tools import dep_matrix, verify_quality
from tools.dep_matrix import load_supported_pythons

from tests.unit.test_tools.test_dep_matrix import _proc


def test_supported_pythons_and_multi_python_runner(tmp_path: Path) -> None:
    assert load_supported_pythons(tmp_path / "missing.toml") == ()
    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text('[project]\nclassifiers = "not-a-list"\n', encoding="utf-8")
    assert load_supported_pythons(bad_toml) == ()
    good_toml = tmp_path / "pyproject.toml"
    good_toml.write_text(
        "[project]\n"
        "classifiers = [\n"
        '  "Programming Language :: Python :: 3.15",\n'
        '  "Programming Language :: Python :: 3.11",\n'
        '  "Programming Language :: Python :: 3 :: Only",\n'
        "]\n",
        encoding="utf-8",
    )
    assert load_supported_pythons(good_toml) == ("3.11", "3.15")
    assert verify_quality.list_sessions(tmp_path) == 0
    with patch("tools.verify_quality.subprocess.run", return_value=_proc(0)):
        assert verify_quality.is_python_available("3.13") is True

    with patch("tools.verify_quality.subprocess.run", return_value=_proc(1)):
        assert verify_quality.is_python_available("3.99") is False
        assert verify_quality.run_python_session("3.99", tmp_path) == "skipped"

    with (
        patch("tools.verify_quality.is_python_available", return_value=True),
        patch("tools.verify_quality.run_matrix_cell", return_value=True),
    ):
        assert verify_quality.run_python_session("3.11", tmp_path) == "passed"

    with (
        patch("tools.verify_quality.is_python_available", return_value=True),
        patch("tools.verify_quality.run_matrix_cell", return_value=False),
    ):
        assert verify_quality.run_python_session("3.11", tmp_path) == "failed"

    with patch(
        "tools.verify_quality.run_python_session",
        side_effect=["passed", "skipped"],
    ):
        assert verify_quality.run_multi_python(["3.11", "3.15"], tmp_path) == 0

    with patch(
        "tools.verify_quality.run_python_session",
        side_effect=["passed", "failed"],
    ):
        assert verify_quality.run_multi_python(["3.11", "3.15"], tmp_path) == 1

    with patch("tools.verify_quality.run_python_session", return_value="skipped"):
        assert verify_quality.run_multi_python(["3.15"], tmp_path) == 1


def test_verify_quality_main_and_module_entrypoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with patch("tools.verify_quality.run_quality_suite", return_value=0) as mock_suite:
        assert verify_quality.main([]) == 0
        mock_suite.assert_called_once()

    with patch("tools.verify_quality.list_sessions", return_value=0) as mock_list:
        assert verify_quality.main(["--list"], repo_root=tmp_path) == 0
        mock_list.assert_called_once_with(tmp_path)

    with patch("tools.verify_quality.run_multi_python", return_value=0) as mock_mp:
        assert verify_quality.main(["--all-pythons"], repo_root=tmp_path) == 0
        assert verify_quality.main(["--pythons", "3.11,3.15"], repo_root=tmp_path) == 0
        assert mock_mp.call_count == 2

    with patch("tools.verify_quality.run_matrix", return_value=0) as mock_matrix:
        assert verify_quality.main(["--smoke"], repo_root=tmp_path) == 0
        mock_matrix.assert_called_once()

    monkeypatch.setattr(sys, "argv", ["dep_matrix.py"])
    with (
        patch("subprocess.run", return_value=_proc(0)),
        pytest.raises(SystemExit) as exc_dep,
    ):
        runpy.run_path(str(Path(dep_matrix.__file__)), run_name="__main__")

    assert exc_dep.value.code == 0
    repo_root_str = str(Path(verify_quality.__file__).resolve().parent.parent)
    monkeypatch.setattr(sys, "argv", ["verify_quality.py", "--smoke"])
    monkeypatch.setattr(
        sys,
        "path",
        [p for p in sys.path if Path(p).resolve() != Path(repo_root_str).resolve()],
    )
    monkeypatch.delitem(sys.modules, "tools", raising=False)
    monkeypatch.delitem(sys.modules, "tools.dep_matrix", raising=False)
    with (
        patch("subprocess.run", return_value=_proc(0)),
        pytest.raises(SystemExit) as exc_vq,
    ):
        runpy.run_path(str(Path(verify_quality.__file__)), run_name="__main__")

    assert exc_vq.value.code == 0
