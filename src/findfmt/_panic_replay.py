"""Panic-replay skip tracking and error deduplication for native/fallback streaming."""

from __future__ import annotations

import os
from collections import Counter
from typing import TYPE_CHECKING, cast

from findfmt._native_hooks import (
    ACTIVE_RUST_BATCH_HOOKS,
    _get_fallback,
    is_rust_panic,
    scoped_rust_hooks,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from findfmt._native_hooks import NativeHooks
    from findfmt.models import FileInfo, TraversalConfig

    ErrorKey = tuple[int | None, str | None]

__all__ = [
    "MAX_UNSORTED_SKIP_ENTRIES",
    "dedup_on_error",
    "iter_fallback_with_hooks",
    "replay_after_panic",
    "stream_rust_find",
    "track_on_error",
]
MAX_UNSORTED_SKIP_ENTRIES: int = 100_000


class _SkipTracker:
    """Mutable progress tracker for mid-stream panic replay (O(1) sorted, bounded unsorted)."""

    __slots__ = ("count", "max_seen_entries", "seen")

    def __init__(
        self,
        *,
        sorted_walk: bool,
        max_seen_entries: int = MAX_UNSORTED_SKIP_ENTRIES,
    ) -> None:
        self.count: int = 0
        self.max_seen_entries: int = max_seen_entries
        self.seen: Counter[tuple[Path, Path]] | None = None if sorted_walk else Counter()

    def record(self, item: FileInfo) -> None:
        """Record a yielded item in-place prior to yielding to the caller."""
        self.count += 1
        if self.seen is not None:
            self.seen[(item.path, item.relative_path)] += 1
            if len(self.seen) > self.max_seen_entries:
                self.seen = None

    def should_skip(self, item: FileInfo) -> bool:
        """Return True if ``item`` was already delivered pre-panic."""
        if self.seen is None:
            if self.count > 0:
                self.count -= 1
                return True

            return False

        key = (item.path, item.relative_path)
        if self.seen[key] > 0:
            self.seen[key] -= 1
            return True

        return False


def _error_key(err: OSError) -> ErrorKey:
    """Build a stable deduplication key for an ``OSError`` reported via ``on_error``."""
    raw_name = err.filename
    return (err.errno, None if raw_name is None else os.fsdecode(raw_name))


def track_on_error(
    on_error: Callable[[OSError], None] | None,
    seen_errors: Counter[ErrorKey],
) -> Callable[[OSError], None] | None:
    """Wrap ``on_error`` to record delivered errors before any mid-stream Rust panic."""
    if on_error is None:
        return None

    def _record(err: OSError) -> None:
        """Record an error key and forward it to the wrapped callback."""
        seen_errors[_error_key(err)] += 1
        on_error(err)

    return _record


def dedup_on_error(
    on_error: Callable[[OSError], None] | None,
    seen_errors: Counter[ErrorKey],
) -> Callable[[OSError], None] | None:
    """Wrap ``on_error`` to suppress errors already delivered before a Rust panic replay."""
    if on_error is None:
        return None

    def _dedup(err: OSError) -> None:
        """Drop errors already delivered pre-panic and forward new errors."""
        key = _error_key(err)
        if seen_errors[key] > 0:
            seen_errors[key] -= 1
            return

        on_error(err)

    return _dedup


def replay_after_panic(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    tracker: _SkipTracker,
    seen_errors: Counter[ErrorKey],
) -> Iterator[FileInfo]:
    """Replay pure-Python traversal after a mid-stream Rust panic with native hooks cleared."""
    replay_iter = cast(
        "Iterator[FileInfo]",
        _get_fallback().find_files(
            config,
            on_error=dedup_on_error(on_error, seen_errors),
        ),
    )
    while True:
        batch_token = ACTIVE_RUST_BATCH_HOOKS.set(None)
        try:
            with scoped_rust_hooks():
                file_info = next(replay_iter)
        except StopIteration:
            return
        finally:
            ACTIVE_RUST_BATCH_HOOKS.reset(batch_token)

        if not tracker.should_skip(file_info):
            yield file_info


def _yield_rust_scoped(
    rust_iter: Iterator[FileInfo],
    tracker: _SkipTracker,
    native_hooks: NativeHooks,
) -> Iterator[FileInfo]:
    """Advance ``rust_iter`` with scoped native hooks for delegated ``--from-file`` streams."""
    while True:
        try:
            with scoped_rust_hooks(native_hooks):
                file_info = next(rust_iter)
        except StopIteration:
            return

        tracker.record(file_info)
        yield file_info


def stream_rust_find(
    rust_find: Callable[..., Iterator[FileInfo]],
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    get_native_hooks: Callable[[], NativeHooks],
) -> Iterator[FileInfo]:
    """Stream native Rust traversal with O(1) sorted skip tracking and panic replay."""
    tracker = _SkipTracker(sorted_walk=config.sort_by.value != "none")
    seen_errors: Counter[ErrorKey] = Counter()
    tracked_on_error = track_on_error(on_error, seen_errors)
    try:
        rust_iter = iter(rust_find(config, on_error=tracked_on_error))
        if config.from_file is not None:
            yield from _yield_rust_scoped(rust_iter, tracker, get_native_hooks())
        elif tracker.seen is None:
            for file_info in rust_iter:
                tracker.count += 1
                yield file_info
        else:
            for file_info in rust_iter:
                tracker.record(file_info)
                yield file_info
    except BaseException as exc:
        if not is_rust_panic(exc):
            raise

        yield from replay_after_panic(config, on_error, tracker, seen_errors)


def iter_fallback_with_hooks(
    config: TraversalConfig,
    on_error: Callable[[OSError], None] | None,
    hooks: tuple[Callable[..., FileInfo], Callable[..., list[FileInfo] | None]] | None,
    native_hooks: NativeHooks | None = None,
) -> Iterator[FileInfo]:
    """Advance _fallback.find_files step-by-step while scoping Rust hooks per step."""
    tracker = _SkipTracker(sorted_walk=config.sort_by.value != "none")
    seen_errors: Counter[ErrorKey] = Counter()
    fallback_iter = cast(
        "Iterator[FileInfo]",
        _get_fallback().find_files(
            config,
            on_error=track_on_error(on_error, seen_errors),
        ),
    )
    while True:
        batch_token = ACTIVE_RUST_BATCH_HOOKS.set(hooks)
        try:
            with scoped_rust_hooks(native_hooks):
                item = next(fallback_iter)
        except StopIteration:
            return
        except BaseException as exc:
            if not is_rust_panic(exc):
                raise

            break
        finally:
            ACTIVE_RUST_BATCH_HOOKS.reset(batch_token)

        tracker.record(item)
        yield item

    yield from replay_after_panic(config, on_error, tracker, seen_errors)
