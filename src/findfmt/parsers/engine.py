"""Ingestion coordinator and classification engine for external listings."""

from __future__ import annotations

import contextlib
import importlib
import os
import sys
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from findfmt.classifiers.mimetypes_backend import classify_virtual_entry
from findfmt.exceptions import ParserError
from findfmt.i18n import _
from findfmt.models import FileInfo
from findfmt.parsers._sorting import _sort_file_infos
from findfmt.parsers.flat_parser import parse_flat_listing
from findfmt.parsers.tab_parser import parse_tab_outline
from findfmt.traversal.boundaries import matches_filter
from findfmt.traversal.patterns import create_pattern_matcher

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Sequence
    from typing import TextIO

    from findfmt.classifiers.protocol import CustomClassifier
    from findfmt.models import TraversalConfig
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
def _use_online_classifier(classify_fn: Callable[..., FileInfo]) -> Generator[None, None, None]:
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


def _lexical_candidate(
    entry: ParsedEntry,
    abspath_root: Path,
    resolved_root: Path,
) -> Path | None:
    """Return candidate path if lexically within root, or None if it escapes."""
    normalized = entry.path_str.replace("\\", "/")
    raw_path = Path(normalized)
    if raw_path.is_absolute() or normalized.startswith("/"):
        lexical = Path(os.path.normpath(raw_path.absolute()))
        if not (lexical.is_relative_to(resolved_root) or lexical.is_relative_to(abspath_root)):
            return None

        return lexical

    candidate = Path(os.path.normpath(resolved_root / raw_path))
    return candidate if candidate.is_relative_to(resolved_root) else None


def _is_within_root(
    entry: ParsedEntry,
    root: Path,
    resolved_root: Path,
    *,
    offline: bool = False,
) -> bool:
    """Return True if entry stays within the traversal root directory."""
    abspath_root = Path(os.path.normpath(root.absolute()))
    candidate = _lexical_candidate(entry, abspath_root, resolved_root)
    if candidate is None:
        return False

    if offline:
        return True

    try:
        return candidate.resolve().is_relative_to(resolved_root)
    except (OSError, RuntimeError):
        return False


def _safe_exists(path: Path) -> bool:
    """Return True if path exists, treating OS or resolution errors as non-existent."""
    try:
        return path.exists()
    except OSError:
        return False


def _resolve_target_path(entry: ParsedEntry, root: Path) -> tuple[Path, Path]:
    """Compute target path and relative display path for an ingested entry."""
    normalized = entry.path_str.replace("\\", "/")
    raw_path = Path(normalized)
    if raw_path.is_absolute() or normalized.startswith("/"):
        rel_path = raw_path.relative_to(root) if raw_path.is_relative_to(root) else raw_path
        return raw_path, rel_path

    rel_target = root / raw_path
    try:
        target_path = rel_target.resolve() if _safe_exists(rel_target) else rel_target
    except (OSError, RuntimeError):
        target_path = rel_target

    return target_path, raw_path


def _resolve_and_classify(
    entry: ParsedEntry,
    root: Path,
    config: TraversalConfig,
    *,
    resolved_root: Path | None = None,
) -> FileInfo:
    """Resolve target path and classify entry via online or offline mechanisms."""
    target_path, rel_path = _resolve_target_path(entry, root)
    if config.offline or not _safe_exists(target_path):
        return classify_file_offline(
            target_path,
            relative_path=rel_path,
            is_symlink=entry.is_symlink,
            symlink_target=entry.symlink_target,
            classifiers=config.classifiers,
            custom_classifier=config.custom_classifier,
        )

    active_classify = _resolve_online_classifier()
    info = active_classify(
        target_path,
        root_path=root,
        classifiers=config.classifiers,
        custom_classifier=config.custom_classifier,
    )
    effective_root = resolved_root if resolved_root is not None else root.resolve()
    if not info.path.is_relative_to(effective_root):
        info = replace(info, relative_path=rel_path)

    if entry.is_symlink or entry.symlink_target is not None:
        new_tags = info.tags | frozenset({"symlink"})
        return replace(
            info,
            is_symlink=True,
            symlink_target=entry.symlink_target,
            tags=new_tags,
        )

    return info


def _decode_bytes(data: bytes) -> str:
    """Decode raw bytes using os.fsdecode with UTF-8 surrogateescape fallback."""
    try:
        return os.fsdecode(data)
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="surrogateescape")


def _split_input_lines(raw_text: str) -> list[str]:
    """Split decoded input text on NUL bytes if present, otherwise on line boundaries."""
    if "\0" in raw_text:
        return _NulDelimitedLines(entry for entry in raw_text.split("\0") if entry)

    return raw_text.splitlines()


def _read_lines(from_file: str | None, stream: TextIO | None = None) -> list[str]:
    """Read input lines or NUL-delimited records from standard input or external file."""
    if from_file == "-":
        target_stream = stream or sys.stdin
        buffer = getattr(target_stream, "buffer", None)
        try:
            raw_text = _decode_bytes(buffer.read()) if buffer is not None else str(target_stream.read())
        except (OSError, UnicodeDecodeError) as err:
            msg = _("Cannot read input from standard input: {error}").format(error=err)
            raise ParserError(msg) from err

        return _split_input_lines(raw_text)

    if from_file is not None:
        try:
            raw_bytes = Path(from_file).read_bytes()
        except OSError as err:
            msg = f"Cannot read input from '{from_file}': {err}"
            raise ParserError(msg) from err

        return _split_input_lines(_decode_bytes(raw_bytes))

    return []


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
    """
    lines = _read_lines(config.from_file, stream=input_stream)
    fmt = detect_input_format(lines)
    entries = parse_tab_outline(lines) if fmt == "outline" else parse_flat_listing(lines)

    root = config.root_paths[0] if config.root_paths else Path()
    try:
        resolved_root = root.resolve()
    except (OSError, RuntimeError) as err:
        msg = _("Cannot resolve traversal root '{path}': {error}").format(path=root, error=err)
        raise ParserError(msg) from err

    matcher = create_pattern_matcher(config)
    matched: list[FileInfo] = []

    for entry in entries:
        if not config.allow_outside_root and not _is_within_root(
            entry,
            root,
            resolved_root,
            offline=config.offline,
        ):
            msg = _("findfmt: warning: skipping path outside traversal root: '{path}'\n").format(
                path=entry.path_str,
            )
            sys.stderr.write(msg)
            sys.stderr.flush()
            continue

        if entry.is_dir != config.dirs_only:
            continue

        info = _resolve_and_classify(entry, root, config, resolved_root=resolved_root)
        if matches_filter(info, config, matcher=matcher):
            matched.append(info)

    yield from _sort_file_infos(matched, config)
