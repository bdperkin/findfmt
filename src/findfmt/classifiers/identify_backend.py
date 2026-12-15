"""Default ``identify`` + shebang + ``mimetypes`` enrichment classifier backend (#112)."""

from __future__ import annotations

import io
import mimetypes
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import identify.identify as identify_engine

from findfmt.classifiers._inspection import (
    _check_executable,
    _read_initial_buffer,
    extract_shebang_from_buffer,
)
from findfmt.classifiers.protocol import (
    ClassificationOutcome,
    ClassifierContext,
    adjust_nt_tags,
    mime_tags_for_type,
)

if TYPE_CHECKING:
    import os

__all__ = [
    "InspectionState",
    "classify_with_identify",
    "identify_tags",
]


def _identify_tags_from_buffer(
    name: str,
    buffer: bytes,
    *,
    is_executable: bool,
    shebang_parts: tuple[str, ...] | None = None,
) -> set[str]:
    """Identify file tags directly from an in-memory buffer."""
    tags = {identify_engine.FILE}
    tags.add(
        identify_engine.EXECUTABLE if is_executable else identify_engine.NON_EXECUTABLE,
    )
    t = identify_engine.tags_from_filename(name)
    if t:
        tags.update(t)
    elif is_executable and buffer.startswith(b"#!"):
        parts = (
            shebang_parts if shebang_parts is not None else identify_engine.parse_shebang(io.BytesIO(buffer))
        )
        if parts:
            tags.update(identify_engine.tags_from_interpreter(parts[0]))

    if not (identify_engine.ENCODING_TAGS & tags):
        if identify_engine.is_text(io.BytesIO(buffer)):
            tags.add(identify_engine.TEXT)
        else:
            tags.add(identify_engine.BINARY)

    return tags


def _identify_tags_without_buffer(path: Path, *, is_executable: bool) -> set[str]:
    """Extract ``identify`` tags via ``lstat`` and filename without opening ``path``."""
    try:
        lst = path.stat(follow_symlinks=False)
    except OSError:
        return set(identify_engine.tags_from_filename(path.name))

    mode = lst.st_mode
    if stat.S_ISDIR(mode):
        return {identify_engine.DIRECTORY}

    if stat.S_ISLNK(mode):
        return {identify_engine.SYMLINK}

    if stat.S_ISSOCK(mode):
        return {identify_engine.SOCKET}

    name_tags = set(identify_engine.tags_from_filename(path.name))
    if stat.S_ISREG(mode) and (identify_engine.ENCODING_TAGS & name_tags):
        name_tags.add(identify_engine.FILE)
        name_tags.add(
            (identify_engine.EXECUTABLE if is_executable else identify_engine.NON_EXECUTABLE),
        )

    return name_tags


def _identify_tags_with_shebang(  # noqa: PLR0913 - wide classification state signature
    path: Path,
    _str_path: str,
    *,
    exists: bool,
    is_regular_or_symlink: bool = True,
    buffer: bytes | None = None,
    is_executable: bool = False,
    shebang_parts: tuple[str, ...] | None = None,
) -> set[str]:
    """Extract ``identify`` tags reusing ``buffer`` and pre-parsed ``shebang_parts``."""
    try:
        if not exists or not is_regular_or_symlink:
            return set(identify_engine.tags_from_filename(path.name))

        if buffer is not None:
            return _identify_tags_from_buffer(
                path.name,
                buffer,
                is_executable=is_executable,
                shebang_parts=shebang_parts,
            )

        return _identify_tags_without_buffer(path, is_executable=is_executable)
    except (ValueError, OSError):
        return set(identify_engine.tags_from_filename(path.name))


def identify_tags(  # noqa: PLR0913 - wide classification state signature
    path: Path,
    str_path: str,
    *,
    exists: bool,
    is_regular_or_symlink: bool = True,
    buffer: bytes | None = None,
    is_executable: bool = False,
) -> set[str]:
    """Extract ``identify`` tags with fallback handling, reusing ``buffer`` when available."""
    return _identify_tags_with_shebang(
        path,
        str_path,
        exists=exists,
        is_regular_or_symlink=is_regular_or_symlink,
        buffer=buffer,
        is_executable=is_executable,
    )


def _shebang_info(
    _path: Path,
    _str_path: str,
    *,
    is_file: bool,
    is_symlink: bool,
    buffer: bytes | None = None,
) -> tuple[str | None, set[str], tuple[str, ...]]:
    """Extract shebang line, interpreter tags, and parsed interpreter tokens from ``buffer``."""
    if not (is_file and not is_symlink) or buffer is None:
        return None, set(), ()

    shebang = extract_shebang_from_buffer(buffer)
    if shebang is None:
        return None, set(), ()

    parts = tuple(identify_engine.parse_shebang(io.BytesIO(buffer)))
    tags = {tag for part in parts for tag in identify_engine.tags_from_interpreter(part)}
    return shebang, tags, parts


def _augment_symlink_tags(
    tags: set[str],
    path: Path,
    *,
    is_symlink: bool,
    symlink_target: str | None,
    follow_symlinks: bool,
) -> None:
    """Include ``symlink`` tag and filename tags for symbolic links."""
    if not is_symlink:
        return

    tags.add(identify_engine.SYMLINK)
    tags.update(identify_engine.tags_from_filename(path.name))
    if follow_symlinks and symlink_target is not None:
        tags.update(identify_engine.tags_from_filename(Path(symlink_target).name))


@dataclass(slots=True)
class InspectionState:
    """Mutable per-file inspection state with lazy non-blocking header loading."""

    path: Path
    str_path: str
    exists: bool
    is_file: bool
    is_symlink: bool
    follow_symlinks: bool
    follow_target: bool
    symlink_target: str | None
    size_bytes: int
    stat_result: os.stat_result | None
    is_executable: bool
    buffer: bytes | None = None
    header_max_bytes: int = 0
    header_complete: bool = False

    def _did_identity_change(self, opened_stat: os.stat_result) -> bool:
        """Return True when ``opened_stat`` became non-regular or changed ``(st_dev, st_ino)``."""
        if not stat.S_ISREG(opened_stat.st_mode):
            return True

        prev = self.stat_result
        return (
            prev is not None
            and prev.st_ino != 0
            and opened_stat.st_ino != 0
            and (opened_stat.st_dev, opened_stat.st_ino) != (prev.st_dev, prev.st_ino)
        )

    def _refresh_opened_metadata(self, opened_stat: os.stat_result) -> None:
        """Synchronize state fields from ``opened_stat`` after a FIFO swap or file replacement."""
        self.is_file = stat.S_ISREG(opened_stat.st_mode)
        self.size_bytes = opened_stat.st_size
        self.stat_result = opened_stat
        self.is_executable = _check_executable(
            self.path,
            exists=self.exists and self.follow_target and self.is_file,
            stat_result=opened_stat,
        )

    def record_opened_header(
        self,
        buf: bytes,
        opened_stat: os.stat_result | None,
        limit: int,
    ) -> None:
        """Record ``buf`` and refresh state when ``opened_stat`` succeeded."""
        if opened_stat is None:
            return

        identity_changed = self._did_identity_change(opened_stat)
        if identity_changed:
            self._refresh_opened_metadata(opened_stat)
            self.header_complete = False
        elif (
            self.buffer is not None
            and len(self.buffer) > len(buf)
            and (self.header_complete or self.header_max_bytes >= limit)
        ):
            return

        if not stat.S_ISREG(opened_stat.st_mode):
            self.buffer = None
            self.header_max_bytes = limit
            self.header_complete = True
            return

        self.buffer = buf
        self.header_max_bytes = limit
        if len(buf) < limit:
            self.header_complete = True

    def ensure_header(self, max_bytes: int = 2048) -> bytes:
        """Load up to ``max_bytes`` via non-blocking I/O, extending smaller cached reads if needed."""
        limit = max(0, max_bytes)
        if not self.header_complete and limit > self.header_max_bytes:
            if not (self.exists and self.is_file and self.follow_target):
                self.header_complete = True
            else:
                buf, opened_stat = _read_initial_buffer(
                    self.path,
                    max_bytes=limit,
                    follow_symlinks=self.follow_symlinks,
                )
                self.record_opened_header(buf, opened_stat, limit)

        return (self.buffer or b"")[:limit]

    def to_context(self) -> ClassifierContext:
        """Build an immutable ``ClassifierContext`` view backed by ``ensure_header``."""
        is_dir = stat.S_ISDIR(self.stat_result.st_mode) if self.stat_result is not None else False
        return ClassifierContext(
            path=self.path,
            str_path=self.str_path,
            exists=self.exists,
            is_file=self.is_file,
            is_dir=is_dir,
            is_symlink=self.is_symlink,
            is_executable=self.is_executable,
            follow_symlinks=self.follow_symlinks,
            symlink_target=self.symlink_target,
            stat_result=self.stat_result,
            read_header=self.ensure_header,
        )


def classify_with_identify(state: InspectionState) -> ClassificationOutcome:
    """Execute the full ``identify`` + shebang + ``mimetypes`` enrichment backend."""
    header = state.ensure_header()
    buf = header if state.buffer is not None else None
    shebang, shebang_tags, shebang_parts = _shebang_info(
        state.path,
        state.str_path,
        is_file=state.is_file,
        is_symlink=not state.follow_target,
        buffer=buf,
    )
    state.is_executable = _check_executable(
        state.path,
        exists=state.exists and state.follow_target,
        shebang=shebang,
        stat_result=state.stat_result,
    )
    tags = _identify_tags_with_shebang(
        state.path,
        state.str_path,
        exists=state.exists,
        is_regular_or_symlink=state.is_file or state.is_symlink,
        buffer=buf,
        is_executable=state.is_executable,
        shebang_parts=shebang_parts,
    )
    tags.update(shebang_tags)
    _augment_symlink_tags(
        tags,
        state.path,
        is_symlink=state.is_symlink,
        symlink_target=state.symlink_target,
        follow_symlinks=state.follow_symlinks,
    )
    adjust_nt_tags(tags, is_executable=state.is_executable)
    mime_type, _ = mimetypes.guess_type(state.str_path)
    tags.update(mime_tags_for_type(mime_type))
    return ClassificationOutcome(
        matched=True,
        tags=frozenset(tags),
        mime_type=mime_type,
        shebang=shebang,
    )
