# CLI Reference

`findfmt` provides a Unix-style command-line interface with options for tagging, filtering, and output
formatting.

## 1. Synopsis

```{typer} findfmt.cli:app
:prog: findfmt
:builders: latex=text:latexpdf=text:texinfo=text:qthelp=text:devhelp=text:htmlhelp=text
```

## 2. Description

`findfmt` is a high-performance, `.gitignore`-aware file discovery and classification suite. It locates files
by content format, shebang, and MIME tag rather than relying strictly on file extensions, producing clean,
sorted relative paths ready for Unix pipelines and interactive terminal review.

## 3. Options

### 3.1. Tag Filtering

`-t, --type, --tag TAG` : Filter files by tag (e.g. `python`, `yaml`, `json`, `shell`, `executable`). Can be
specified multiple times or comma-separated (`-t python,shell`).

`-e, --exclude, --exclude-tag TAG` : Exclude files matching this tag.

`--all-tags / --no-all-tags` : Require matching files to contain **all** specified include tags rather than at
least one (`--no-all-tags` disables this requirement).

`--classifier BACKEND` : Select the file classification backend or ordered fallback priority chain (default:
`identify`). Accepts a single backend name (`--classifier mime_guess`), a comma-separated chain
(`--classifier mime_guess,identify`), or repeated `--classifier` flags
(`--classifier mime_guess --classifier identify`):

- `identify` (default): Full content-aware classification combining filename/extension tables, non-blocking
  header sniffing (`text` vs. `binary`), `#!` shebang interpreter extraction, and `mimetypes` `mime:<type>`
  enrichment.
- `mime_guess` (alias `mime-guess`): Zero-I/O, deterministic compile-time extension lookup powered natively in
  Rust (`findfmt._rust_ext`) by the `mime_guess` crate. Resolves trailing file extensions entirely inside
  `GIL`-released Rust traversal and batch classification (`51,008 files/s` on the `12,000`-file medium
  benchmark tier) without opening candidate files or bridging to Python's `mimetypes._db`, producing identical
  `MIME` mappings across Linux, macOS, and Windows (for example, `.rs` -> `text/x-rust`, `.json` ->
  `application/json`, `.png` -> `image/png`, `.py` -> `text/plain`). Emits structural tags (`file`,
  `executable`/`non-executable`, `symlink`) alongside `mime:<type>` and top-level media tags (`text`, `image`,
  `application`, etc.) with `shebang=None`. When native extensions are disabled (`FINDFMT_NO_EXTENSIONS=1`) or
  unavailable (`HATCH_MATURIN_DISABLE=1` pure-Python wheel), `mime_guess` automatically falls back to Python's
  standard library `mimetypes` backend (`src/findfmt/_fallback.py`).
- `infer`: Rapid zero-`C`-dependency magic-number signature backend powered natively in Rust
  (`findfmt._rust_ext`) by the `infer` crate (`32,028 files/s` vs. `8,050 files/s` for pure-Python `filetype`
  on the `8,101`-file medium streaming tag benchmark — a **3.98x** speedup). In native built-in chains,
  inspects up to `8192` bytes from `findfmt_rs`'s single `GIL`-released non-blocking `O_NONBLOCK` + `fstat`
  regular-file header read (never blocking on `FIFO` pipes, making zero `FFI` calls to Python's
  `mimetypes._db`, and sharing that single cached header read with `identify` when `infer` misses on
  plain-text files in chains such as `--classifier infer,identify` or
  `--classifier mime_guess,infer,identify`; in mixed chains with Python-only classifiers or custom hooks,
  Python reads the bounded header and delegates signature matching to `GIL`-released `infer_buffer_rs`). Emits
  structural tags (`file`, `executable`/`non-executable`, `symlink`), `binary` (or `text` for `text/*`
  signatures such as `HTML`/`XML`), the matched format extension tag (such as `png`, `pdf`, `zip`, or `wasm`),
  `mime:<type>`, and the top-level media tag (`shebang=None`; in chains followed by `identify` such as
  `infer,identify`, unmatched `#!` scripts fall through to `identify` rather than matching `infer`'s `sh`
  rule). When native extensions are disabled (`FINDFMT_NO_EXTENSIONS=1`) or unavailable
  (`HATCH_MATURIN_DISABLE=1` pure-Python wheel), `infer` falls back to `filetype` when installed, or cleanly
  degrades to `identify` (standalone) / pass-through (chained) on zero-extra pure-Python installs.
- `mimetype_detector` (alias `mimetype-detector`; default Cargo feature `classifier-mimetype-detector`):
  Bounded `3072`-byte (`3 KiB`) header-tree `MIME` backend powered in Rust by zero-dependency
  `mimetype-detector` (~570 formats). Reuses `findfmt_rs`'s non-blocking `O_NONBLOCK` + `fstat` regular-file
  header read with the `GIL` released, strips `; charset=...` parameters, emits normalized extension tags,
  `mime:<type>`, and parent `mime:<parent>` lineage tags (such as `mime:application/zip` for compact `.docx`),
  and treats generic `text/plain` / `application/octet-stream` outputs as unmatched. Falls back to `puremagic`
  when native extensions are disabled (`FINDFMT_NO_EXTENSIONS=1`) and `puremagic` is installed on Python
  `>=3.12`, or degrades cleanly to `identify` (standalone) / pass-through (chained).
- `file_format` (alias `file-format`; default Cargo feature `classifier-file-format`): Deep container and
  magic-signature backend powered in Rust by zero-dependency `file-format` (`reader-cfb`, `reader-ebml`,
  `reader-exe`, `reader-mp4`, `reader-pdf`, `reader-txt`, `reader-xml`, `reader-zip`). Verifies regular-file
  status via `O_NONBLOCK` + `fstat` before random-access container inspection with the `GIL` released,
  accurately disambiguating `.docx` (even with `>3 KiB` leading entries; `file-format` inspects up to `1,024`
  `ZIP` central-directory entries before falling back to `application/zip`), `.xlsx`, `.epub`, `.mkv`
  (`Matroska`), `.pdf`, legacy `CFB` `.doc`/`.xls`, and generic `.zip` while treating generic `text/plain` /
  `application/octet-stream` / empty outputs as unmatched and delegating to `puremagic` (or `identify` /
  pass-through) when native extensions are inactive.
- `tree_magic` (aliases `tree-magic`, `tree_magic_mini`, `tree-magic-mini`; opt-in Cargo feature
  `classifier-tree-magic`): Subclass-aware `FreeDesktop` `shared-mime-info` hierarchy backend powered in Rust
  by `tree_magic_mini`. Walks the directed `MIME` subclass graph (for example, `text/plain` ->
  `application/xml` -> `image/svg+xml` or `application/xhtml+xml`) across up to `8192` bytes from
  `findfmt_rs`'s non-blocking `O_NONBLOCK` + `fstat` regular-file header read in native chains (or via
  `GIL`-released `tree_magic_buffer_rs` in mixed chains). Sets `FileInfo.mime_type` to the most specific
  matched subtype and enriches `tags` with structural tags (`file`, `executable`/`non-executable`, `symlink`),
  `text` (when the matched `MIME` or any ancestor has `text/*` lineage) or `binary`, `mime:<detected>`,
  ancestor `mime:<parent>` tags (such as `mime:application/xml` and `mime:text/plain` for `SVG`/`XHTML`), and
  primary media tags (`shebang=None`), while treating generic base fallbacks (`text/plain`,
  `application/octet-stream`) as unmatched so plain-text source files and unrecognized binaries fall through
  to downstream stages (`--classifier tree_magic,infer,identify`). Loads the host's `FreeDesktop`
  `shared-mime-info` database at runtime from `TREE_MAGIC_DIR` or `XDG` data directories
  (`/usr/local/share/mime`, `/usr/share/mime`, `$XDG_DATA_HOME/mime`, and `/opt/homebrew/share/mime` on macOS)
  so default `MIT` wheels never bundle the `GPL-2.0-or-later` `tree_magic_db` crate. When
  `classifier-tree-magic` is not compiled in, `FINDFMT_NO_EXTENSIONS=1` is set, or no valid host
  `shared-mime-info` database is present (common on Windows and vanilla macOS), `findfmt` emits a localized
  warning to `stderr` (and reports status in `findfmt --diagnostics`), falling back to `identify` when
  standalone or skipping to the next stage in chains.
- `mimetypes`: Zero-content-I/O extension lookup backed by Python's standard library `mimetypes` database
  (mirrored into GIL-released Rust maps when `findfmt._rust_ext` is active, and used directly in pure-Python
  fallback mode). Emits structural tags (`file`, `executable`/`non-executable`, `symlink`) alongside
  `mime:<type>` and top-level media tags (such as `text` or `image`) without opening or reading file bytes.
  When chained ahead of `identify` (`--classifier mimetypes,identify`), files with recognized extensions
  short-circuit immediately without disk reads while paths without a recognized extension fall through to
  `identify`.
- `filetype` (optional `[filetype]` extra: `pip install 'findfmt[filetype]'`): Pure-Python magic-number
  signature backend powered by the `filetype` library. Inspects up to `8192` bytes from `findfmt`'s
  non-blocking `O_NONBLOCK` + `fstat` regular-file header buffer (never hanging on `FIFO` pipes, and reusing
  that cached read without reopening the file when `filetype` runs before `identify` in built-in chains).
  Emits structural tags (`file`, `executable`/`non-executable`, `symlink`), `binary`, the matched format
  extension tag (such as `png`, `pdf`, `zip`, or `gz`), `mime:<type>`, and the top-level media tag (such as
  `image`, `audio`, `video`, `font`, or `application`). Unmatched files (such as plain-text source files) fall
  through to subsequent stages in chains like `--classifier mimetypes,filetype,identify` or
  `--classifier filetype,identify`.
- `puremagic` (optional `[puremagic]` extra on Python `>=3.12`: `pip install 'findfmt[puremagic]'`):
  Pure-Python deep magic-signature and container backend powered by `puremagic` v2.1+. Verifies regular-file
  status via non-blocking `O_NONBLOCK` + `fstat` before inspecting header/footer signatures and deep container
  members (such as `.docx`, `.xlsx`, `.pptx`, `.odt`, `.apk`, `.jar`, legacy `CFBF` `.doc`/`.xls`, `JSON`, and
  Python/text streams), never hanging on `FIFO` pipes. Emits structural tags (`file`,
  `executable`/`non-executable`, `symlink`), `text` or `binary`, normalized extension tags (such as `docx`,
  `apk`, `png`, or `json`), `mime:<type>`, and `<media_type>`. Set `PUREMAGIC_DEEPSCAN=0` in the environment
  to restrict `puremagic` to shallow header/footer table matching without invoking deep container or text
  scanners. Deep container scanning also falls back automatically to shallow stream matching when
  `/proc/self/fd` is unavailable and a file exceeds `32 MiB`, when staging fails, or when a `ZIP` archive
  exceeds safety bounds (`65,536` entries or `16 MiB` inspected metadata members), which can yield generic
  archive tags instead of inner container tags.

```{warning}
**`mime_guess`, `infer`, `mimetype_detector`, `file_format`, `tree_magic`, `mimetypes`, `filetype`, & `puremagic` Trade-Offs**:
1. **Discovery metadata vs. untrusted upload validation**: Classifier outputs are intended for file discovery
   and are not a security boundary for untrusted uploads. `mime_guess` and `mimetypes` never inspect file bytes
   (so an executable renamed to `.jpg` resolves as `image/jpeg`, and an extension-first chain such as
   `mime_guess,infer` stops before `infer` runs), standalone `infer` (when `filetype` is absent) and
   `tree_magic` degrade to `identify` when unavailable, standalone `mimetype_detector` and `file_format`
   delegate to `puremagic` on Python `>=3.12` (online) when native hooks are unavailable and degrade to
   `identify` only when `puremagic` is also unavailable (or in `--offline` mode), and leading magic bytes do
   not validate full file payloads. Validate untrusted inputs with dedicated format parsers.
2. **Static determinism vs. OS-registry overrides (`mime_guess` vs. `mimetypes`)**: Rust `mime_guess` uses a
   fixed compile-time lookup table that guarantees identical mappings across Linux, macOS, and Windows, so
   runtime `mimetypes.add_type()` calls in Python do not affect native `mime_guess` unless layered via a Tier 4
   custom classifier (`register_classifier`) or chained ahead of `mimetypes` (`--classifier mime_guess,mimetypes`
   for unmapped extensions). Conversely, Python's `mimetypes` module merges host operating system `MIME` files
   and Windows Registry entries into its lookup tables and honors runtime `mimetypes.add_type()` registrations
   (native traversal snapshots these mappings when its iterator initializes, so registrations made afterward
   apply to subsequent traversals rather than the active traversal).
3. **Plain-text `#!` scripts & source-code dialects (`mime_guess`, `infer`, `tree_magic`, `mimetypes`,
   `filetype`, & `puremagic`)**: None of `mime_guess`, `infer`, `tree_magic`, `mimetypes`, `filetype`, or
   `puremagic` extracts `#!` shebang interpreter lines directly (`shebang=None`, except when standalone `infer`
   or `tree_magic` degrades to `identify`). Use default `identify` when `#!` interpreter extraction and `identify`
   language tags are required across every plain-text file, or `--classifier infer,identify` to pair binary
   magic-number detection with `identify` fallthrough on plain-text files without `HTML`/`XML` magic headers:
   any stage matched earlier in a chain short-circuits before `identify` runs (for example, `infer` matches
   leading `HTML`/`XML` signatures directly, host `shared-mime-info` rules in `tree_magic` match `#!` script
   magic headers with `shebang=None`, `mime_guess,infer,identify` resolves known extensions like `.py` in
   `mime_guess` with `shebang=None`, and `puremagic`'s default text/`JSON`/Python deep scanners match text
   streams unless `PUREMAGIC_DEEPSCAN=0` is set).
4. **Shallow header envelopes vs. deep container scanning (`mimetype_detector`, `infer`, `tree_magic`, &
   `filetype` vs. `file_format` & `puremagic`)**: Bounded-header backends inspect only leading file bytes
   (`3072` bytes for `mimetype_detector`; `8192` bytes for `infer`, opt-in `tree_magic`, and optional
   pure-Python `filetype`), so archive-wrapped formats whose distinguishing entries sit past the inspected
   header window stop at generic container envelopes (`application/zip` for `>3 KiB` padded `.docx`/`.xlsx`).
   For random-access container disambiguation across `ZIP` (`OOXML`, `ODF`, `EPUB`) and `CFB` (`.doc`/`.xls`)
   envelopes, use default native Rust `file_format` (`#812`, `GIL`-released `O_NONBLOCK` + `fstat` readers,
   falling back to optional pure-Python `puremagic` on Python `>=3.12`), and place `file_format` before
   `mimetype_detector` or `infer` in multi-stage chains (`--classifier file_format,mimetype_detector,identify`)
   so shallow `application/zip` matches do not short-circuit deep container detection.
5. **Host `FreeDesktop` database & `GPL` licensing boundary (`tree_magic`)**: `tree_magic_mini` splits the
   compiled `FreeDesktop` magic database into a separate `GPL-2.0-or-later` crate (`tree_magic_db`, enabled via
   `tree_magic_mini/with-gpl-data`). Because `findfmt` is distributed under the `MIT` license and enforces a
   permissive-only dependency policy (`findfmt_rs/deny.toml`), `findfmt` never enables `with-gpl-data` or
   bundles `tree_magic_db` into wheels; instead, source builds opting into
   `--features classifier-tree-magic` load host `shared-mime-info` files dynamically at runtime (any downstream
   distributor who patches in `tree_magic_db` assumes `GPL-2.0-or-later` copyleft obligations for the resulting
   binary).
```

`--shebang INTERPRETER` : Filter files whose shebang line contains the specified interpreter name or
substring.

### 3.2. Traversal Controls

`-d, --dirs-only` : List directories only, suppressing regular file entries.

`-l, --follow-links, --follow-symlinks / --no-follow-links, --no-follow-symlinks` (alias:
`--symlinks / --no-symlinks`) : Follow symbolic links during traversal and classify target file contents (with
cycle and loop detection). By default, symbolic links are emitted as link entries without descending into
symlinked directories or reading link targets.

`-x, --one-file-system` : Confine traversal to the filesystem device of the starting directory.

`-L, --max-depth LEVEL` : Restrict directory traversal descent to a maximum depth level.

`--filelimit LIMIT` : Skip directories whose immediate child entry count exceeds this threshold.

`--prune` : Omit empty directories and directories containing zero matching files from output.

`-P, --pattern, --include-pattern PATTERN` : List only files matching the wildcard or glob expression.
Supports multiple `-P` flags and `|` alternation (e.g. `*.py|*.md`).

`-I, --exclude-pattern PATTERN` : Omit files and directories matching the wildcard or glob expression.
Supports multiple `-I` flags and `|` alternation (e.g. `*.tmp|*.bak`).

`--ignore-case / --no-ignore-case` : Apply case-insensitive matching across `-P` and `-I` patterns.

`--match-dirs, --matchdirs / --no-match-dirs, --no-matchdirs` : Match directory names against patterns. If a
directory matches, pattern restrictions are disabled for its children.

`--gitignore-file PATH` : Apply a specific external ignore file across the traversal scope.

`--from-file, --fromfile PATH` : Ingest directory listings and path structures from an external file or
standard input (`-`) instead of scanning the local filesystem. Automatically detects flat newline-delimited
paths (e.g. from `find` or `git ls-files`), NUL-delimited records (e.g. from `find -print0`, `fd -0`,
`git ls-files -z`, or `findfmt -0`, preserving filenames with embedded newlines), and tab-, space-, or
`tree`-indented outlines with symlink (`link -> target`) detection.

`--offline` : Enforce offline classification without inspecting the local filesystem. Identifies file formats
and types strictly via extension and filename heuristics, operating gracefully when analyzing remote manifests
or containers without raising filesystem IO errors.

`--allow-outside-root / --no-allow-outside-root` : Allow `--from-file` paths that resolve outside the
traversal root directory. By default, out-of-root entries (such as `/etc/passwd` or `../outside.sh`) are
skipped with a warning to `stderr` without reading their contents.

`--no-ignore / --ignore` : Do not prune paths matching `.gitignore` or `.git/info/exclude`. Use `--ignore` to
restore `.gitignore` honoring.

`-a, --all / --no-all` (alias: `--hidden / --no-hidden`) : Traverse hidden files and directories (names
starting with `.`). Use `--no-all` or `--no-hidden` to exclude hidden paths.

`--sort CRITERIA` : Sort entries by criteria: `name` (default), `version` (natural numbers), `time` (or
`mtime`, newest first), `ctime` (status change, newest first), `size` (largest first), or `none` (unsorted).

`-r, --reverse` : Invert active sort order (e.g. oldest first for time, smallest first for size, reverse
alphabetical for name).

`-U, --unsorted` : Do not sort entries; yield files in raw filesystem order (equivalent to `--sort=none`).
Bypasses sorting overhead and memory buffering for massive trees.

`--dirsfirst, --group-directories-first` : Group all directories before files within each directory level,
sorting each group by active criteria.

`--filesfirst` : Group all regular files before directories within each directory level.

### 3.3. Output Controls

- `-f, --format FORMAT` : Choose the output serialization format (`text`, `json`, `jsonl`, `yaml`, `ipynb`,
  `csv`, `csv-table`, `tsv`, `markdown`, `rst`, `table`, `tree`, `xml`, `html`). Defaults to `text`.

- `text`: Standard line-oriented or NUL-delimited plain text paths.

- `json`: Deterministic JSON array of file objects with full metadata attributes.

- `jsonl`: Line-delimited JSON (NDJSON) records for streaming pipelines.

- `ndjson`: Alias for `jsonl` line-delimited JSON stream.

- `yaml`: Clean, readable block-style YAML document.

- `ipynb`: Jupyter Notebook (`.ipynb`) format pre-populated with data analysis code cells.

- `csv`: RFC 4180 compliant comma-separated values with header row. When consuming CSV in spreadsheet
  applications, consider passing `--csv-safe` to neutralize spreadsheet formula injection risks.

- `csv-table`: Aligned ASCII or Unicode table constructed directly from CSV schema for terminal review.

- `tsv`: Tab-separated values optimized for Unix shell pipelines (`awk`, `cut`). Pass `--csv-safe` to
  neutralize formula injection triggers if importing into spreadsheets.

- `markdown` (or `md`): GitHub Flavored Markdown (GFM) column-aligned table with alignment indicators.

- `rst`: reStructuredText grid or simple table format compatible with Sphinx `.. include::` directives.

- `table`: Rich styled terminal table with colorful badges for tags, sizes, and MIME types.

- `tree`: Hierarchical directory tree rendering files within their directory branches.

- `xml`: Well-formed hierarchical XML document capturing directories, files, tags, and metadata attributes.

- `html`: Semantic, accessible HTML5 document with styled directory tree and hyperlinks.

`--tree / --no-tree` : Render output in a hierarchical directory tree (equivalent to `--format tree`).

`-J, --json / --no-json` : Render output as structured JSON records (equivalent to `--format json`).

`-X, --xml / --no-xml` : Render output as a hierarchical XML document (equivalent to `--format xml`).

`-H, --html BASEHREF` : Render output as a semantic HTML5 document with clickable hyperlinks prefixed with
`BASEHREF` (equivalent to `--format html`).

`--intro PATH` : Prepend custom HTML fragment file before the directory listing in HTML mode.

`--outro PATH` : Append custom HTML fragment file after the directory listing in HTML mode.

`-T, --title TITLE` : Configure document `<title>` and `<h1>` heading for HTML output (defaults to
`Directory Tree`).

`--nolinks / --no-nolinks` : Suppress hyperlink anchors in HTML output, rendering paths as styled plain text.

`-o, --output PATH` : Send command output directly to a file rather than standard output. Writes atomically
using a temporary file in the destination directory to ensure destination files are never left partially
written or corrupted if execution is interrupted.

`--table-style STYLE` : Configure table border styles for `table`, `csv-table`, and `rst` formats (`rounded`,
`simple`, `minimal`, `double`, `heavy`, `markdown`, `ascii`, `cp437`, `square`, `grid`). Defaults to
`rounded`.

`--csv-safe / --no-csv-safe` : Neutralize spreadsheet formula injection by prefixing cells beginning with `=`,
`+`, `-`, `@`, TAB (`\t`), or CR (`\r`) with a single quote (`'`). Useful when exporting file listings to
spreadsheet applications where leading characters can trigger dynamic data exchange (DDE) or formula
execution.

`--pager / --no-pager` : Control interactive terminal paging. Defaults to auto-paging on interactive terminals
when output line count exceeds terminal height. Applies to formatted file listings, `--help`, `--help-all`,
`--known-tags`, and tall `--diagnostics` outputs. Bypassed automatically when piped or redirected.

`-i, --no-indent / --indent` : Omit branch indentation characters in tree format and strip extraneous
whitespace and padding in structured formats.

`-A, --ansi-lines / --no-ansi-lines` : Use ANSI/VT100 alternate character set line drawing escapes
(`\033(0...`) for tree indentation lines.

`-S, --cp437 / --no-cp437` : Use Code Page 437 (IBM-PC) console graphics characters for tree indentation
lines.

`-C, --color / -n, --no-color` : Force enable or disable ANSI color styling across all output channels
unconditionally.

`--absolute, --full-path / --no-absolute, --no-full-path` : Output absolute filesystem paths rather than
relative paths.

`--relative, --relative-path / --no-relative, --no-relative-path` : Prepend input search path prefix to
relative output paths rather than stripping the traversal root.

`-p, --permissions / --no-permissions` : Print file type and permissions in standard `ls -l` format (e.g.
`-rw-r--r--`, `drwxr-xr-x`).

`-u, --user / --no-user` : Print file owner username, falling back to numeric UID if username is unresolvable.

`-g, --group / --no-group` : Print file owner group name, falling back to numeric GID if group name is
unresolvable.

`--inodes / --no-inodes` : Print filesystem inode number (`st_ino`).

`--device / --no-device` : Print filesystem device number (`st_dev`).

`--size / --no-size` : Print file size in bytes (`st_size`).

`-h, --human-readable / --no-human-readable` : Print sizes in human-readable format with IEC/binary unit
prefixes (`K`, `M`, `G`, `T`, `P`, `E`) using powers of 1024.

`--si / --no-si` : Print sizes in human-readable format with SI unit prefixes (`kB`, `MB`, `GB`, `TB`, `PB`,
`EB`) using powers of 1000.

`--du, --accumulate-size / --no-du, --no-accumulate-size` : Recursively calculate and accumulate directory
disk usage sizes across all contained files and child directories. In tree format, prints accumulated
directory sizes alongside folder nodes. In non-tree formats, lists directories with their total accumulated
sizes.

`-D, --mtime / --no-mtime` : Print the date and time of the last modification (`st_mtime`).

`--ctime / --no-ctime` : Print the date and time of the last status change (`st_ctime`).

`--time-format, --timefmt FORMAT` : Specify custom date and time output format using `strftime` syntax
(implies `-D` unless `--ctime` is explicitly specified).

`-F, --classify / --no-classify` : Append a file classification indicator character to each filename (`*` for
executable, `/` for directory, `@` for symbolic link, `=` for socket, `|` for FIFO, `>` for door).

`-q, --hide-control-chars / --no-hide-control-chars` : Replace non-printable control characters in filenames
with question marks (`?`).

`-N, --literal / --no-literal` : Print non-printable control characters literally as raw bytes without
masking.

`-Q, --quote-name / --no-quote-name` : Enclose filenames in double quotes (`"..."`), escaping any embedded
double quotes (`\"`) and backslashes (`\\`).

`--hyperlink / --no-hyperlink` : Wrap rendered file and directory paths in standard OSC 8 terminal hyperlink
escape sequences (`\033]8;;URI\033\TEXT\033]8;;\033\`), enabling direct click-to-open navigation in modern
terminal emulators.

`--hyperlink-schema SCHEMA` : Custom URI schema prefix for terminal hyperlinks (defaults to `file://`).
Supports standard local file schemes as well as editor URI schemas such as `vscode://file/`, `cursor://file/`,
or `subl://`.

`--hyperlink-authority AUTHORITY` : Optional authority or hostname component for terminal hyperlinks (e.g.,
`localhost` or remote workstation hostnames).

`-0, --print0 / --no-print0` : Delimit paths with a NUL (`\0`) byte instead of a newline for safe consumption
by `xargs -0`.

`--list-tags / --no-list-tags` : Print identified format and content tags alongside each matched path.

`-s, --summary / --no-summary` : Print summary match statistics and top format tags to `stderr`.

`--exit-status / --no-exit-status` : Exit with status code 1 if no matching files are found (returns code 0
when one or more matches are found).

### 3.4. Information & Diagnostics

`--config PATH` : Path to a custom user configuration file overriding default settings.

`--no-config` : Suppress discovery and loading of any configuration file, enforcing built-in factory defaults.

`--show-config` : Display the active configuration file and resolved configuration settings, then exit
immediately.

`--generate-config` : Output an annotated reference TOML configuration containing all canonical settings and
default values to standard output, then exit immediately.

`--known-tags` : List all tags supported by the classifier engine and exit immediately (routed through the
interactive pager on TTY sessions exceeding terminal height).

`--locale, --lang LOCALE` : Set display language and locale for console messages, help descriptions, and
diagnostic outputs (e.g. `en_US`, `es`, `fr`, `de`, `ja`, or `C` for raw untranslated strings).

`-v, -V, --version` : Display the version of `findfmt` and exit. When combined with `--verbose`, prints
runtime environment diagnostics (Python runtime, OS platform, identify engine, and Git) via the interactive
pager when exceeding terminal height.

`--verbose` : Enable verbose diagnostic output when paired with `--version`.

`--diagnostics` : Display runtime environment diagnostics and exit immediately (routed through the interactive
pager on TTY sessions exceeding terminal height).

`--help-all` : Display the comprehensive CLI manual, environment variables, and exit codes (routed through the
interactive pager on TTY sessions exceeding terminal height).

`--help` : Show the categorized help message and exit (automatically routed through the interactive pager on
TTY sessions exceeding terminal height).

## 4. Command Wrappers & Aliases

In addition to `findfmt`, several specialized command-line entry points are provided to streamline common
workflows:

- **`findfiles [PATHS...]`** : Traverse all files and directories including hidden files (`.*`), respecting
  `.gitignore` (equivalent to `findfmt --hidden`). Negate with `--no-hidden`.
- **`findfilemime [PATHS...]`** : List matched paths alongside their detected MIME and format tags, including
  hidden files (equivalent to `findfmt --hidden --list-tags`). Negate with `--no-list-tags`.
- **`findfilefmt [TAG] [PATHS...]`** : Locate files matching a format tag (e.g. `findfilefmt python`),
  including hidden files (equivalent to `findfmt --hidden --tag [TAG]`).
- **`findshebang [INTERPRETER] [PATHS...]`** : Discover scripts by shebang interpreter pattern (e.g.
  `findshebang bash`), including hidden files (equivalent to `findfmt --hidden --shebang [INTERPRETER]`).
- **`findfmt0 [PATHS...]`** : Produce NUL-delimited output for pipe-safe consumption with `xargs -0`,
  including hidden files (equivalent to `findfmt --hidden --print0`). Negate with `--no-print0`.
- **`findsummary [PATHS...]`** : Print format tag frequency statistics directly to `stderr`, including hidden
  files (equivalent to `findfmt --hidden --summary`). Negate with `--no-summary`.

## 5. POSIX Option Terminator (--)

A standalone double-dash (`--`) halts option processing per POSIX Guideline 10. All subsequent tokens are
treated strictly as positional filesystem paths, even if their names begin with a hyphen:

```bash
findfmt -- -weird-directory/
findfilefmt python -- -hyphenated-dir/
```

## 6. Environment

- `NO_COLOR`: When set to any value, colored output is suppressed per [no-color.org](https://no-color.org).
- `CLICOLOR`: When set to `0`, ANSI color codes are disabled; when `1`, colors are enabled.
- `CLICOLOR_FORCE`: When non-zero, forces color output even when redirected or piped.
- `LANGUAGE`: POSIX language lookup order (colon-separated list of locale codes, e.g. `es_ES:es:en`).
- `LC_ALL`: Highest-precedence locale override overriding all other `LC_*` variables.
- `LC_MESSAGES`: Localization category determining message translation catalog selection.
- `LANG`: Default system fallback locale identifier.
- `FINDFMT_CONFIG`: Path to a custom user configuration file overriding defaults. When unset, `findfmt` checks
  `$XDG_CONFIG_HOME/findfmt/config.toml` (or `~/.config/findfmt/config.toml`), followed by `pyproject.toml`
  (`[tool.findfmt]` table) in the working directory. Refer to the
  [Configuration Guide](../guides/configuration.md) for full schema details.
- `FINDFMT_<KEY>`: Environment-variable overrides for any configuration schema key (e.g.
  `FINDFMT_FORMAT=table`, `FINDFMT_MAX_DEPTH=2`, `FINDFMT_HIDDEN=true`, `FINDFMT_TAGS=python,shell`),
  evaluated above configuration files and below explicit CLI flags.
- `XDG_CONFIG_HOME`: Configuration directory root used to resolve `$XDG_CONFIG_HOME/findfmt/config.toml` and
  `$XDG_CONFIG_HOME/git/ignore`.
- `PATHEXT`: Semicolon-delimited list of executable file extensions on Windows.

## 7. Exit Status

| Code  | Meaning                                                                                                                     |
| ----- | --------------------------------------------------------------------------------------------------------------------------- |
| `0`   | Success, including runs where no files match, help/version/diagnostics queries, and early pipeline termination (`SIGPIPE`). |
| `1`   | Runtime traversal, classification, or filesystem I/O error, or no matching files when `--exit-status` is given.             |
| `2`   | Invalid command-line arguments, conflicting options, or configuration file error.                                           |
| `130` | Execution interrupted by `SIGINT` (`Ctrl+C`).                                                                               |

Pass `--exit-status` for `grep`-style scripting, where "nothing matched" should be a failure. The command
wrappers (`findfiles`, `findfilefmt`, `findfilemime`, `findfmt0`, `findshebang`, `findsummary`) follow the
same exit-code contract across all status codes (`0`, `1`, `2`, and `130`).

## 8. Examples

`findfmt` integrates smoothly with automated Unix pipelines, linters, data processing utilities, and
documentation generators.

### 8.1. Safe Command Execution with `xargs`

Safely pipe matching file paths to linters or formatters using NUL delimiters (`-0` / `--print0`):

```bash
# Format discovered Python files
findfmt -t python -0 | xargs -0 ruff format

# Lint shell scripts safely
findfmt -t shell -0 | xargs -r -0 shellcheck
```

### 8.2. JSON Filtering with `jq`

Process deterministic metadata records using `jq`:

```bash
# Extract executable script paths
findfmt -f json | jq -r '.[] | select(.is_executable == true) | .path'

# Query files larger than 100 KB
findfmt -f json | jq '.[] | select(.size_bytes > 102400) | {path, size: .size_bytes}'
```

### 8.3. Delimited Data Processing with `csvkit`

Inspect and slice CSV records with `csvkit`:

```bash
# Select path, tags, and size columns
findfmt -f csv | csvcut -c path,tags,size_bytes

# Filter files by executable status
findfmt -f csv | csvgrep -c is_executable -m true
```

### 8.4. Sphinx Documentation Inclusion

Export tables directly into documentation build directories for Sphinx inclusion:

```bash
# Export reStructuredText table for Sphinx .. include::
findfmt -f rst --table-style grid > docs/source/_generated_inventory.rst

# Render aligned CSV table for terminal review
findfmt -f csv-table --table-style rounded
```

### 8.5. HTML Documentation Export with Templating

Generate a semantic HTML document tree with customized headers, footers, and hyperlinks:

```bash
# Generate standalone HTML document tree with custom header and footer
findfmt -H "https://github.com/myorg/myproject/blob/main/" \
  --title "Project Inventory" \
  --intro assets/header.html \
  --outro assets/footer.html \
  -o site/inventory.html
```

### 8.6. Terminal Navigation with Clickable Hyperlinks

Navigate directory structures directly in modern terminal emulators using OSC 8 escape sequences:

```bash
# Browse files with click-to-open hyperlinks in editor
findfmt --hyperlink --hyperlink-schema "vscode://file/"

# Render hierarchical tree with OSC 8 hyperlinks
findfmt --tree --hyperlink
```

### 8.7. Structured Document and Streaming Exports

Stream or serialize metadata records in line-delimited JSON, YAML, or XML formats:

```bash
# Stream line-delimited JSON records (NDJSON)
findfmt -f jsonl -t yaml

# Export YAML document
findfmt -f yaml -t shell

# Export hierarchical XML document
findfmt -f xml -L 2
```

## 9. See Also

- `find(1)`, `xargs(1)`, `file(1)`
- Documentation: <https://bdperkin.github.io/findfmt>
- Repository & Bug Tracker: <https://github.com/bdperkin/findfmt>
