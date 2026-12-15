"""Annotated reference TOML section metadata for ``findfmt --generate-config`` (#310)."""

from __future__ import annotations

__all__ = ["REFERENCE_SECTIONS"]
# Each entry is (key, concrete_default_or_none, example_toml_when_none, description).
REFERENCE_SECTIONS: tuple[
    tuple[str, tuple[tuple[str, object, str, str], ...]],
    ...,
] = (
    (
        "1. Output Serialization & Styling",
        (
            (
                "format",
                "text",
                "",
                "Output format (text, table, tree, json, jsonl, yaml, ipynb, csv, tsv, etc.).",
            ),
            (
                "table_style",
                None,
                '"rounded"',
                "Table border style (rounded, simple, minimal, double, heavy, markdown, ascii).",
            ),
            (
                "color",
                "auto",
                "",
                'ANSI color policy ("auto", "always", "never", or boolean).',
            ),
            (
                "pager",
                "auto",
                "",
                'Terminal paging policy ("auto", "always", "never", or boolean).',
            ),
            (
                "no_indent",
                False,
                "",
                "Omit tree branch lines and strip whitespace in structured formats.",
            ),
            (
                "ansi_lines",
                False,
                "",
                "Use ANSI/VT100 line-drawing escapes for tree indentation lines.",
            ),
            (
                "cp437",
                False,
                "",
                "Use CP437 console graphics characters for tree indentation lines.",
            ),
            (
                "csv_safe",
                False,
                "",
                "Prefix formula triggers in CSV/TSV cells with a single quote.",
            ),
            (
                "html",
                None,
                '"https://example.com"',
                "Render HTML5 output with hyperlinks prefixed by BASEHREF.",
            ),
            (
                "title",
                None,
                '"Directory Tree"',
                "Custom <title> and <h1> heading for HTML document output.",
            ),
            (
                "no_links",
                False,
                "",
                "Suppress hyperlink anchors in HTML output, rendering plain paths.",
            ),
            (
                "hyperlink",
                False,
                "",
                "Wrap paths in OSC 8 clickable terminal hyperlink escape sequences.",
            ),
            (
                "hyperlink_schema",
                "file://",
                "",
                "URI schema prefix for terminal hyperlinks (e.g. vscode://file/).",
            ),
            (
                "hyperlink_authority",
                None,
                '"localhost"',
                "Optional authority or hostname component for terminal hyperlinks.",
            ),
        ),
    ),
    (
        "2. Traversal Scope & Boundaries",
        (
            (
                "hidden",
                False,
                "",
                "Include dotfiles and hidden directories in traversal.",
            ),
            (
                "ignore",
                True,
                "",
                "Respect .gitignore and global gitignore rules (false disables).",
            ),
            (
                "gitignore_file",
                None,
                '".gitignore"',
                "External .gitignore file path applied across the traversal scope.",
            ),
            (
                "ignore_types",
                [],
                "",
                (
                    "Ignore source preset(s) to enable "
                    '(e.g. ["docker", "eslint", "prettier", "npm", "stylelint", "helm", "terraform", "cf"]).'
                ),
            ),
            (
                "ignore_files",
                [],
                "",
                'External ignore file path(s) applied across the traversal scope (e.g. [".dockerignore"]).',
            ),
            ("follow_symlinks", False, "", "Follow symbolic links during traversal."),
            (
                "dirs_only",
                False,
                "",
                "Emit directories only and suppress regular files.",
            ),
            (
                "one_file_system",
                False,
                "",
                "Confine traversal to the starting directory filesystem device.",
            ),
            (
                "max_depth",
                None,
                "3",
                "Maximum directory descent depth limit (non-negative integer).",
            ),
            (
                "file_limit",
                None,
                "1000",
                "Skip directories containing more than this number of entries.",
            ),
            ("prune", False, "", "Omit directories containing zero matching items."),
            (
                "allow_outside_root",
                False,
                "",
                "Allow --from-file paths that resolve outside the traversal root.",
            ),
        ),
    ),
    (
        "3. Tag, Pattern & Shebang Filtering",
        (
            (
                "classifier",
                ["identify"],
                "",
                (
                    "Classification backend or priority chain "
                    '(e.g. ["mime_guess", "infer", "mimetype_detector", "file_format", '
                    '"tree_magic", "magika", "mimetypes", "filetype", "puremagic", "identify"]).'
                ),
            ),
            (
                "tags",
                [],
                "",
                'Default classification tags to include (e.g. ["python"]).',
            ),
            (
                "exclude_tags",
                [],
                "",
                'Classification tags to exclude (e.g. ["binary"]).',
            ),
            (
                "all_tags",
                False,
                "",
                "Require matching files to have ALL specified tags instead of ANY.",
            ),
            ("pattern", [], "", 'Wildcard filename include patterns (e.g. ["*.py"]).'),
            (
                "exclude_pattern",
                [],
                "",
                'Wildcard filename exclude patterns (e.g. ["*_pb2.py"]).',
            ),
            ("ignore_case", False, "", "Apply case-insensitive glob pattern matching."),
            (
                "match_dirs",
                False,
                "",
                "Match directory names against patterns and inherit to children.",
            ),
            (
                "shebang",
                None,
                '"python"',
                "Filter files whose #! shebang contains this interpreter pattern.",
            ),
        ),
    ),
    (
        "4. Sorting & Entry Ordering",
        (
            (
                "sort",
                "name",
                "",
                'Sort criterion ("name", "size", "mtime", "ctime", "version", "none").',
            ),
            (
                "unsorted",
                False,
                "",
                "Yield entries in raw filesystem order without sorting.",
            ),
            ("reverse", False, "", "Reverse the active sort order."),
            (
                "dirs_first",
                False,
                "",
                "Group directories before files within each level.",
            ),
            (
                "files_first",
                False,
                "",
                "Group files before directories within each level.",
            ),
        ),
    ),
    (
        "5. Path Display, Metadata & Diagnostics",
        (
            ("absolute", False, "", "Output absolute paths instead of relative paths."),
            (
                "relative",
                False,
                "",
                "Prepend input search path prefix to relative paths.",
            ),
            ("print0", False, "", r"Delimit paths with a NUL (\0) byte for xargs -0."),
            (
                "list_tags",
                False,
                "",
                "Display identified classification tags alongside paths.",
            ),
            (
                "summary",
                False,
                "",
                "Print match count and tag frequency statistics to stderr.",
            ),
            (
                "exit_status",
                False,
                "",
                "Exit with status code 1 when zero files match.",
            ),
            (
                "permissions",
                False,
                "",
                "Display file type and permissions in ls -l style.",
            ),
            ("user", False, "", "Display file owner username or numeric UID."),
            ("group", False, "", "Display file group name or numeric GID."),
            ("inodes", False, "", "Display filesystem inode number (st_ino)."),
            ("device", False, "", "Display filesystem device number (st_dev)."),
            ("size", False, "", "Display file size in bytes (st_size)."),
            (
                "human_readable",
                False,
                "",
                "Format file sizes using binary units (KiB, MiB).",
            ),
            ("si", False, "", "Format file sizes using SI metric units (kB, MB)."),
            ("du", False, "", "Accumulate recursive directory disk usage."),
            (
                "mtime",
                False,
                "",
                "Display file last modification timestamp (st_mtime).",
            ),
            ("ctime", False, "", "Display file status change timestamp (st_ctime)."),
            (
                "time_format",
                None,
                '"%Y-%m-%d %H:%M:%S"',
                "Custom strftime format string for timestamps.",
            ),
            (
                "classify",
                False,
                "",
                "Append file type indicator characters (/, *, @, =, |, >).",
            ),
            (
                "hide_control_chars",
                False,
                "",
                "Replace non-printable control characters in filenames with '?'.",
            ),
            ("literal", False, "", "Print non-printable control characters literally."),
            ("quote_name", False, "", "Enclose filenames in double quotes."),
            (
                "locale",
                None,
                '"en_US"',
                'Display and translation locale override (e.g. "en_US", "de", "es").',
            ),
        ),
    ),
)
