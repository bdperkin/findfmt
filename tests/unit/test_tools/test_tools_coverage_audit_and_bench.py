"""Coverage tests for audit, sync, coverage, linter, and benchmark tool edges."""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from tools import (
    benchmark_models,
    codecov_yaml_updater,
    line_linter,
    rust_coverage,
    sync_codecov_components,
    sync_pre_commit_deps,
)
from tools.benchmark_backends import _build_subprocess_cmd, _resolve_compare_rust_target
from tools.benchmark_cli import _load_comparisons
from tools.benchmark_runner import _run_single_traversal
from tools.line_linter import _parse_threshold_map
from tools.rust_coverage import _prepend_search_path
from tools.rust_coverage_lcov import _normalize_sf_path
from tools.sync_cli_docs import _check_cli_options_parity, _check_config_docs_parity
from tools.sync_pre_commit_deps import (
    _find_hook_dep_mismatches,
    _find_mismatches,
    _repo_pkg_name,
)
from tools.sync_pre_commit_rewriters import _rewrite_rev_line

REPO_ROOT = Path(__file__).resolve().parents[3]


def _drop_dir_from_sys_path(monkeypatch: pytest.MonkeyPatch, target_dir: Path) -> None:
    resolved = target_dir.resolve()
    monkeypatch.setattr(
        sys,
        "path",
        [p for p in sys.path if Path(p).resolve() != resolved],
    )


def test_benchmark_tools_missing_branches(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cover classifier subprocess args, custom/fallback targets, baseline mismatch, and runner fallback."""
    args = argparse.Namespace(
        runs=1,
        warmup=0,
        show_tags=False,
        tag=None,
        classifier="identify,mimetypes",
    )
    cmd = _build_subprocess_cmd(tmp_path, "rust", "traversal", args)
    assert cmd[-2:] == ["--classifier", "identify,mimetypes"]
    with pytest.raises(RuntimeError, match="Process-local custom classifiers"):
        _resolve_compare_rust_target(("my_custom",))

    assert _resolve_compare_rust_target(("filetype",)) == (
        "auto",
        "fallback",
        "rust (fallback)",
    )
    assert "delegates to pure-Python" in capsys.readouterr().err
    with patch(
        "tools.benchmark_backends.is_native_rust_find_available",
        return_value=False,
    ):
        assert _resolve_compare_rust_target(("identify",)) == (
            "auto",
            "fallback",
            "rust (fallback)",
        )

    assert "is not available" in capsys.readouterr().err
    baseline_no_cls = tmp_path / "base_default.json"
    baseline_no_cls.write_text(json.dumps({"metrics": []}), encoding="utf-8")
    assert benchmark_models.load_baseline_classifiers(baseline_no_cls) == ("identify",)
    assert (
        _load_comparisons(
            baseline_no_cls,
            [],
            threshold_pct=10.0,
            current_classifiers=("mimetypes",),
        )
        is None
    )
    assert "does not match current chain" in capsys.readouterr().err
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    with patch(
        "tools.benchmark_runner.resolve_find_files_backend",
        return_value=("rust", lambda _cfg: []),
    ):
        metric_rust = _run_single_traversal(
            tmp_path,
            "small",
            backend="rust",
            classifiers=("filetype",),
        )
        metric_auto = _run_single_traversal(
            tmp_path,
            "small",
            backend="auto",
            classifiers=("filetype",),
        )

    assert metric_rust.backend == "rust (fallback)"
    assert metric_auto.backend == "python"


def test_codecov_and_line_linter_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover YAML merge key, line_linter src sys.path shim, non-dict overrides, and dir globs."""
    merged = codecov_yaml_updater.safe_load_unique(
        "base: &b\n  a: 1\nchild:\n  <<: *b\n  c: 2\n",
    )
    assert isinstance(merged, dict)
    assert merged["child"] == {"a": 1, "c": 2}
    assert _parse_threshold_map("not-a-dict") == {}
    assert _parse_threshold_map({"python": {"warning": "bad", "error": 100}}) == {}
    (tmp_path / "dir.py").mkdir()
    (tmp_path / "real.py").write_text("x = 1\n", encoding="utf-8")
    cfg = line_linter.LinterConfig(include=("*.py",), exclude=(), overrides={})
    assert line_linter.discover_files(tmp_path, cfg) == [tmp_path / "real.py"]
    _drop_dir_from_sys_path(monkeypatch, REPO_ROOT / "src")
    ns = runpy.run_path(
        str(REPO_ROOT / "tools" / "line_linter.py"),
        run_name="_ll_shim",
    )
    assert "discover_files" in ns


def test_rust_coverage_and_lcov_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover rust_coverage standalone import shim, malformed env lines, path dedup, and OS branches."""
    _drop_dir_from_sys_path(monkeypatch, REPO_ROOT)
    monkeypatch.delitem(sys.modules, "tools", raising=False)
    monkeypatch.delitem(sys.modules, "tools.quality_steps", raising=False)
    monkeypatch.delitem(sys.modules, "tools.rust_coverage_lcov", raising=False)
    ns = runpy.run_path(
        str(REPO_ROOT / "tools" / "rust_coverage.py"),
        run_name="_rc_shim",
    )
    assert "build_base_env" in ns
    assert rust_coverage.parse_llvm_cov_env(
        "export NO_EQUALS\nset ALSO_NO_EQUALS\nKEY=VAL\n",
    ) == {
        "KEY": "VAL",
    }
    env: dict[str, str] = {"PATH": "/a"}
    _prepend_search_path(env, "PATH", "")
    assert env["PATH"] == "/a"
    _prepend_search_path(env, "PATH", "/a")
    assert env["PATH"] == "/a"
    with (
        patch("tools.rust_coverage.sysconfig.get_config_var", return_value="/fake/lib"),
        patch(
            "tools.rust_coverage.prepare_step_execution",
            side_effect=lambda cmd, **kw: (list(cmd), kw.get("base_env")),
        ),
    ):
        for plat, var_name in (
            ("win32", "PATH"),
            ("darwin", "DYLD_FALLBACK_LIBRARY_PATH"),
            ("linux", "LD_LIBRARY_PATH"),
        ):
            monkeypatch.setattr(sys, "platform", plat)
            built = rust_coverage.build_base_env(raw_env={})
            assert var_name in built

    assert _normalize_sf_path("/abs/findfmt_rs/src/lib.rs", repo_root=None) == "findfmt_rs/src/lib.rs"
    prefix = tmp_path.resolve().as_posix().rstrip("/")
    assert _normalize_sf_path(f"{prefix}/custom/mod.rs", repo_root=tmp_path) == "custom/mod.rs"


def test_sync_cli_docs_codecov_and_pre_commit_edges(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover sync_cli_docs error paths, sync_codecov_components & sync_pre_commit_deps shims/edges."""
    (tmp_path / "pyproject.toml").write_text(
        '[project.scripts]\nfindfmt = "a:b"\nfindfiles = "a:c"\n',
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "## 4. CLI Options\n--bogus-flag\n## 5. Next\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "source" / "cli").mkdir(parents=True)
    (tmp_path / "docs" / "source" / "cli" / "index.md").write_text(
        "empty\n",
        encoding="utf-8",
    )
    with patch("tools.sync_cli_docs.get_help_all", return_value="--bogus-help\n"):
        opt_errors = _check_cli_options_parity(tmp_path, {"hidden": {"--hidden"}})

    assert any("missing registered CLI options" in e for e in opt_errors)
    assert any("names unregistered flags" in e for e in opt_errors)
    assert any("missing wrapper commands" in e for e in opt_errors)
    with (
        patch(
            "tools.sync_cli_docs.extract_documented_config_table",
            return_value={"hidden": "`--ghost`"},
        ),
        patch("tools.sync_cli_docs.get_canonical_config_keys", return_value={"hidden"}),
        patch(
            "tools.sync_cli_docs.get_all_accepted_config_keys",
            return_value={"hidden"},
        ),
    ):
        cfg_errors = _check_config_docs_parity(tmp_path, {"hidden": {"--hidden"}})

    assert any("unknown CLI flags ['--ghost']" in e for e in cfg_errors)
    _drop_dir_from_sys_path(monkeypatch, REPO_ROOT)
    monkeypatch.delitem(sys.modules, "tools", raising=False)
    monkeypatch.delitem(sys.modules, "tools.codecov_component_rules", raising=False)
    monkeypatch.delitem(sys.modules, "tools.codecov_yaml_updater", raising=False)
    assert "sync_codecov_components" in runpy.run_path(
        str(REPO_ROOT / "tools" / "sync_codecov_components.py"),
        run_name="_scc_shim",
    )
    gh_dir = tmp_path / ".github"
    gh_dir.mkdir()
    codecov_yaml = "component_management:\n  individual_components: []\n"
    (gh_dir / "codecov.yml").write_text(codecov_yaml, encoding="utf-8")
    with (
        patch(
            "tools.sync_codecov_components.build_expected_components",
            return_value=([], []),
        ),
        patch(
            "tools.sync_codecov_components.update_individual_components_yaml",
            side_effect=lambda raw, *_a: raw,
        ),
        patch(
            "tools.sync_codecov_components.audit_codecov_components",
            return_value=["still broken"],
        ),
    ):
        assert sync_codecov_components.sync_codecov_components(tmp_path, write=True) == 1

    _drop_dir_from_sys_path(monkeypatch, REPO_ROOT)
    monkeypatch.delitem(sys.modules, "tools", raising=False)
    monkeypatch.delitem(sys.modules, "tools.sync_pre_commit_rewriters", raising=False)
    assert "sync_deps" in runpy.run_path(
        str(REPO_ROOT / "tools" / "sync_pre_commit_deps.py"),
        run_name="_spcd_shim",
    )
    assert _repo_pkg_name("https://github.com/pre-commit/pre-commit") == "pre-commit"
    malformed_hooks = [
        "not-a-dict",
        {"id": "h1", "additional_dependencies": "bad"},
        {"id": "h2", "additional_dependencies": [123, "no-eq"]},
    ]
    assert (
        _find_hook_dep_mismatches(
            "https://example.com/r",
            malformed_hooks,
            {"pkg": "1.0"},
        )
        == []
    )
    assert _find_mismatches({"repos": ["not-a-dict"]}, {}) == []
    assert _rewrite_rev_line("  id: ruff\n", "r", {"r": "v1"}) is None
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "ruff"\nversion = "0.9.0"\n',
        encoding="utf-8",
    )
    (tmp_path / ".pre-commit-config.yaml").write_text(
        "repos:\n  - repo: https://github.com/astral-sh/ruff-pre-commit\n    rev: v0.8.0\n",
        encoding="utf-8",
    )
    with (
        patch(
            "tools.sync_pre_commit_deps._load_pre_commit_mapping",
            side_effect=[
                {
                    "repos": [
                        {
                            "repo": "https://github.com/astral-sh/ruff-pre-commit",
                            "rev": "v0.8.0",
                        },
                    ],
                },
                None,
            ],
        ),
        patch("tools.sync_pre_commit_deps._apply_rev_updates"),
    ):
        assert sync_pre_commit_deps.sync_deps(tmp_path, write=True) == 1
