"""Annotated reference TOML section metadata for ``findfmt --generate-config`` (#310)."""

from __future__ import annotations

from findfmt.cli._config_reference_sections_tail import ORDER_AND_DISPLAY_SECTIONS
from findfmt.i18n import N_

__all__ = ["REFERENCE_SECTIONS"]
# Each entry is (key, concrete_default_or_none, example_toml_when_none, description).
_CORE_SECTIONS: tuple[
    tuple[str, tuple[tuple[str, object, str, str], ...]],
    ...,
] = (
    (
        N_("1. Output Serialization & Styling"),
        (
            (
                "format",
                "text",
                "",
                N_("Output format (text, table, tree, json, jsonl, yaml, ipynb, csv, tsv, etc.)."),
            ),
            (
                "table_style",
                None,
                '"rounded"',
                N_("Table border style (rounded, simple, minimal, double, heavy, markdown, ascii)."),
            ),
            (
                "color",
                "auto",
                "",
                N_('ANSI color policy ("auto", "always", "never", or boolean).'),
            ),
            (
                "pager",
                "auto",
                "",
                N_('Terminal paging policy ("auto", "always", "never", or boolean).'),
            ),
            (
                "no_indent",
                False,
                "",
                N_("Omit tree branch lines and strip whitespace in structured formats."),
            ),
            (
                "ansi_lines",
                False,
                "",
                N_("Use ANSI/VT100 line-drawing escapes for tree indentation lines."),
            ),
            (
                "cp437",
                False,
                "",
                N_("Use CP437 console graphics characters for tree indentation lines."),
            ),
            (
                "csv_safe",
                False,
                "",
                N_("Prefix formula triggers in CSV/TSV cells with a single quote."),
            ),
            (
                "html",
                None,
                '"https://example.com"',
                N_("Render HTML5 output with hyperlinks prefixed by BASEHREF."),
            ),
            (
                "title",
                None,
                '"Directory Tree"',
                N_("Custom <title> and <h1> heading for HTML document output."),
            ),
            (
                "no_links",
                False,
                "",
                N_("Suppress hyperlink anchors in HTML output, rendering plain paths."),
            ),
            (
                "hyperlink",
                False,
                "",
                N_("Wrap paths in OSC 8 clickable terminal hyperlink escape sequences."),
            ),
            (
                "hyperlink_schema",
                "file://",
                "",
                N_("URI schema prefix for terminal hyperlinks (e.g. vscode://file/)."),
            ),
            (
                "hyperlink_authority",
                None,
                '"localhost"',
                N_("Optional authority or hostname component for terminal hyperlinks."),
            ),
        ),
    ),
    (
        N_("2. Traversal Scope & Boundaries"),
        (
            (
                "hidden",
                False,
                "",
                N_("Include dotfiles and hidden directories in traversal."),
            ),
            (
                "ignore",
                True,
                "",
                N_("Respect .gitignore and global gitignore rules (false disables)."),
            ),
            (
                "gitignore_file",
                None,
                '".gitignore"',
                N_("External .gitignore file path applied across the traversal scope."),
            ),
            (
                "ignore_types",
                [],
                "",
                N_(
                    "Ignore source preset(s) to enable "
                    '(e.g. ["docker", "eslint", "prettier", "npm", "stylelint", "helm", "terraform", "cf"]).',
                ),
            ),
            (
                "ignore_files",
                [],
                "",
                N_(
                    "External ignore file path(s) applied across the traversal scope "
                    '(e.g. [".dockerignore"]).',
                ),
            ),
            ("follow_symlinks", False, "", N_("Follow symbolic links during traversal.")),
            (
                "dirs_only",
                False,
                "",
                N_("Emit directories only and suppress regular files."),
            ),
            (
                "one_file_system",
                False,
                "",
                N_("Confine traversal to the starting directory filesystem device."),
            ),
            (
                "max_depth",
                None,
                "3",
                N_("Maximum directory descent depth limit (non-negative integer)."),
            ),
            (
                "file_limit",
                None,
                "1000",
                N_("Skip directories containing more than this number of entries."),
            ),
            ("prune", False, "", N_("Omit directories containing zero matching items.")),
            (
                "allow_outside_root",
                False,
                "",
                N_("Allow --from-file paths that resolve outside the traversal root."),
            ),
        ),
    ),
    (
        N_("3. Tag, Pattern & Shebang Filtering"),
        (
            (
                "classifier",
                ["identify"],
                "",
                N_(
                    "Classification backend or priority chain "
                    '(e.g. ["mime_guess", "infer", "mimetype_detector", "file_format", '
                    '"tree_magic", "magika", "mimetypes", "filetype", "puremagic", "identify"]).',
                ),
            ),
            (
                "tags",
                [],
                "",
                N_('Default classification tags to include (e.g. ["python"]).'),
            ),
            (
                "exclude_tags",
                [],
                "",
                N_('Classification tags to exclude (e.g. ["binary"]).'),
            ),
            (
                "all_tags",
                False,
                "",
                N_("Require matching files to have ALL specified tags instead of ANY."),
            ),
            ("pattern", [], "", N_('Wildcard filename include patterns (e.g. ["*.py"]).')),
            (
                "exclude_pattern",
                [],
                "",
                N_('Wildcard filename exclude patterns (e.g. ["*_pb2.py"]).'),
            ),
            ("ignore_case", False, "", N_("Apply case-insensitive glob pattern matching.")),
            (
                "match_dirs",
                False,
                "",
                N_("Match directory names against patterns and inherit to children."),
            ),
            (
                "shebang",
                None,
                '"python"',
                N_("Filter files whose #! shebang contains this interpreter pattern."),
            ),
        ),
    ),
)
REFERENCE_SECTIONS: tuple[
    tuple[str, tuple[tuple[str, object, str, str], ...]],
    ...,
] = (*_CORE_SECTIONS, *ORDER_AND_DISPLAY_SECTIONS)
