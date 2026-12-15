"""Combined end-to-end verification suite for Epic #781 guarantees.

Exercises hybrid architecture, CLI correctness, backend parity, and performance
invariants delivered across #782, #783, #784, #898-#900, #903-#904, and #910-#912:
- PEP 562 lazy package exports avoiding eager heavy dependency imports (#910).
- Non-executable shebang script discovery under ``--tag <interpreter>`` (#900).
- Linear-time ``.dockerignore`` NFA, ``--dirs-only --prune --match-dirs``, and
  online ``--from-file`` Rust-vs-Python parity (#903, #904, #911).
- Streaming ``json``/``yaml`` formatters, XML 1.0 ``--literal`` control stripping,
  commented ``--generate-config`` defaults, and ``-h`` error-boundary handling
  (#898, #899, #912).
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.formatters import JsonFormatter, XmlFormatter, YamlFormatter
from findfmt.models import FileInfo, TraversalConfig
from tests.test_parity_assertions import assert_traversal_parity

if TYPE_CHECKING:
    import pytest


def _build_epic_781_workspace(tmp_path: Path) -> Path:
    """Create a repository exercising Epic #781 parity and optimization invariants."""
    workspace = tmp_path / "workspace"
    (workspace / ".git").mkdir(parents=True)
    for rel_dir in ("scripts", "build", "a/other/a/b", "empty_dir"):
        (workspace / rel_dir).mkdir(parents=True)

    (workspace / ".gitignore").write_text(
        "*.pyc\nbuild/*\n!build/keep.py\n",
        encoding="utf-8",
    )
    (workspace / ".dockerignore").write_text("**/a/b/**\n", encoding="utf-8")
    # Non-executable (0o644) extensionless shebang script (#900)
    script = workspace / "scripts" / "runner"
    script.write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
    script.chmod(0o644)
    (workspace / "build" / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (workspace / "build" / "drop.pyc").write_bytes(b"\x00\x01\x02")
    (workspace / "a" / "other" / "a" / "b" / "dropped.py").write_text(
        "y = 2\n",
        encoding="utf-8",
    )
    (workspace / "a" / "other" / "keep.txt").write_text("hello\n", encoding="utf-8")
    return workspace


def test_epic_781_lazy_package_import_hygiene() -> None:
    """Verify importing findfmt stays lazy and avoids eager heavy dependencies (#910)."""
    probe = (
        "import json, sys, findfmt; "
        "heavy = ('rich', 'yaml', 'identify', 'pathspec', 'typer', 'findfmt._fallback'); "
        "loaded = [name for name in heavy if name in sys.modules]; "
        "ver = findfmt.__version__; "
        "print(json.dumps({'loaded': loaded, 'has_ver': bool(ver)}))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout)
    assert payload["loaded"] == []
    assert payload["has_ver"] is True


def test_epic_781_combined_parity_streaming_and_cli_contracts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify combined Rust/Python parity, streaming formatters, and CLI boundaries (#781)."""
    workspace = _build_epic_781_workspace(tmp_path)
    # 1. Non-executable shebang + --tag python + --prune + .gitignore + .dockerignore NFA (#900, #903, #911)
    tag_cfg = TraversalConfig(
        root_paths=(workspace,),
        include_tags=frozenset({"python"}),
        respect_gitignore=True,
        ignore_types=("docker",),
        prune_empty=True,
    )
    matched = assert_traversal_parity(tag_cfg, monkeypatch)
    assert {item.relative_path.as_posix() for item in matched} == {
        "build/keep.py",
        "scripts/runner",
    }
    # 2. --dirs-only --prune --match-dirs inherited-match parity (#903)
    dir_cfg = TraversalConfig(
        root_paths=(workspace,),
        dirs_only=True,
        prune_empty=True,
        match_dirs=True,
        include_patterns=("a/*",),
    )
    matched_dirs = assert_traversal_parity(dir_cfg, monkeypatch)
    assert "a/other" in {item.relative_path.as_posix() for item in matched_dirs}
    # 3. Online --from-file Rust-vs-Python parity (#904, #912)
    listing = tmp_path / "paths.txt"
    listing.write_text("scripts/runner\nbuild/keep.py\n", encoding="utf-8")
    from_file_cfg = TraversalConfig(root_paths=(workspace,), from_file=str(listing))
    from_file_items = assert_traversal_parity(from_file_cfg, monkeypatch)
    assert [item.relative_path.as_posix() for item in from_file_items] == [
        "build/keep.py",
        "scripts/runner",
    ]
    # 4. Streaming JSON/YAML parity + XML 1.0 --literal control stripping (#899, #912)
    for formatter in (JsonFormatter(), YamlFormatter()):
        stream_buf = io.StringIO()
        formatter.stream(iter(matched), stream_buf)
        assert stream_buf.getvalue() == formatter.format(matched)

    ctrl_item = FileInfo(
        path=Path("bad\x07name.py"),
        relative_path=Path("bad\x07name.py"),
    )
    xml_out = XmlFormatter(literal=True).format([ctrl_item])
    assert "\x07" not in xml_out
    # 5. CLI --generate-config comments out defaults and -h surfaces config errors (#898)
    runner = CliRunner()
    gen_res = runner.invoke(app, ["--generate-config"], env={})
    assert gen_res.exit_code == 0
    assert "# hidden = false" in gen_res.stdout
    broken_cfg = tmp_path / "broken.toml"
    broken_cfg.write_text("[tool.findfmt\n", encoding="utf-8")
    err_res = runner.invoke(
        app,
        ["-h", "--config", str(broken_cfg), str(workspace)],
        env={},
    )
    assert err_res.exit_code == 2
