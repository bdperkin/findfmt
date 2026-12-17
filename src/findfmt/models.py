"""Core data models and configurations for findfmt."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from findfmt._models_validation import (
    normalize_patterns,
    normalize_root_paths,
    normalize_tags,
    resolve_model_sort_key,
    resolve_output_format,
    validate_non_negative,
)
from findfmt.classifiers.protocol import DEFAULT_CLASSIFIERS, CustomClassifier
from findfmt.classifiers.registry import normalize_classifier_chain
from findfmt.exceptions import ConfigurationError
from findfmt.formatters.base import OutputFormat
from findfmt.i18n import _
from findfmt.ignore_registry import normalize_ignore_files, normalize_ignore_types

__all__ = ["FileInfo", "SortKey", "TraversalConfig"]


class SortKey(StrEnum):
    """Sort criteria keys for directory traversal."""

    NAME = "name"
    VERSION = "version"
    TIME = "time"
    MTIME = "mtime"
    CTIME = "ctime"
    SIZE = "size"
    NONE = "none"


_SORT_KEY_ALIASES: dict[str, SortKey] = {
    "name": SortKey.NAME,
    "version": SortKey.VERSION,
    "time": SortKey.TIME,
    "mtime": SortKey.TIME,
    "ctime": SortKey.CTIME,
    "size": SortKey.SIZE,
    "none": SortKey.NONE,
    "unsorted": SortKey.NONE,
}


_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _add_optional_ownership_fields(info: FileInfo, result: dict[str, Any]) -> None:
    """Populate optional symlink, permission, and ownership fields when present."""
    if info.symlink_target is not None:
        result["symlink_target"] = info.symlink_target

    if info.permissions_str is not None:
        result["permissions_str"] = info.permissions_str

    if info.owner_user is not None:
        result["owner_user"] = info.owner_user

    if info.owner_group is not None:
        result["owner_group"] = info.owner_group


def _add_optional_stat_fields(info: FileInfo, result: dict[str, Any]) -> None:
    """Populate optional inode, device, size, timestamp, and indicator fields when present."""
    if info.inode is not None:
        result["inode"] = info.inode

    if info.device is not None:
        result["device"] = info.device

    if info.accumulated_size is not None:
        result["accumulated_size"] = info.accumulated_size

    if info.mtime is not None:
        result["mtime"] = info.mtime

    if info.ctime is not None:
        result["ctime"] = info.ctime

    if info.indicator is not None:
        result["indicator"] = info.indicator


@dataclass(frozen=True, slots=True)
class FileInfo:
    """Represents file metadata, classification tags, and content attributes.

    Attributes:
        path: Absolute path to the file.
        relative_path: Path relative to the traversal root.
        tags: Set of tags assigned by the classifier (e.g., 'python', 'text').
        shebang: Extracted shebang line if present, otherwise None.
        mime_type: Detected MIME type if available, otherwise None.
        is_executable: Whether the file has executable permissions.
        is_symlink: Whether the path is a symbolic link.
        symlink_target: Target path if the file is a symbolic link, otherwise None.
        size_bytes: File size in bytes.
        permissions_str: Formatted file mode in standard ls -l format (e.g. -rw-r--r--).
        owner_user: File owner username or UID if username is unavailable.
        owner_group: File owner group name or GID if group name is unavailable.
        inode: Filesystem inode number (st_ino).
        device: Filesystem device number (st_dev).
        accumulated_size: Accumulated directory disk usage in bytes if --du is active.
        mtime: Last modification timestamp (epoch seconds) if collected, otherwise None.
        ctime: Last status change timestamp (epoch seconds) if collected, otherwise None.
        indicator: File classification indicator suffix ('*', '/', '@', '=', '|', '>') if active.
    """

    path: Path
    relative_path: Path
    tags: frozenset[str] = field(default_factory=frozenset)
    shebang: str | None = None
    mime_type: str | None = None
    is_executable: bool = False
    is_symlink: bool = False
    symlink_target: str | None = None
    size_bytes: int = 0
    permissions_str: str | None = None
    owner_user: str | None = None
    owner_group: str | None = None
    inode: int | None = None
    device: int | None = None
    accumulated_size: int | None = None
    mtime: float | None = None
    ctime: float | None = None
    indicator: str | None = None

    def to_dict(self, *, absolute: bool = False) -> dict[str, Any]:
        """Serialize file attributes to a dictionary representation.

        Args:
            absolute: Whether the 'path' entry contains the absolute path.

        Returns:
            Dictionary mapping attribute names to serialized values. If the path
            contains surrogate escapes (non-UTF-8 bytes), a 'path_bytes' entry
            is also included containing the raw byte values.
        """
        target_path = self.path if absolute else self.relative_path
        target_path_str = str(target_path)
        result: dict[str, Any] = {
            "path": target_path_str,
            "relative_path": str(self.relative_path),
            "tags": sorted(self.tags),
            "shebang": self.shebang,
            "mime_type": self.mime_type,
            "is_executable": self.is_executable,
            "is_symlink": self.is_symlink,
            "size_bytes": self.size_bytes,
        }
        if not target_path_str.isascii() and _SURROGATE_RE.search(target_path_str):
            result["path_bytes"] = list(
                target_path_str.encode("utf-8", errors="surrogateescape"),
            )

        _add_optional_ownership_fields(self, result)
        _add_optional_stat_fields(self, result)
        return result


@dataclass(frozen=True, slots=True)
class TraversalConfig:
    r"""Configuration options for repository traversal and format filtering.

    Attributes:
        root_paths: Roots from which to begin file discovery.
        include_tags: Tags that files must have to be included.
        exclude_tags: Tags that disqualify a file from inclusion.
        all_tags: If True, file must match all include_tags; if False, any tag.
        shebang_filter: Substring or interpreter name required in shebang.
        respect_gitignore: Whether to ignore paths matched by gitignore rules.
        gitignore_file: External gitignore file path to apply across traversal scope.
        ignore_types: Ordered tuple of registered ignore source identifiers to apply.
        ignore_files: Explicit external ignore file paths applied at the traversal root.
        include_hidden: Whether to inspect hidden files and directories.
        follow_symlinks: Whether to resolve and traverse symbolic links.
        dirs_only: Whether to list directories only, suppressing file entries.
        one_file_system: Whether to confine traversal to the root filesystem device.
        max_depth: Maximum directory descent depth, or None for unlimited.
        file_limit: Maximum directory entries threshold before skipping descent, or None.
        prune_empty: Whether to prune empty directories or directories with no matching files.
        include_patterns: Wildcard/glob patterns for including files (-P).
        exclude_patterns: Wildcard/glob patterns for excluding files (-I).
        ignore_case: Whether pattern comparisons are case-insensitive.
        match_dirs: Whether directory names are matched against patterns and inherit.
        relative_paths: Whether to output relative paths rather than absolute.
        relative_prefix: Whether to prepend input search path prefix to relative paths.
        null_delimited: Whether to delimit output paths with NUL bytes (\0).
        show_tags: Whether to print identified tags alongside file paths.
        show_summary: Whether to output summary statistics of matches.
        output_format: Requested output serialization format.
        sort_by: Criterion for ordering directory traversal entries.
        reverse_sort: Whether to invert the active sort order.
        dirs_first: Whether to list directories before files within directory levels.
        files_first: Whether to list files before directories within directory levels.
        from_file: Input file path or '-' for stdin to ingest directory structure from.
        offline: Whether to enforce extension-only classification without disk access.
        allow_outside_root: Whether to allow --from-file entries that resolve outside the root.
        show_permissions: Whether to display file permissions in ls -l format.
        show_user: Whether to display file owner username or UID.
        show_group: Whether to display file owner group name or GID.
        show_inodes: Whether to display filesystem inode numbers.
        show_device: Whether to display filesystem device numbers.
        show_size: Whether to display file size in bytes.
        human_readable: Whether to format sizes using binary units (powers of 1024).
        show_si: Whether to format sizes using SI metric units (powers of 1000).
        accumulate_size: Whether to accumulate recursive directory disk usage.
        show_mtime: Whether to display file modification date/time.
        show_ctime: Whether to display inode status change date/time.
        time_format: Optional strftime format string for timestamps.
        classify: Whether to append file classification indicators.
        hide_control_chars: Whether to mask control/BiDi characters as '?' (effective when literal=True;
            default literal=False already strips ANSI escapes and masks control/BiDi characters).
        literal: Whether to emit filenames without ANSI escape stripping or default control masking.
        quote_name: Whether to enclose filenames in double quotes with backslash escaping.
        base_href: Optional base URL prefix for HTML hyperlinks.
        intro_file: Optional path to HTML fragment file prepended to directory listing.
        outro_file: Optional path to HTML fragment file appended to directory listing.
        html_title: Document title and heading for HTML output.
        no_links: Whether to suppress hyperlinks in HTML mode.
        xml: Whether XML output format flag is active.
        hyperlink: Whether to emit OSC 8 terminal hyperlinks for paths.
        hyperlink_schema: URI schema for terminal hyperlinks.
        hyperlink_authority: Optional URI authority component for terminal hyperlinks.
        csv_safe: Whether to neutralize spreadsheet formula injection in CSV/TSV output.
        locale: Optional locale string for translations and formatting.
        classifiers: Ordered priority chain of file classification backend names.
        custom_classifier: Optional Tier 4 Python classifier hook evaluated first.
    """

    root_paths: tuple[Path, ...] = field(default_factory=lambda: (Path(),))
    include_tags: frozenset[str] = field(default_factory=frozenset)
    exclude_tags: frozenset[str] = field(default_factory=frozenset)
    all_tags: bool = False
    shebang_filter: str | None = None
    respect_gitignore: bool = True
    gitignore_file: Path | None = None
    ignore_types: tuple[str, ...] = ()
    ignore_files: tuple[Path, ...] = ()
    include_hidden: bool = False
    follow_symlinks: bool = False
    dirs_only: bool = False
    one_file_system: bool = False
    max_depth: int | None = None
    file_limit: int | None = None
    prune_empty: bool = False
    include_patterns: tuple[str, ...] = ()
    exclude_patterns: tuple[str, ...] = ()
    ignore_case: bool = False
    match_dirs: bool = False
    relative_paths: bool = True
    relative_prefix: bool = False
    null_delimited: bool = False
    show_tags: bool = False
    show_summary: bool = False
    output_format: OutputFormat | str = OutputFormat.TEXT
    sort_by: SortKey | str = SortKey.NAME
    reverse_sort: bool = False
    dirs_first: bool = False
    files_first: bool = False
    from_file: str | None = None
    offline: bool = False
    allow_outside_root: bool = False
    show_permissions: bool = False
    show_user: bool = False
    show_group: bool = False
    show_inodes: bool = False
    show_device: bool = False
    show_size: bool = False
    human_readable: bool = False
    show_si: bool = False
    accumulate_size: bool = False
    show_mtime: bool = False
    show_ctime: bool = False
    time_format: str | None = None
    classify: bool = False
    hide_control_chars: bool = False
    literal: bool = False
    quote_name: bool = False
    base_href: str | None = None
    intro_file: Path | None = None
    outro_file: Path | None = None
    html_title: str | None = None
    no_links: bool = False
    xml: bool = False
    hyperlink: bool = False
    hyperlink_schema: str = "file://"
    hyperlink_authority: str | None = None
    csv_safe: bool = False
    locale: str | None = None
    classifiers: tuple[str, ...] = DEFAULT_CLASSIFIERS
    custom_classifier: CustomClassifier | None = None

    def __post_init__(self) -> None:
        """Validate bounds, conflicting flags, format, sort key, and normalize fields.

        Raises:
            NegativeBoundError: If ``max_depth`` or ``file_limit`` is negative.
            ConfigurationError: If both ``dirs_first`` and ``files_first`` are set.
            TypeError: If ``custom_classifier`` is neither ``None`` nor callable.
            UnsupportedFormatError: If ``output_format`` is unrecognized.
            InvalidSortCriteriaError: If ``sort_by`` is unrecognized.
            UnsupportedClassifierError: If ``classifiers`` contains an unknown backend.
            UnsupportedIgnoreSourceError: If ``ignore_types`` contains an unknown source.
        """
        validate_non_negative("max_depth", self.max_depth)
        validate_non_negative("file_limit", self.file_limit)
        if self.dirs_first and self.files_first:
            msg = _("Cannot specify both dirs_first and files_first")
            raise ConfigurationError(msg)

        if self.custom_classifier is not None and not callable(self.custom_classifier):
            msg = "custom_classifier must be callable or None"
            raise TypeError(msg)

        object.__setattr__(self, "root_paths", normalize_root_paths(self.root_paths))
        object.__setattr__(self, "include_patterns", normalize_patterns(self.include_patterns))
        object.__setattr__(self, "exclude_patterns", normalize_patterns(self.exclude_patterns))
        object.__setattr__(self, "output_format", resolve_output_format(self.output_format))
        object.__setattr__(
            self,
            "sort_by",
            resolve_model_sort_key(self.sort_by, SortKey, _SORT_KEY_ALIASES),
        )
        object.__setattr__(self, "include_tags", normalize_tags(self.include_tags))
        object.__setattr__(self, "exclude_tags", normalize_tags(self.exclude_tags))
        object.__setattr__(
            self,
            "classifiers",
            normalize_classifier_chain(self.classifiers),
        )
        object.__setattr__(
            self,
            "ignore_types",
            normalize_ignore_types(self.ignore_types),
        )
        object.__setattr__(
            self,
            "ignore_files",
            normalize_ignore_files(self.ignore_files),
        )
