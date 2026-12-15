"""Regression tests for lazy imports, --version fast-path, and single-parse TOML (#910)."""

from __future__ import annotations

import importlib
import io
import json
import subprocess
import sys
import tomllib
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import findfmt
from findfmt import classifiers, core, formatters, parsers, traversal
from findfmt.cli import diagnostics, file_config
from findfmt.cli._entrypoints_argv import _is_strict_plain_version_argv
from findfmt.cli.entrypoints import main_findfmt0
from findfmt.cli.pager import _is_plain_version_request
from findfmt.cli.terminal import PagerController

if TYPE_CHECKING:
    from pathlib import Path

_CLI_MAIN = importlib.import_module("findfmt.cli.main")


def _run_python_probe(code: str) -> dict[str, object]:
    """Execute a clean Python subprocess probe returning JSON stdout."""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
    )
    return dict(json.loads(proc.stdout))


def test_import_findfmt_stays_lazy_in_clean_subprocess() -> None:
    """Importing top-level findfmt must not eagerly load heavy dependencies or backends."""
    result = _run_python_probe(
        "import json, sys, findfmt; "
        "forbidden = ["
        "'importlib.metadata', 'identify', 'pathspec', 'yaml', 'rich', 'typer', "
        "'findfmt._fallback', 'findfmt._rust_ext', 'findfmt.core', 'findfmt.formatters.structured'"
        "]; "
        "loaded = [m for m in forbidden if m in sys.modules]; "
        "print(json.dumps({'loaded': loaded, 'fallback': findfmt._FALLBACK_VERSION}))",
    )
    assert result["loaded"] == []
    assert isinstance(result["fallback"], str)


def test_import_cli_main_defers_rich_yaml_runner_and_core() -> None:
    """Importing findfmt.cli.main must defer Rich, PyYAML, runner, visual formatters, and core."""
    result = _run_python_probe(
        "import json, sys, typer\n"
        "before = set(sys.modules)\n"
        "import findfmt.cli.main\n"
        "forbidden = [\n"
        "    'rich.console', 'rich.table', 'yaml', 'identify', 'pathspec',\n"
        "    'findfmt._fallback', 'findfmt._rust_ext', 'findfmt.core',\n"
        "    'findfmt.cli.runner', 'findfmt.cli.file_config', 'findfmt.formatters.visual',\n"
        "]\n"
        "loaded = [m for m in forbidden if m in sys.modules and m not in before]\n"
        "print(json.dumps({'loaded': loaded}))\n",
    )
    assert result["loaded"] == []


def test_plain_version_subprocess_skips_typer_rich_and_config() -> None:
    """Running python -m findfmt --version or findfmt0 --version skips typer, rich, and file_config."""
    result = _run_python_probe(
        "import contextlib, io, json, sys\n"
        "from findfmt.cli.entrypoints import main_findfmt0\n"
        "buf = io.StringIO()\n"
        "with contextlib.redirect_stdout(buf):\n"
        "    rc = main_findfmt0(['--version'])\n"
        "forbidden = [\n"
        "    'typer', 'rich', 'tomllib', 'findfmt.i18n', 'findfmt.cli.file_config', 'findfmt.core',\n"
        "]\n"
        "loaded = [m for m in forbidden if m in sys.modules]\n"
        "print(json.dumps({'rc': rc, 'out': buf.getvalue(), 'loaded': loaded}))\n",
    )
    assert result["rc"] == 0
    assert str(result["out"]).startswith("findfmt ")
    assert result["loaded"] == []


@pytest.mark.parametrize(
    ("module", "valid_attr"),
    [
        (findfmt, "FileInfo"),
        (formatters, "TextFormatter"),
        (traversal, "IgnoreDialect"),
        (classifiers, "ClassifierBackend"),
        (parsers, "ParsedEntry"),
        (_CLI_MAIN, "find_files"),
    ],
)
def test_lazy_barrels_resolve_valid_and_reject_unknown_attrs(
    module: object,
    valid_attr: str,
) -> None:
    """Every PEP 562 lazy module resolves valid exports and raises AttributeError on unknown names."""
    mod_dict = getattr(module, "__dict__", {})
    mod_dict.pop(valid_attr, None)
    resolved = getattr(module, valid_attr)
    assert resolved is not None
    missing_attr = "_nonexistent_lazy_symbol_910"
    with pytest.raises(AttributeError):
        getattr(module, missing_attr)


def test_findfmt_lazy_version_caches_on_first_access() -> None:
    """Accessing findfmt.__version__ lazily resolves get_version() and caches it in module globals."""
    findfmt.__dict__.pop("__version__", None)
    ver = findfmt.__version__
    assert isinstance(ver, str)
    assert ver == findfmt.get_version()
    assert "__version__" in findfmt.__dict__


def test_pager_controller_console_is_lazy_and_rejects_unknown_attrs() -> None:
    """PagerController defers Rich Console creation until .console is accessed."""
    ctrl = PagerController(pager=False, stream=io.StringIO())
    assert "console" not in ctrl.__dict__
    console = ctrl.console
    assert console is ctrl.__dict__["console"]
    explicit_ctrl = PagerController(pager=False, stream=io.StringIO(), console=console)
    assert explicit_ctrl.__dict__["console"] is console
    assert explicit_ctrl.console is console
    # Direct display path configures surrogateescape eagerly without constructing Rich Console
    raw_buf = io.BytesIO()
    strict_wrapper = io.TextIOWrapper(
        raw_buf,
        encoding="utf-8",
        errors="strict",
        newline="\n",
    )
    surrogate_ctrl = PagerController(pager=False, stream=strict_wrapper)
    assert "console" not in surrogate_ctrl.__dict__
    surrogate_ctrl.display("bad\udcff\n")
    assert raw_buf.getvalue() == b"bad\xff\n"
    with pytest.raises(AttributeError):
        _ = ctrl.nonexistent_pager_attr_910


def test_core_get_rust_ext_lazy_sentinel_loads_and_caches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """core._get_rust_ext lazily resolves _RUST_EXT when reset to _UNLOADED."""
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    sentinel = core.__dict__["_UNLOADED"]
    monkeypatch.setattr(core, "_RUST_EXT", sentinel)
    loaded = core.is_rust_extension_loaded()
    assert core.__dict__["_RUST_EXT"] is not sentinel
    assert loaded == (core.__dict__["_RUST_EXT"] is not None)


def test_version_fast_path_predicates_and_cli_behavior(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plain --version skips config loading while --version --verbose/--config preserve full checks."""
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        file_config,
        "_get_standard_user_config_path",
        lambda: tmp_path / "missing_user.toml",
    )
    assert _is_strict_plain_version_argv(["--version"])
    assert _is_strict_plain_version_argv(["-v"])
    assert _is_strict_plain_version_argv(["-V"])
    assert not _is_strict_plain_version_argv([])
    assert not _is_strict_plain_version_argv(["--version", "--verbose"])
    assert not _is_strict_plain_version_argv(["--", "--version"])
    assert _is_plain_version_request(["--version"])
    assert not _is_plain_version_request(["--version", "--verbose"])
    assert not _is_plain_version_request(["--version", "--config", "cfg.toml"])
    assert not _is_plain_version_request(["--version", "--diagnostics"])
    runner = CliRunner()
    with patch("findfmt.cli.file_config.resolve_and_load_config") as mock_load:
        res_plain = runner.invoke(_CLI_MAIN.app, ["--version"])
        assert res_plain.exit_code == 0
        assert res_plain.stdout.startswith("findfmt ")
        mock_load.assert_not_called()

    res_verbose = runner.invoke(_CLI_MAIN.app, ["--version", "--verbose"])
    assert res_verbose.exit_code == 0
    assert "Python:" in res_verbose.stdout
    assert "Backend:" in res_verbose.stdout
    missing_cfg = tmp_path / "does_not_exist.toml"
    res_bad_cfg = runner.invoke(
        _CLI_MAIN.app,
        ["--version", "--config", str(missing_cfg)],
    )
    assert res_bad_cfg.exit_code == 2


def test_wrapper_plain_version_fast_path(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Wrapper commands hit the strict --version fast-path cleanly and handle BrokenPipeError."""
    assert main_findfmt0(["--version"]) == 0
    assert capsys.readouterr().out.startswith("findfmt ")

    class _BrokenPipeStream:
        def write(self, _text: str) -> int:
            raise BrokenPipeError

        def flush(self) -> None:
            return None

    monkeypatch.setattr(sys, "stdout", _BrokenPipeStream())
    with patch("findfmt.cli.signals.handle_broken_pipe") as mock_handle_pipe:
        assert main_findfmt0(["--version"]) == 0
        mock_handle_pipe.assert_called_once()


def test_resolve_and_load_config_parses_pyproject_toml_only_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Discovering and loading [tool.findfmt] from pyproject.toml must invoke tomllib.loads once."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    pyproject = repo / "pyproject.toml"
    pyproject.write_text("[tool.findfmt]\nhidden = true\n", encoding="utf-8")
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    monkeypatch.setattr(
        file_config,
        "_get_standard_user_config_path",
        lambda: tmp_path / "missing_user.toml",
    )
    real_loads = tomllib.loads
    load_count = 0

    def _counting_loads(s: str) -> dict[str, Any]:
        nonlocal load_count
        load_count += 1
        return real_loads(s)

    monkeypatch.setattr(tomllib, "loads", _counting_loads)
    path, defaults = file_config.resolve_and_load_config(cwd=repo)
    assert path == pyproject.resolve()
    assert defaults["hidden"] is True
    assert load_count == 1


def test_diagnostics_lazy_helpers_direct() -> None:
    """Direct calls to diagnostics.version and get_python_version_pair work without eager imports."""
    assert diagnostics.get_python_version_pair() == (
        sys.version_info.major,
        sys.version_info.minor,
    )
    assert isinstance(diagnostics.version("findfmt"), str)
    # Verify structured module still formats YAML lazily
    structured = importlib.import_module("findfmt.formatters.structured")
    assert structured.YamlFormatter().format([]) == "[]\n"


def test_lazy_barrels_expose_all_exports_via_dir() -> None:
    """PEP 562 __dir__ exposes public exports for Sphinx autodoc without eager loading."""
    for mod_name in (
        "findfmt",
        "findfmt.formatters",
        "findfmt.traversal",
        "findfmt.classifiers",
        "findfmt.parsers",
    ):
        mod = importlib.import_module(mod_name)
        names = set(dir(mod))
        assert set(mod.__all__).issubset(
            names,
        ), f"{mod_name} missing __all__ entries in dir()"

    cli_main = importlib.import_module("findfmt.cli.main")
    assert "find_files" in dir(cli_main)
    # Verify dir(findfmt) does not trigger eager imports of heavy runtime modules
    result = _run_python_probe(
        "import json, sys, findfmt\n"
        "names = dir(findfmt)\n"
        "heavy = ('rich', 'typer', 'yaml', 'identify', 'pathspec', 'findfmt.core')\n"
        "loaded = [m for m in heavy if m in sys.modules]\n"
        "print(json.dumps({'has_find_files': 'find_files' in names, 'loaded': loaded}))\n",
    )
    assert result["has_find_files"] is True
    assert result["loaded"] == []
