"""Cross-backend Rust vs. Python parity tests for shebang interpreter tag prefiltering (#900)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from identify.interpreters import INTERPRETERS

from findfmt import core
from findfmt.models import TraversalConfig
from tests.test_parity_assertions import assert_traversal_parity

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_parity_non_executable_shebang_scripts_with_tag_shebang_and_prune(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify extensionless #! scripts match classify_file under --tag, --shebang, and --prune."""
    scripts_dir = tmp_path / "scripts"
    empty_match_dir = tmp_path / "plain_only"
    scripts_dir.mkdir()
    empty_match_dir.mkdir()
    non_exec_script = scripts_dir / "myscript"
    non_exec_script.write_text(
        "#!/usr/bin/env python3\nprint('ok')\n",
        encoding="utf-8",
    )
    exec_script = scripts_dir / "execscript"
    exec_script.write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
    (empty_match_dir / "notes").write_text(
        "plain text without shebang\n",
        encoding="utf-8",
    )
    if os.name == "posix":
        non_exec_script.chmod(0o644)
        exec_script.chmod(0o755)
    # classify_file must agree with find_files(include_tags={"python"})
    classified = core.classify_file(non_exec_script, root_path=tmp_path)
    assert "python" in classified.tags
    assert "python3" in classified.tags
    tag_only_items = assert_traversal_parity(
        TraversalConfig(root_paths=(tmp_path,), include_tags=frozenset({"python"})),
        monkeypatch,
    )
    assert {item.relative_path.as_posix() for item in tag_only_items} == {
        "scripts/execscript",
        "scripts/myscript",
    }
    tag_and_shebang_items = assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"python"}),
            shebang_filter="python3",
        ),
        monkeypatch,
    )
    assert {item.relative_path.as_posix() for item in tag_and_shebang_items} == {
        "scripts/execscript",
        "scripts/myscript",
    }
    non_exec_all_tags = assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"python", "non-executable"}),
            all_tags=True,
        ),
        monkeypatch,
    )
    if os.name == "posix":
        assert {item.relative_path.as_posix() for item in non_exec_all_tags} == {
            "scripts/myscript",
        }

    pruned_dirs = assert_traversal_parity(
        TraversalConfig(
            root_paths=(tmp_path,),
            include_tags=frozenset({"python"}),
            dirs_only=True,
            prune_empty=True,
        ),
        monkeypatch,
    )
    assert {item.relative_path.as_posix() for item in pruned_dirs} == {"scripts"}


def test_parity_all_identify_interpreter_tags_discovered_on_non_executable_scripts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Rust and Python interpreter tag sets match `identify.interpreters.INTERPRETERS`."""
    expected_by_tag: dict[str, set[str]] = {}
    for idx, (interpreter, interp_tags) in enumerate(sorted(INTERPRETERS.items())):
        filename = f"script_{idx:02d}"
        script_path = tmp_path / filename
        script_path.write_text(f"#!/usr/bin/env {interpreter}\n", encoding="utf-8")
        if os.name == "posix":
            script_path.chmod(0o644)

        for tag in interp_tags:
            expected_by_tag.setdefault(tag, set()).add(filename)

    for tag, expected_names in sorted(expected_by_tag.items()):
        items = assert_traversal_parity(
            TraversalConfig(root_paths=(tmp_path,), include_tags=frozenset({tag})),
            monkeypatch,
        )
        assert {item.relative_path.as_posix() for item in items} == expected_names
