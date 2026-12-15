"""Edge-case unit tests for Tier 4 hooks, header retry/replacement, and native delegation (#112)."""

from __future__ import annotations

import importlib
import mimetypes
import os
import stat
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

import findfmt
from findfmt import (
    ClassificationOutcome,
    ClassifierContext,
    TraversalConfig,
    UnsupportedClassifierError,
    _fallback,
    clear_classifiers,
    core,
    register_classifier,
)
from findfmt.classifiers.protocol import mime_tags_for_type

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _isolated_registry() -> object:
    """Keep Tier 4 custom classifier registry isolated across tests."""
    clear_classifiers()
    yield
    clear_classifiers()


def test_mime_tag_lowercasing_and_exception_sanitization(tmp_path: Path) -> None:
    """Verify mixed-case MIME tags normalize to lowercase and diagnostics sanitize names."""
    assert mime_tags_for_type(None) == set()
    assert mime_tags_for_type("   ") == set()
    assert mime_tags_for_type("Text/X-Mixed") == {"mime:text/x-mixed", "text"}
    mimetypes.add_type("Text/X-Upper112", ".upper112")
    sample = tmp_path / "doc.upper112"
    sample.write_text("hi\n", encoding="utf-8")
    cfg = TraversalConfig(
        root_paths=(tmp_path,),
        include_tags=frozenset({"mime:text/x-upper112", "text"}),
        all_tags=True,
        classifiers=("mimetypes",),
    )
    py_items = list(_fallback.find_files(cfg))
    core_items = list(core.find_files(cfg))
    assert len(py_items) == 1
    assert py_items[0].mime_type == "Text/X-Upper112"
    assert {"mime:text/x-upper112", "text"} <= set(py_items[0].tags)
    assert core_items == py_items
    err = UnsupportedClassifierError("bad\nname", "identify, plug\nin")
    assert "\n" not in err.classifier
    assert "\n" not in err.valid_classifiers
    assert "\n" not in str(err)


def test_header_probe_transient_failure_retry_and_atomic_replacement(
    tmp_path: Path,
) -> None:
    """Verify failed `read_header` probes stay retryable and atomic replacements refresh stat."""
    script = tmp_path / "retry_runner"
    script.write_text("#!/usr/bin/env python3\nprint('recovered')\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    real_open = os.open
    calls = 0

    def _flaky_open(path: Path | str, flags: int, mode: int = 0o777) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise PermissionError

        return real_open(path, flags, mode)

    def _probe_once(ctx: ClassifierContext) -> ClassificationOutcome | None:
        assert ctx.read_header(4) == b""
        return None

    with patch("os.open", side_effect=_flaky_open):
        recovered = _fallback.classify_file(
            script,
            classifiers=("identify",),
            custom_classifier=_probe_once,
        )

    assert calls == 2
    assert recovered.shebang == "#!/usr/bin/env python3"
    assert "python" in recovered.tags
    # Atomic file replacement between small custom probe and downstream identify read
    replaced = tmp_path / "swapped_script"
    replaced.write_text("#!/bin/sh\necho first\n", encoding="utf-8")
    replaced.chmod(replaced.stat().st_mode | stat.S_IXUSR)
    staging = tmp_path / "staging_replacement"
    staging.write_text(
        "#!/usr/bin/env python3\nprint('second file with longer payload')\n",
        encoding="utf-8",
    )
    staging.chmod(staging.stat().st_mode | stat.S_IXUSR)
    new_size = staging.stat().st_size

    def _replace_after_tiny_read(
        ctx: ClassifierContext,
    ) -> ClassificationOutcome | None:
        assert ctx.read_header(2) == b"#!"
        staging.replace(replaced)
        return None

    refreshed = _fallback.classify_file(
        replaced,
        classifiers=("identify",),
        custom_classifier=_replace_after_tiny_read,
    )
    assert refreshed.shebang == "#!/usr/bin/env python3"
    assert "python" in refreshed.tags
    assert refreshed.size_bytes == new_size


def test_symlink_alias_prune_memo_and_direct_rust_walker_delegation(
    tmp_path: Path,
) -> None:
    """Verify `--prune` path-scopes memo keys for custom hooks and `_rust_ext.find_files` delegates."""
    real_dir = tmp_path / "shared_target"
    real_dir.mkdir()
    (real_dir / "item.dat").write_text("x\n", encoding="utf-8")
    scan_root = tmp_path / "scan"
    scan_root.mkdir()
    alias_a = scan_root / "a_skip"
    alias_b = scan_root / "b_keep"
    try:
        alias_a.symlink_to(real_dir, target_is_directory=True)
        alias_b.symlink_to(real_dir, target_is_directory=True)
    except OSError:
        pytest.skip("Filesystem/OS privilege does not allow directory symlinks")

    cfg_prune = TraversalConfig(
        root_paths=(scan_root,),
        follow_symlinks=True,
        dirs_only=True,
        prune_empty=True,
        include_tags=frozenset({"alias-hit"}),
        custom_classifier=lambda ctx: (
            ClassificationOutcome(matched=True, tags=frozenset({"alias-hit"}))
            if "b_keep" in ctx.path.parts
            else None
        ),
    )
    kept_dirs = [f.path.name for f in _fallback.find_files(cfg_prune)]
    assert kept_dirs == ["b_keep"]
    if findfmt.is_rust_extension_loaded():
        rust_ext = importlib.import_module("findfmt._rust_ext")
        seen_errs: list[OSError] = []
        assert [f.path.name for f in rust_ext.find_files(cfg_prune, on_error=seen_errs.append)] == ["b_keep"]
        assert seen_errs == []
        register_classifier(
            "named_alias_hook",
            lambda ctx: (
                ClassificationOutcome(matched=True, tags=frozenset({"alias-hit"}))
                if "b_keep" in ctx.path.parts
                else None
            ),
        )
        cfg_named = TraversalConfig(
            root_paths=(scan_root,),
            follow_symlinks=True,
            dirs_only=True,
            prune_empty=True,
            include_tags=frozenset({"alias-hit"}),
            classifiers=("named_alias_hook",),
        )
        assert [f.path.name for f in rust_ext.find_files(cfg_named)] == ["b_keep"]
