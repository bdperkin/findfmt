"""End-to-end and branch tests for pluggable IgnoreSource pipeline and engine integration (#444)."""

from __future__ import annotations

import types
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pathspec
import pytest

from findfmt import _fallback, core
from findfmt.exceptions import UnsupportedIgnoreSourceError
from findfmt.ignore_registry import clear_ignore_sources, register_ignore_source
from findfmt.ignore_sources import IgnoreSource, PathSpecMatcher
from findfmt.models import TraversalConfig
from findfmt.traversal import find_files, traverse_directory
from findfmt.traversal.ignore import (
    is_path_ignored,
    load_ancestor_specs,
    load_child_specs,
    load_ignore_file_spec,
    load_source_spec,
    load_spec_file,
    resolve_specs_for_config,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from findfmt.models import FileInfo


@pytest.fixture(autouse=True)
def _isolated_ignore_registry() -> object:
    """Keep custom ignore source registry isolated across tests."""
    clear_ignore_sources()
    yield
    clear_ignore_sources()


class _FakeRustExt(types.ModuleType):
    """Typed synthetic findfmt._rust_ext module for verifying gateway routing."""

    find_files: Callable[..., Iterator[FileInfo]]


class _LineListMatcher:
    """Minimal root-only custom IgnoreMatcher ignoring exact relative filenames or prefixes."""

    def __init__(self, patterns: tuple[str, ...]) -> None:
        self._patterns = patterns

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        _ = is_dir
        decision: bool | None = None
        for pat in self._patterns:
            negated = pat.startswith("!")
            target = pat[1:] if negated else pat
            if rel_path == target or rel_path.endswith(f"/{target}"):
                decision = not negated

        return decision


def _custom_line_loader(spec_file: Path) -> _LineListMatcher | None:
    """Compile a simple line-based custom ignore file into a _LineListMatcher."""
    lines = tuple(
        stripped
        for raw in spec_file.read_text(encoding="utf-8").splitlines()
        if (stripped := raw.strip()) and not stripped.startswith("#")
    )
    return _LineListMatcher(lines) if lines else None


def test_load_spec_file_dialects_and_load_ignore_file_spec_edges(
    tmp_path: Path,
) -> None:
    """Verify non-gitignore dialect loading, unknown dialect handling, and loader edge cases."""
    spec_file = tmp_path / ".customignore"
    spec_file.write_text("# comment\n*.tmp\n", encoding="utf-8")
    # Non-gitignore dialect uses raw line stripping and forwards dialect name to PathSpec.from_lines
    sentinel_spec = pathspec.PathSpec.from_lines("gitignore", ["*.tmp"])
    with patch.object(
        pathspec.PathSpec,
        "from_lines",
        return_value=sentinel_spec,
    ) as from_lines_spy:
        custom_dialect_spec = load_spec_file(spec_file, dialect="custom_dialect")
        assert custom_dialect_spec is sentinel_spec
        from_lines_spy.assert_called_once_with("custom_dialect", ["*.tmp"])
    # Unknown pathspec dialect returns None instead of raising KeyError
    assert load_spec_file(spec_file, dialect="no_such_dialect") is None
    # load_ignore_file_spec: missing file, OSError on is_file, custom loader None vs matcher
    custom_src = IgnoreSource(
        name="custom",
        filename=".customignore",
        dialect="custom",
        nested=False,
        loader=_custom_line_loader,
    )
    assert load_ignore_file_spec(tmp_path / "missing", source=custom_src) is None
    with patch.object(Path, "is_file", side_effect=OSError("stat denied")):
        assert load_ignore_file_spec(spec_file, source=custom_src) is None

    empty_file = tmp_path / "empty.custom"
    empty_file.write_text("# only comments\n", encoding="utf-8")
    assert load_ignore_file_spec(empty_file, source=custom_src) is None
    line_file = tmp_path / "rules.custom"
    line_file.write_text("drop.me\n", encoding="utf-8")
    loaded = load_ignore_file_spec(line_file, source=custom_src)
    assert loaded is not None
    assert loaded.check_path("drop.me", is_dir=False) is True
    # Default dialect path returning None for comment-only file
    dialect_src = IgnoreSource(
        name="dialect_src",
        filename=".dialectignore",
        dialect="gitignore",
    )
    assert load_ignore_file_spec(empty_file, source=dialect_src) is None
    assert load_source_spec(dialect_src, tmp_path) is None


def test_ancestor_and_child_loading_nested_vs_root_only(tmp_path: Path) -> None:
    """Verify nested custom sources load ancestors & children while root-only sources stay at root."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    sub = repo / "pkg" / "sub"
    sub.mkdir(parents=True)
    child = sub / "child"
    child.mkdir()
    # Nested custom source present at repo root and child (absent in pkg and sub)
    (repo / ".lintignore").write_text("*.lint\n", encoding="utf-8")
    (child / ".lintignore").write_text("!keep.lint\n", encoding="utf-8")
    # Root-only custom source present at repo root, sub, and child
    (repo / ".rootonly").write_text("parent_only.txt\n", encoding="utf-8")
    (sub / ".rootonly").write_text("sub_root.txt\n", encoding="utf-8")
    (child / ".rootonly").write_text("child_ignored.txt\n", encoding="utf-8")
    nested_src = IgnoreSource(name="lint", filename=".lintignore", nested=True)
    root_src = IgnoreSource(
        name="rootonly",
        filename=".rootonly",
        dialect="custom",
        nested=False,
        loader=_custom_line_loader,
    )
    assert load_ancestor_specs(sub, sources=()) == ()
    # Root-only source only loads at root (sub), never repo ancestor
    root_only_specs = load_ancestor_specs(sub, sources=(root_src,))
    assert len(root_only_specs) == 1
    assert root_only_specs[0][0] == sub.resolve()
    assert (
        is_path_ignored(
            sub.resolve() / "sub_root.txt",
            is_dir=False,
            specs=root_only_specs,
        )
        is True
    )
    assert (
        is_path_ignored(
            sub.resolve() / "parent_only.txt",
            is_dir=False,
            specs=root_only_specs,
        )
        is False
    )
    # Root-only source missing at root produces empty specs
    empty_root = tmp_path / "no_rootonly"
    empty_root.mkdir()
    assert load_ancestor_specs(empty_root, sources=(root_src,)) == ()
    # Combined nested + root-only ancestor specs
    combined = load_ancestor_specs(sub, sources=(nested_src, root_src))
    assert len(combined) == 2
    # Child descent loads nested source (.lintignore) and skips root-only source (.rootonly)
    child_specs = load_child_specs(child, combined, sources=(nested_src, root_src))
    assert len(child_specs) == 3
    assert is_path_ignored(child.resolve() / "keep.lint", is_dir=False, specs=child_specs) is False
    assert is_path_ignored(child.resolve() / "drop.lint", is_dir=False, specs=child_specs) is True
    assert (
        is_path_ignored(
            child.resolve() / "child_ignored.txt",
            is_dir=False,
            specs=child_specs,
        )
        is False
    )
    # Empty child directory returns active_specs unchanged
    plain_child = sub / "plain"
    plain_child.mkdir()
    assert load_child_specs(plain_child, combined, sources=(nested_src, root_src)) == combined


def load_spec_file_from_lines(lines: list[str]) -> pathspec.PathSpec[Any]:
    """Helper compiling gitignore lines directly into a pathspec.PathSpec."""
    return pathspec.PathSpec.from_lines("gitignore", lines)


def test_per_source_independent_or_negation_semantics(tmp_path: Path) -> None:
    """Verify '!' negations stay scoped within their own IgnoreSource (logical OR across sources)."""
    repo = tmp_path / "repo"
    sub = repo / "sub"
    sub.mkdir(parents=True)
    git_root = PathSpecMatcher(
        spec=load_spec_file_from_lines(["*.log", "!root_keep.tmp"]),
        source_name="gitignore",
    )
    lint_root = PathSpecMatcher(
        spec=load_spec_file_from_lines(["*.tmp", "!secret.log"]),
        source_name="lint",
    )
    lint_sub = PathSpecMatcher(
        spec=load_spec_file_from_lines(["!local_keep.tmp"]),
        source_name="lint",
    )
    specs = ((repo, git_root), (repo, lint_root), (sub, lint_sub))
    # lint's !secret.log must NOT override gitignore's *.log
    assert is_path_ignored(sub / "secret.log", is_dir=False, specs=specs) is True
    # gitignore's !root_keep.tmp must NOT override lint's *.tmp
    assert is_path_ignored(sub / "root_keep.tmp", is_dir=False, specs=specs) is True
    # lint's nested !local_keep.tmp DOES override lint's shallower *.tmp (gitignore doesn't match .tmp)
    assert is_path_ignored(sub / "local_keep.tmp", is_dir=False, specs=specs) is False
    # Unmatched file stays visible
    assert is_path_ignored(sub / "app.py", is_dir=False, specs=specs) is False


def test_pluggable_sources_end_to_end_without_touching_engine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Registering nested and root-only sources works end-to-end across core, fallback, and --prune."""
    register_ignore_source(
        IgnoreSource(name="lint", filename=".lintignore", nested=True),
    )
    register_ignore_source(
        IgnoreSource(
            name="pack",
            filename=".packignore",
            dialect="custom",
            nested=False,
            loader=_custom_line_loader,
        ),
    )
    repo = tmp_path / "project"
    sub = repo / "sub"
    pruned_dir = repo / "only_ignored"
    sub.mkdir(parents=True)
    pruned_dir.mkdir()
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (repo / ".lintignore").write_text("*.lintdrop\n!secret.log\n", encoding="utf-8")
    (sub / ".lintignore").write_text("!keep.lintdrop\n", encoding="utf-8")
    (repo / ".packignore").write_text("pack_root.txt\n", encoding="utf-8")
    # Root-only .packignore in sub MUST be ignored
    (sub / ".packignore").write_text("sub_visible.txt\n", encoding="utf-8")
    extra_ignore = tmp_path / "extra.ignore"
    extra_ignore.write_text("*.extradrop\n", encoding="utf-8")
    for rel in (
        "app.py",
        "secret.log",
        "drop.lintdrop",
        "pack_root.txt",
        "drop.extradrop",
        "sub/module.py",
        "sub/keep.lintdrop",
        "sub/sub_visible.txt",
        "sub/sub_drop.lintdrop",
        "only_ignored/skip.lintdrop",
    ):
        (repo / rel).write_text("data\n", encoding="utf-8")

    cfg = TraversalConfig(
        root_paths=(repo,),
        ignore_types=("lint", "pack"),
        ignore_files=(extra_ignore, tmp_path / "nonexistent.ignore"),
    )
    assert cfg.ignore_types == ("lint", "pack")
    assert cfg.ignore_files == (extra_ignore, tmp_path / "nonexistent.ignore")
    # Verify core.find_files bypasses native Rust walker when non-native ignore sources are configured
    rust_calls: list[TraversalConfig] = []
    fake_ext = _FakeRustExt("findfmt._rust_ext")

    def _recording_rust_find(
        c: TraversalConfig,
        **_kwargs: object,
    ) -> Iterator[FileInfo]:
        rust_calls.append(c)
        return iter(())

    fake_ext.find_files = _recording_rust_find
    monkeypatch.delenv("FINDFMT_NO_EXTENSIONS", raising=False)
    monkeypatch.setattr(core, "_RUST_EXT", fake_ext)
    core_rel = {f.relative_path.as_posix() for f in core.find_files(cfg)}
    fallback_rel = {f.relative_path.as_posix() for f in _fallback.find_files(cfg)}
    assert rust_calls == []
    assert core_rel == fallback_rel
    assert core_rel == {
        "app.py",
        "sub/module.py",
        "sub/keep.lintdrop",
        "sub/sub_visible.txt",
    }
    # Verify --prune honors registered nested sources even when respect_gitignore=False
    prune_cfg = TraversalConfig(
        root_paths=(repo,),
        respect_gitignore=False,
        ignore_types=("lint",),
        dirs_only=True,
        prune_empty=True,
        follow_symlinks=True,
    )
    pruned_dirs = {f.relative_path.as_posix() for f in find_files(prune_cfg)}
    assert "sub" in pruned_dirs
    assert "only_ignored" not in pruned_dirs
    # Verify resolve_specs_for_config short-circuits when active_specs is passed explicitly
    existing_specs = resolve_specs_for_config(repo, cfg)
    assert resolve_specs_for_config(repo, cfg, existing_specs) is existing_specs
    assert (
        resolve_specs_for_config(
            repo,
            TraversalConfig(root_paths=(repo,), respect_gitignore=False),
        )
        == ()
    )
    # Verify gitignore_file is also honored in resolve_specs_for_config
    gi_file = tmp_path / "custom.gitignore"
    gi_file.write_text("!secret.log\n", encoding="utf-8")
    gi_cfg = TraversalConfig(root_paths=(repo,), gitignore_file=gi_file)
    gi_rel = {f.relative_path.as_posix() for f in traverse_directory(repo, gi_cfg)}
    assert "secret.log" in gi_rel
    # Verify default config still dispatches to native Rust walker
    default_cfg = TraversalConfig(root_paths=(repo,))
    assert list(core.find_files(default_cfg)) == []
    assert rust_calls == [default_cfg]
    # Verify TraversalConfig rejects unknown ignore_types eagerly
    with pytest.raises(UnsupportedIgnoreSourceError, match="bogus"):
        TraversalConfig(ignore_types=("bogus",))
