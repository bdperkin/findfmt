"""Ingestion coordinator and classification engine for external listings."""

from __future__ import annotations

import contextlib
import importlib
import os
import sys
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, cast

from findfmt.classifiers.mimetypes_backend import classify_virtual_entry
from findfmt.exceptions import ParserError, _sanitize_diagnostic_text
from findfmt.i18n import _
from findfmt.models import FileInfo, SortKey, TraversalConfig
from findfmt.parsers._input_reader import (
    read_bounded_source_text,
    stream_parsed_entries,
)
from findfmt.parsers._online_batch import (
    ONLINE_BATCH_SIZE,
    OnlineBatchContext,
    classify_online_chunk,
    prepare_entry_target,
)
from findfmt.parsers._sorting import _sort_file_infos
from findfmt.parsers.flat_parser import parse_flat_listing
from findfmt.parsers.tab_parser import parse_tab_outline
from findfmt.traversal.boundaries import matches_filter
from findfmt.traversal.patterns import create_pattern_matcher

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Sequence
    from typing import TextIO

    from findfmt.classifiers.protocol import CustomClassifier
    from findfmt.parsers.flat_parser import ParsedEntry

__all__ = [
    "classify_file_offline",
    "detect_input_format",
    "ingest_from_file",
]
_ONLINE_CLASSIFY_OVERRIDE: ContextVar[Callable[..., FileInfo] | None] = ContextVar(
    "FINDFMT_ONLINE_CLASSIFY_OVERRIDE",
    default=None,
)


@contextlib.contextmanager
def _use_online_classifier(
    classify_fn: Callable[..., FileInfo],
) -> Generator[None, None, None]:
    """Scope an explicit online classifier override (used by pure-Python fallback)."""
    token = _ONLINE_CLASSIFY_OVERRIDE.set(classify_fn)
    try:
        yield
    finally:
        _ONLINE_CLASSIFY_OVERRIDE.reset(token)


def _resolve_online_classifier() -> Callable[..., FileInfo]:
    """Return active online classifier (``core.classify_file`` unless overridden by fallback)."""
    override = _ONLINE_CLASSIFY_OVERRIDE.get()
    if override is not None:
        return override

    core_mod = importlib.import_module("findfmt.core")
    return cast("Callable[..., FileInfo]", core_mod.classify_file)


class _NulDelimitedLines(list[str]):
    """List of path records extracted from a NUL-delimited input stream."""

    nul_delimited: bool = True


_NUL_OR_NEWLINE_CHARS = frozenset({"\0", "\n", "\r"})


def _is_nul_delimited_input(lines: list[str]) -> bool:
    """Return True if lines originate from NUL-delimited input or contain embedded newlines."""
    if getattr(lines, "nul_delimited", False):
        return True

    return any(not _NUL_OR_NEWLINE_CHARS.isdisjoint(line) for line in lines)


def detect_input_format(lines: list[str]) -> str:
    """Auto-detect whether input lines represent NUL-delimited, outline, or flat listing.

    Args:
        lines: List of raw input string lines or NUL-delimited records.

    Returns:
        'nul' if NUL-delimited records or embedded newlines are detected,
        'outline' if indented hierarchical structure is detected, else 'flat'.
    """
    if _is_nul_delimited_input(lines):
        return "nul"

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if line[0] in (" ", "\t") or stripped.startswith(
            ("├──", "└──", "|--", "`--", "+--", "\\--"),
        ):
            return "outline"

    return "flat"


def classify_file_offline(  # noqa: PLR0913 - wide CLI/config signature
    path: Path,
    *,
    relative_path: Path,
    is_symlink: bool = False,
    symlink_target: str | None = None,
    classifiers: Sequence[str] | str | None = None,
    custom_classifier: CustomClassifier | None = None,
) -> FileInfo:
    """Classify a file based solely on filename heuristics without filesystem IO."""
    tags, mime_type, shebang, is_executable = classify_virtual_entry(
        path,
        is_symlink=is_symlink,
        symlink_target=symlink_target,
        classifiers=classifiers,
        custom_classifier=custom_classifier,
    )
    indicator = "@" if is_symlink else ("*" if is_executable else None)
    return FileInfo(
        path=path,
        relative_path=relative_path,
        tags=tags,
        shebang=shebang,
        mime_type=mime_type,
        is_executable=is_executable,
        is_symlink=is_symlink,
        symlink_target=symlink_target,
        size_bytes=0,
        indicator=indicator,
    )


def _split_input_lines(raw_text: str) -> list[str]:
    """Split decoded input text on NUL bytes if present, otherwise on line boundaries."""
    if "\0" in raw_text:
        return _NulDelimitedLines(entry for entry in raw_text.split("\0") if entry)

    return raw_text.splitlines()


def _read_lines(from_file: str | None, stream: TextIO | None = None) -> list[str]:
    """Read bounded input lines or NUL-delimited records from stdin or regular file."""
    raw_text = read_bounded_source_text(from_file, stream=stream)
    return _split_input_lines(raw_text) if raw_text is not None else []


def _iter_classified_entries(
    entries: Iterator[ParsedEntry],
    root: Path,
    resolved_root: Path,
    config: TraversalConfig,
) -> Iterator[FileInfo]:
    """Validate, batch-classify, and filter parsed listing entries."""
    matcher = create_pattern_matcher(config)
    active_classify = _resolve_online_classifier()
    core_mod = importlib.import_module("findfmt.core")
    ctx = OnlineBatchContext(
        root=root,
        abspath_root=Path(os.path.normpath(root.absolute())),
        resolved_root=resolved_root,
        config=config,
        active_classify=active_classify,
        allow_rust_batch=(
            not config.offline
            and _ONLINE_CLASSIFY_OVERRIDE.get() is None
            and active_classify is core_mod.DEFAULT_CLASSIFY_FILE
        ),
    )
    pending_chunk: list[tuple[ParsedEntry, Path, Path, bool]] = []

    def _flush_chunk() -> Iterator[FileInfo]:
        """Classify buffered entries and yield those matching active filters."""
        infos = classify_online_chunk(pending_chunk, ctx)
        pending_chunk.clear()
        for info in infos:
            if matches_filter(info, config, matcher=matcher):
                yield info

    for entry in entries:
        within_root, target_path, rel_path, exists = prepare_entry_target(entry, ctx)
        if not within_root:
            msg = (
                _("findfmt: warning: skipping path outside traversal root: '{path}'").format(
                    path=_sanitize_diagnostic_text(entry.path_str),
                )
                + "\n"
            )
            sys.stderr.write(msg)
            sys.stderr.flush()
            continue

        if entry.is_dir != config.dirs_only:
            continue

        pending_chunk.append((entry, target_path, rel_path, exists))
        if len(pending_chunk) >= ONLINE_BATCH_SIZE:
            yield from _flush_chunk()

    if pending_chunk:
        yield from _flush_chunk()


def ingest_from_file(
    config: TraversalConfig,
    input_stream: TextIO | None = None,
) -> Iterator[FileInfo]:
    """Ingest path listings from an external file or standard input stream.

    Bypasses standard filesystem traversal, parses directory hierarchy
    or flat paths, classifies entries with online or offline fallback,
    and applies active filter criteria and sorting.

    Args:
        config: Traversal configuration containing from_file and offline flags.
        input_stream: Optional input text stream override for testing.

    Yields:
        Classified and filtered FileInfo instances.

    Raises:
        ParserError: If the root path is invalid or the input stream/file is unreadable,
            non-regular, or exceeds bounded I/O safety limits.
    """
    root = config.root_paths[0] if config.root_paths else Path()
    if "\0" in str(root):
        msg = _("Cannot resolve traversal root '{path}': embedded null character").format(
            path=_sanitize_diagnostic_text(str(root)),
        )
        raise ParserError(msg)

    try:
        resolved_root = root.resolve()
    except (OSError, RuntimeError, ValueError) as err:
        msg = _("Cannot resolve traversal root '{path}': {error}").format(
            path=root,
            error=err,
        )
        raise ParserError(msg) from err

    if config.sort_by == SortKey.NONE:
        entries = stream_parsed_entries(config.from_file, stream=input_stream)
        yield from _iter_classified_entries(entries, root, resolved_root, config)
        return

    lines = _read_lines(config.from_file, stream=input_stream)
    fmt = detect_input_format(lines)
    entries = parse_tab_outline(lines) if fmt == "outline" else parse_flat_listing(lines)
    classified = _iter_classified_entries(entries, root, resolved_root, config)
    yield from _sort_file_infos(list(classified), config)
