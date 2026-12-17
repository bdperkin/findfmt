"""Annotated reference TOML sections 4-5 for ``findfmt --generate-config`` (#310)."""

from __future__ import annotations

from findfmt.i18n import N_

__all__ = ["ORDER_AND_DISPLAY_SECTIONS"]
ORDER_AND_DISPLAY_SECTIONS: tuple[
    tuple[str, tuple[tuple[str, object, str, str], ...]],
    ...,
] = (
    (
        N_("4. Sorting & Entry Ordering"),
        (
            (
                "sort",
                "name",
                "",
                N_('Sort criterion ("name", "size", "mtime", "ctime", "version", "none").'),
            ),
            (
                "unsorted",
                False,
                "",
                N_("Yield entries in raw filesystem order without sorting."),
            ),
            ("reverse", False, "", N_("Reverse the active sort order.")),
            (
                "dirs_first",
                False,
                "",
                N_("Group directories before files within each level."),
            ),
            (
                "files_first",
                False,
                "",
                N_("Group files before directories within each level."),
            ),
        ),
    ),
    (
        N_("5. Path Display, Metadata & Diagnostics"),
        (
            ("absolute", False, "", N_("Output absolute paths instead of relative paths.")),
            (
                "relative",
                False,
                "",
                N_("Prepend input search path prefix to relative paths."),
            ),
            ("print0", False, "", N_(r"Delimit paths with a NUL (\0) byte for xargs -0.")),
            (
                "list_tags",
                False,
                "",
                N_("Display identified classification tags alongside paths."),
            ),
            (
                "summary",
                False,
                "",
                N_("Print match count and tag frequency statistics to stderr."),
            ),
            (
                "exit_status",
                False,
                "",
                N_("Exit with status code 1 when zero files match."),
            ),
            (
                "permissions",
                False,
                "",
                N_("Display file type and permissions in ls -l style."),
            ),
            ("user", False, "", N_("Display file owner username or numeric UID.")),
            ("group", False, "", N_("Display file group name or numeric GID.")),
            ("inodes", False, "", N_("Display filesystem inode number (st_ino).")),
            ("device", False, "", N_("Display filesystem device number (st_dev).")),
            ("size", False, "", N_("Display file size in bytes (st_size).")),
            (
                "human_readable",
                False,
                "",
                N_("Format file sizes using binary units (KiB, MiB)."),
            ),
            ("si", False, "", N_("Format file sizes using SI metric units (kB, MB).")),
            ("du", False, "", N_("Accumulate recursive directory disk usage.")),
            (
                "mtime",
                False,
                "",
                N_("Display file last modification timestamp (st_mtime)."),
            ),
            ("ctime", False, "", N_("Display file status change timestamp (st_ctime).")),
            (
                "time_format",
                None,
                '"%Y-%m-%d %H:%M:%S"',
                N_("Custom strftime format string for timestamps."),
            ),
            (
                "classify",
                False,
                "",
                N_("Append file type indicator characters (/, *, @, =, |, >)."),
            ),
            (
                "hide_control_chars",
                False,
                "",
                N_("Replace non-printable control characters in filenames with '?'."),
            ),
            ("literal", False, "", N_("Print non-printable control characters literally.")),
            ("quote_name", False, "", N_("Enclose filenames in double quotes.")),
            (
                "locale",
                None,
                '"en_US"',
                N_('Display and translation locale override (e.g. "en_US", "de", "es").'),
            ),
        ),
    ),
)
