"""Localized help text strings and manual reference footer for `findfmt.cli.help`."""

from __future__ import annotations

from findfmt.i18n import N_, _

__all__: list[str] = []
APP_HELP: str = N_(
    "A .gitignore-aware file discovery and classification suite that locates "
    "files by content format, shebang, and MIME tag.",
)
CLI_EPILOG: str = N_(
    "Common Examples:\n"
    "  findfmt -t python                        # Find Python files\n"
    "  findfmt --shebang bash scripts/          # Find bash scripts in scripts/\n"
    "  findfmt -t python -t executable --all-tags # Files matching both tags\n"
    "  findfiles --no-hidden                    # Wrapper: exclude hidden files\n"
    "  findfmt -- -weird-name                   # Path starting with a dash\n\n"
    "Run 'findfmt --help-all' for the comprehensive manual, environment variables, "
    "and exit codes.",
)
HELP_PATHS = N_(
    "One or more directory or file paths to inspect (default: current directory).",
)
HELP_TAGS = N_(
    "Tag or comma-separated tags to match (e.g. 'python', 'yaml,json', 'executable').",
)
HELP_EXCLUDE_TAGS = N_("Tag or comma-separated tags to exclude.")
HELP_ALL_TAGS = N_(
    "Require matching files to have ALL specified tags rather than ANY tag.",
)
HELP_CLASSIFIER = N_(
    "Classification backend or comma-separated priority chain (e.g. 'identify', 'mime_guess', "
    "'infer', 'mimetype_detector', 'file_format', 'tree_magic', 'magika', 'mimetypes', "
    "'filetype', 'puremagic', 'mime_guess,infer,identify').",
)
HELP_SHEBANG = N_("Filter files whose shebang contains this interpreter or pattern.")
HELP_NO_IGNORE = N_("Do not respect .gitignore rules during traversal.")
HELP_GITIGNORE_FILE = N_(
    "Load and enforce an external gitignore file across the traversal scope.",
)
HELP_IGNORE_TYPE = N_(
    "Ignore source preset(s) to enable (repeatable or comma-separated: "
    "'gitignore', 'docker', 'eslint', 'prettier', 'npm', 'stylelint', 'helm', 'terraform', 'cf', or custom).",
)
HELP_IGNORE_FILE = N_(
    "Load and enforce an external ignore file across the traversal scope (repeatable).",
)
HELP_FROM_FILE = N_(
    "Read directory listing from a file or standard input ('-') instead of scanning filesystem.",
)
HELP_OFFLINE = N_(
    "Enforce offline extension- and filename-only identification without disk IO.",
)
HELP_ALLOW_OUTSIDE_ROOT = N_(
    "Allow --from-file paths that resolve outside the traversal root directory.",
)
HELP_HIDDEN = N_("Include hidden files and directories.")
HELP_FOLLOW_SYMLINKS = N_("Follow symbolic links during traversal.")
HELP_DIRS_ONLY = N_("List directories only, suppressing regular file entries.")
HELP_ONE_FILE_SYSTEM = N_("Confine traversal to the root filesystem device.")
HELP_MAX_DEPTH = N_("Restrict descent to a maximum directory depth level.")
HELP_FILE_LIMIT = N_("Skip directories exceeding this entry count threshold.")
HELP_PRUNE = N_("Omit empty directories and directories with zero matching files.")
HELP_PATTERN = N_(
    "Include files matching wildcard or glob pattern (supports multiple -P and '|').",
)
HELP_EXCLUDE_PATTERN = N_(
    "Exclude files matching wildcard or glob pattern (supports multiple -I and '|').",
)
HELP_IGNORE_CASE = N_("Apply case-insensitive matching across -P and -I patterns.")
HELP_MATCH_DIRS = N_(
    "Match directory names against patterns; matched dirs inherit to children.",
)
HELP_SORT = N_("Sort files by criteria: name, version, time (mtime), ctime, size, none.")
HELP_REVERSE = N_("Invert the active sort order.")
HELP_UNSORTED = N_(
    "Do not sort entries; yield files in raw filesystem order (equivalent to --sort=none).",
)
HELP_DIRS_FIRST = N_("List directories before files within each directory level.")
HELP_FILES_FIRST = N_("List files before directories within each directory level.")
HELP_FORMAT = N_(
    "Output format (text, json, jsonl, yaml, ipynb, csv, csv-table, tsv, "
    "markdown, md, rst, table, tree, xml, html, ndjson).",
)
HELP_JSON = N_(
    "Output structured JSON representation of the file tree and classifications "
    "(equivalent to --format json).",
)
HELP_XML = N_("Output directory tree as an XML document (equivalent to --format xml).")
HELP_HTML = N_(
    "Output directory tree as an HTML document with HTTP reference hyperlinks.",
)
HELP_INTRO = N_(
    "Read and insert contents of specified HTML fragment file prior to directory listing.",
)
HELP_OUTRO = N_(
    "Read and insert contents of specified HTML fragment file after directory listing.",
)
HELP_TITLE = N_(
    "Set title and <h1> heading for HTML document output (default: 'Directory Tree').",
)
HELP_NO_LINKS = N_(
    "Suppress hyperlink anchors in HTML document output, rendering plain text paths.",
)
HELP_HYPERLINK = N_(
    "Wrap paths in standard OSC 8 clickable terminal hyperlink escape sequences.",
)
HELP_HYPERLINK_SCHEMA = N_(
    "URI schema for terminal hyperlinks (defaults to 'file://', e.g. "
    "'vscode://file/', 'cursor://file/', 'subl://').",
)
HELP_HYPERLINK_AUTHORITY = N_(
    "URI authority component for terminal hyperlinks (e.g. 'localhost' or remote hostname).",
)
HELP_OUTPUT = N_("Send command output directly to a file rather than standard output.")
HELP_TREE = N_(
    "Render output in a hierarchical directory tree (equivalent to --format tree).",
)
HELP_TABLE_STYLE = N_(
    "Border style for table, csv-table, or rst output (e.g. rounded, simple, "
    "minimal, double, heavy, markdown, ascii, cp437, square, grid).",
)
HELP_CSV_SAFE = N_(
    "Prefix formula trigger characters (=, +, -, @, TAB, CR) in CSV/TSV cells "
    "with a single quote to prevent spreadsheet formula injection.",
)
HELP_PAGER = N_("Enable or disable interactive paging (defaults to auto-paging on TTY).")
HELP_NO_INDENT = N_(
    "Do not print indentation lines in tree format and strip extraneous whitespace in structured formats.",
)
HELP_ANSI_LINES = N_(
    "Use ANSI/VT100 alternate character set line drawing escapes for tree indentation lines.",
)
HELP_CP437 = N_(
    "Use CP437 (IBM-PC) console graphics characters for tree indentation lines.",
)
HELP_COLOR = N_(
    "Force enable or disable ANSI color output (defaults to auto-detection with NO_COLOR compliance).",
)
HELP_ABSOLUTE = N_(
    "Output absolute paths rather than paths relative to the traversal root.",
)
HELP_RELATIVE = N_(
    "Prepend input search path prefix to relative output paths rather than stripping the root.",
)
HELP_PRINT0 = N_(r"Delimit path outputs with a NUL (\0) character instead of a newline.")
HELP_LIST_TAGS = N_("Display identified tags alongside each matched path.")
HELP_SUMMARY = N_("Print summary match statistics to stderr.")
HELP_EXIT_STATUS = N_("Exit with status code 1 if no matching files are found.")
HELP_PERMISSIONS = N_(
    "Print file type and permissions in standard ls -l format (e.g. -rw-r--r--).",
)
HELP_USER = N_(
    "Print the username, or UID if username is unavailable, of the file owner.",
)
HELP_GROUP = N_(
    "Print the group name, or GID if group name is unavailable, of the file group.",
)
HELP_INODES = N_("Print filesystem inode number (st_ino).")
HELP_DEVICE = N_("Print filesystem device number (st_dev).")
HELP_SIZE = N_("Print file size in bytes.")
HELP_HUMAN_READABLE = N_(
    "Print file sizes in human-readable binary format (e.g. 1KiB, 234MiB, 2GiB).",
)
HELP_SI = N_(
    "Print file sizes in human-readable SI metric format (e.g. 1kB, 234MB, 2GB).",
)
HELP_DU = N_(
    "Report directory size as the recursive sum of all child files and subdirectories.",
)
HELP_MTIME = N_("Print the date and time of the last modification (st_mtime).")
HELP_CTIME = N_("Print the date and time of the last status change (st_ctime).")
HELP_TIME_FORMAT = N_(
    "Specify date and time output format string (strftime syntax; implies -D unless --ctime).",
)
HELP_CLASSIFY = N_(
    "Append file type indicator to filenames (* for executable, / for directory, "
    "@ for symlink, = for socket, | for FIFO, > for door).",
)
HELP_HIDE_CONTROL_CHARS = N_(
    "Replace non-printable control characters in filenames with '?'.",
)
HELP_LITERAL = N_(
    "Print non-printable control characters literally as raw bytes without masking.",
)
HELP_QUOTE_NAME = N_(
    "Enclose filenames in double quotes, escaping embedded quotes and backslashes.",
)
HELP_KNOWN_TAGS = N_(
    "List all known classification tags supported by the engine and exit.",
)
HELP_VERBOSE = N_("Include extended runtime diagnostics when used with --version.")
HELP_DIAGNOSTICS = N_("Display runtime environment diagnostics and exit.")
HELP_VERSION = N_("Display the version of findfmt and exit.")
HELP_HELP_ALL = N_(
    "Display comprehensive help reference including environment variables, exit codes, and examples.",
)
HELP_CONFIG = N_("Path to custom configuration file overriding defaults.")
HELP_NO_CONFIG = N_("Suppress loading any configuration file.")
HELP_SHOW_CONFIG = N_("Display resolved configuration settings and exit.")
HELP_GENERATE_CONFIG = N_(
    "Output an annotated reference TOML configuration to stdout and exit.",
)
HELP_LOCALE = N_(
    "Explicitly set locale for translations and display (e.g. 'en_US', 'es', 'C').",
)
_DEFAULT_PANEL = N_("Help & Diagnostics")
_PANEL_ORDER: tuple[str, ...] = (
    N_("Tag Filtering"),
    N_("Traversal Controls"),
    N_("Output Formatting"),
    _DEFAULT_PANEL,
)


def get_manual_footer() -> str:
    """Return the localized comprehensive manual footer sections."""
    wrappers = _(
        "Command Wrappers:\n"
        "  findfiles [PATHS...]          Equivalent to findfmt --hidden\n"
        "  findfilemime [PATHS...]       Equivalent to findfmt --hidden --list-tags\n"
        "  findfilefmt [TAG] [PATHS...]  Equivalent to findfmt --hidden --tag TAG\n"
        "  findshebang [INTERP]...       Equivalent to findfmt --hidden --shebang INTERPRETER\n"
        "  findfmt0 [PATHS...]           Equivalent to findfmt --hidden --print0\n"
        "  findsummary [PATHS...]        Equivalent to findfmt --hidden --summary",
    )
    terminator = _(
        "POSIX Double-Dash (--) Terminator:\n"
        "  Arguments following '--' are treated strictly as positional paths:\n"
        "  $ findfmt -- -hyphen-dir/\n"
        "  $ findfilefmt python -- -weird-name/",
    )
    env_vars = _(
        "Environment Variables:\n"
        "  NO_COLOR                      When set, suppresses colored output (https://no-color.org).\n"
        "  CLICOLOR                      When set to 0, suppresses ANSI colors; 1 enables colors.\n"
        "  CLICOLOR_FORCE                When non-zero, forces color output even when piped.\n"
        "  FINDFMT_CONFIG                Path to custom configuration file overriding defaults.",
    )
    exit_codes = _(
        "Exit Codes:\n"
        "  0                             Success, even when no files match (see --exit-status).\n"
        "  1                             Runtime error, or no matches with --exit-status.\n"
        "  2                             Invalid command-line usage, options, or config file.\n"
        "  130                           Interrupted by SIGINT (Ctrl+C).",
    )
    examples = _(
        "Workflow Examples:\n"
        "  $ findfmt -t python                     # Find Python files in current repository\n"
        "  $ findfmt --shebang bash scripts/       # Find bash scripts in scripts/\n"
        "  $ findfmt -t python -t executable --all-tags  # Require BOTH tags\n"
        "  $ findfiles --no-hidden                 # Traverse files without hidden files\n"
        "  $ findfilefmt json                      # Shortcut: find JSON files\n"
        "  $ findshebang python                    # Shortcut: find Python shebang scripts\n"
        "  $ findfmt0 -t python | xargs -0 flake8  # Pipe NUL-delimited paths safely\n"
        "  $ findsummary                           # Print summary match statistics to stderr",
    )
    return f"{wrappers}\n\n{terminator}\n\n{env_vars}\n\n{exit_codes}\n\n{examples}\n"
