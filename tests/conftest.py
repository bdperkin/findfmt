"""Shared fixtures and test configuration for findfmt tests."""

from __future__ import annotations

import contextlib
import gettext
import os
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import findfmt.i18n

if TYPE_CHECKING:
    from collections.abc import Generator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.hatch_build import compile_po_to_mo  # noqa: E402 - import after sys.path setup


@pytest.fixture(scope="session", autouse=True)
def compile_locale_catalogs_for_tests(
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[Path, None, None]:
    """Compile starter locale .po catalogs into an isolated temporary directory for tests."""
    locale_root = PROJECT_ROOT / "src" / "findfmt" / "locale"
    for stale_mo in locale_root.glob("*/LC_MESSAGES/*.mo"):
        with contextlib.suppress(OSError):
            stale_mo.unlink()

    tmp_locale_dir = tmp_path_factory.mktemp("locale")
    for po_file in locale_root.glob("*/LC_MESSAGES/*.po"):
        rel_po = po_file.relative_to(locale_root)
        mo_file = (tmp_locale_dir / rel_po).with_suffix(".mo")
        mo_file.parent.mkdir(parents=True, exist_ok=True)
        compile_po_to_mo(po_file, mo_file)

    original_locale_dir = findfmt.i18n.DEFAULT_LOCALE_DIR
    original_bound_dir = gettext.bindtextdomain(findfmt.i18n.DEFAULT_DOMAIN)
    findfmt.i18n.DEFAULT_LOCALE_DIR = tmp_locale_dir
    gettext.bindtextdomain(findfmt.i18n.DEFAULT_DOMAIN, str(tmp_locale_dir))
    findfmt.i18n.reset_locale()
    try:
        yield tmp_locale_dir
    finally:
        findfmt.i18n.DEFAULT_LOCALE_DIR = original_locale_dir
        gettext.bindtextdomain(findfmt.i18n.DEFAULT_DOMAIN, original_bound_dir)
        findfmt.i18n.reset_locale()


@pytest.fixture(autouse=True)
def isolate_git_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate test execution from developer's global and user git configuration and ignores."""
    real_home = Path.home()
    for env_var, subdir in (("RUSTUP_HOME", ".rustup"), ("CARGO_HOME", ".cargo")):
        candidate = real_home / subdir
        if env_var not in os.environ and candidate.is_dir():
            monkeypatch.setenv(env_var, str(candidate))

    for git_repo_var in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
    ):
        monkeypatch.delenv(git_repo_var, raising=False)

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """Create a populated mock repository with gitignore, scripts, and various file types."""
    repo = tmp_path / "mock_repo"
    repo.mkdir()

    # Git directory structure
    git_dir = repo / ".git" / "info"
    git_dir.mkdir(parents=True)
    (git_dir / "exclude").write_text("*.gitexcluded\n", encoding="utf-8")

    # .gitignore
    (repo / ".gitignore").write_text(
        "# Ignored paths\nbuild/\n*.log\nnode_modules/\n",
        encoding="utf-8",
    )

    # Source files
    src_dir = repo / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (src_dir / "config.json").write_text('{"key": "value"}\n', encoding="utf-8")

    # Nested directory with local gitignore
    nested = src_dir / "nested"
    nested.mkdir()
    (nested / ".gitignore").write_text("*.nestedignore\n", encoding="utf-8")
    (nested / "nested.py").write_text("def run(): pass\n", encoding="utf-8")
    (nested / "ignored.nestedignore").write_text("skip me\n", encoding="utf-8")

    # Ignored directory and files
    build_dir = repo / "build"
    build_dir.mkdir()
    (build_dir / "output.bin").write_bytes(b"\x00\x01\x02\x03")
    (repo / "debug.log").write_text("log data\n", encoding="utf-8")
    (repo / "test.gitexcluded").write_text("git exclude test\n", encoding="utf-8")

    # Executable shell script with shebang
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir()
    sh_file = scripts_dir / "runner.sh"
    sh_file.write_text("#!/bin/bash\necho 'running'\n", encoding="utf-8")
    current_mode = sh_file.stat().st_mode
    sh_file.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    # Python script with shebang and no extension
    cli_tool = scripts_dir / "mytool"
    cli_tool.write_text("#!/usr/bin/env python3\nimport sys\n", encoding="utf-8")
    cli_mode = cli_tool.stat().st_mode
    cli_tool.chmod(cli_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    # Hidden directory and file
    hidden_dir = repo / ".config"
    hidden_dir.mkdir()
    (hidden_dir / "settings.yaml").write_text("debug: true\n", encoding="utf-8")

    # Plain text readme
    (repo / "README.md").write_text("# Readme\n", encoding="utf-8")

    return repo


@pytest.fixture
def non_utf8_tree(tmp_path: Path) -> Path:
    """Create a temporary directory tree containing a non-UTF-8 filename."""
    if sys.platform in ("win32", "darwin"):
        pytest.skip("Filesystem rejects invalid UTF-8 names on this platform")

    bad_name = os.fsdecode(b"bad\xff.txt")
    target = tmp_path / bad_name
    try:
        target.write_bytes(b"non-utf8 content\n")
    except OSError as exc:
        pytest.skip(f"Filesystem does not support non-UTF-8 filenames: {exc}")

    return tmp_path
