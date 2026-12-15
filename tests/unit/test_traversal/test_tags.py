"""Unit tests for tag skipping and candidate file filtering."""

from __future__ import annotations

from identify.interpreters import INTERPRETERS

from findfmt.models import TraversalConfig
from findfmt.traversal.tags import INTERPRETER_TAGS, can_skip_file_by_tags


def test_interpreter_tags_synced_with_identify() -> None:
    """Verify INTERPRETER_TAGS is derived directly from `identify.interpreters.INTERPRETERS`."""
    expected = frozenset(tag for tags in INTERPRETERS.values() for tag in tags)
    assert expected == INTERPRETER_TAGS
    assert {"bash", "python", "python3", "shell"}.issubset(INTERPRETER_TAGS)


def test_can_skip_file_by_tags() -> None:
    """Verify early candidate file rejection based on file tags and interpreter tags."""
    # No filters
    assert not can_skip_file_by_tags("file.txt", TraversalConfig())
    # Exclude tags matched vs not matched
    cfg_ex = TraversalConfig(exclude_tags=frozenset({"python"}))
    assert can_skip_file_by_tags("script.py", cfg_ex) is True
    assert can_skip_file_by_tags("readme.md", cfg_ex) is False
    # Generic tags bypass skipping
    cfg_gen = TraversalConfig(include_tags=frozenset({"file"}))
    assert not can_skip_file_by_tags("anything.bin", cfg_gen)
    # Include tag matches filename tag
    cfg_py = TraversalConfig(include_tags=frozenset({"python"}))
    assert not can_skip_file_by_tags("module.py", cfg_py)
    # Non-interpreter tag skips photo.jpg early
    cfg_c = TraversalConfig(include_tags=frozenset({"c"}))
    assert can_skip_file_by_tags("photo.jpg", cfg_c) is True
    # Interpreter tag does not skip early even when is_executable=False (shebangs run on all regular files)
    assert not can_skip_file_by_tags("photo.jpg", cfg_py, is_executable=False)
    # Include tag matches MIME type
    cfg_mime = TraversalConfig(include_tags=frozenset({"image"}))
    assert not can_skip_file_by_tags("photo.jpg", cfg_mime)
    cfg_full_mime = TraversalConfig(include_tags=frozenset({"mime:image/jpeg"}))
    assert not can_skip_file_by_tags("photo.jpg", cfg_full_mime)
    # Interpreter tags never skip extensionless scripts regardless of is_executable hint (#900)
    cfg_sh = TraversalConfig(include_tags=frozenset({"bash"}))
    assert not can_skip_file_by_tags("tool", cfg_sh, is_executable=True)
    assert not can_skip_file_by_tags("tool", cfg_sh, is_executable=None)
    assert not can_skip_file_by_tags("tool", cfg_sh, is_executable=False)
    # all_tags mode: non-interpreter missing tag skips; possible interpreter tag defers to classification
    cfg_all_miss = TraversalConfig(
        include_tags=frozenset({"python", "c"}),
        all_tags=True,
    )
    assert can_skip_file_by_tags("test.py", cfg_all_miss) is True
    assert not can_skip_file_by_tags(
        "test.py",
        TraversalConfig(include_tags=frozenset({"python", "ruby"}), all_tags=True),
        is_executable=False,
    )
    cfg_all_match = TraversalConfig(include_tags=frozenset({"python"}), all_tags=True)
    assert not can_skip_file_by_tags("test.py", cfg_all_match)
