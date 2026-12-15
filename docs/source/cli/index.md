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
  Rust (`findfmt._rust_ext`) by the `mime_guess` crate (`51,008 files/s` on the `12,000`-file medium tier).
  Resolves trailing extensions entirely inside `GIL`-released Rust without opening candidate files or bridging
  to Python's `mimetypes._db`, emitting structural tags, `mime:<type>`, and `<media_type>` (`shebang=None`).
  Falls back automatically to Python stdlib `mimetypes` when native extensions are inactive.
- `infer`: Rapid zero-`C`-dependency magic-number signature backend powered natively in Rust
  (`findfmt._rust_ext`) by the `infer` crate (`32,028 files/s` vs. `8,050 files/s` for `filetype`). Inspects
  up to `8192` bytes from `findfmt_rs`'s single `GIL`-released `O_NONBLOCK` + `fstat` regular-file header read
  (sharing that cached header read with `identify` on plain-text misses; mixed chains delegate buffer matching
  to `infer_buffer_rs`), emitting structural tags, `binary` (or `text` for `text/*` headers), format
  extension, `mime:<type>`, and `<media_type>` (`shebang=None`; `#!` scripts fall through when chained before
  `identify`). Falls back to `filetype` when installed or degrades cleanly to `identify` (standalone) /
  pass-through.
- `mimetype_detector` (alias `mimetype-detector`; default Cargo feature `classifier-mimetype-detector`):
  Bounded `3072`-byte (`3 KiB`) header-tree `MIME` backend powered in Rust by zero-dependency
  `mimetype-detector` (~570 formats). Reuses `findfmt_rs`'s non-blocking `O_NONBLOCK` + `fstat` regular-file
  header read with the `GIL` released, strips `; charset=...` parameters, emits normalized extension tags,
  `mime:<type>`, and parent `mime:<parent>` lineage tags (such as `mime:application/zip` for compact `.docx`),
  and treats generic `text/plain` / `application/octet-stream` outputs as unmatched. Falls back to `puremagic`
  on Python `>=3.12` when native extensions are inactive, or degrades to `identify` / pass-through.
- `file_format` (alias `file-format`; default Cargo feature `classifier-file-format`): Deep container and
  magic-signature backend powered in Rust by zero-dependency `file-format` (`reader-cfb`, `reader-ebml`,
  `reader-exe`, `reader-mp4`, `reader-pdf`, `reader-txt`, `reader-xml`, `reader-zip`). Verifies regular-file
  status via `O_NONBLOCK` + `fstat` before random-access container inspection with the `GIL` released,
  disambiguating `.docx` (up to `1,024` `ZIP` central-directory entries), `.xlsx`, `.epub`, `.mkv`, `.pdf`,
  legacy `CFB` `.doc`/`.xls`, and `.zip` while treating generic `text/plain` / `application/octet-stream` /
  empty outputs as unmatched and delegating to `puremagic` (or `identify` / pass-through) when inactive.
- `tree_magic` (aliases `tree-magic`, `tree_magic_mini`, `tree-magic-mini`; opt-in Cargo feature
  `classifier-tree-magic`): Subclass-aware `FreeDesktop` `shared-mime-info` hierarchy backend powered in Rust
  by `tree_magic_mini`. Walks the directed `MIME` subclass graph across up to `8192` bytes from `findfmt_rs`'s
  `O_NONBLOCK` + `fstat` regular-file header read (or `tree_magic_buffer_rs`), emitting structural tags,
  `text` (when any ancestor has `text/*` lineage) or `binary`, `mime:<detected>`, ancestor `mime:<parent>`
  tags (such as `mime:application/xml` for `SVG`), and `<media_type>` (`shebang=None`), while treating generic
  `text/plain` / `application/octet-stream` fallbacks as unmatched. Loads the host's `shared-mime-info`
  database at runtime from `TREE_MAGIC_DIR` or `XDG` data directories so default `MIT` wheels never bundle the
  `GPL-2.0-or-later` `tree_magic_db` crate, degrading cleanly with localized warnings and
  `findfmt --diagnostics` reporting when not compiled, disabled (`FINDFMT_NO_EXTENSIONS=1`), or missing a host
  database.
- `magika` (opt-in Cargo feature `classifier-magika`): AI-powered text and source-code content detector backed
  in Rust by Google's `magika` crate using pure-Rust `tract` CPU inference (zero `C++` `onnxruntime` or
  `libmagic` dependencies, gated behind `classifier-magika` to keep default `PyPI` wheel sizes compact).
  Verifies regular-file status via `O_NONBLOCK` + `fstat` before sampling bounded content windows, reuses
  pooled `magika::Session` instances across `GIL`-released calls, and batches unresolved candidates via
  `Session::identify_features_batch` during traversal and `classify_batch_rs` scans. Resolves extensionless or
  ambiguous text and code formats (`JSON`, `YAML`, Python, Markdown, Shell), emitting structural tags, `text`
  or `binary`, the Magika label (`python`, `yaml`, `markdown`, `shell`, `json`), associated extensions (`py`,
  `yml`, `md`, `sh`), `mime:<detected>`, and `<media_type>` (`shebang=None`), while treating generic
  catch-alls (`txt` / `text/plain`, `unknown` / `application/octet-stream`, `empty` / `inode/x-empty`) as
  unmatched. Delegates dynamically to Python's `magika` package when native `classifier-magika` is inactive,
  or degrades cleanly with localized warnings (`identify` standalone, pass-through in chains) and
  `--diagnostics` status.
- `mimetypes`: Zero-content-I/O extension lookup backed by Python's standard library `mimetypes` database
  (mirrored into `GIL`-released Rust maps when `findfmt._rust_ext` is active, and used directly in pure-Python
  fallback mode). Emits structural tags, `mime:<type>`, and `<media_type>` without reading file bytes.
- `filetype` (optional `[filetype]` extra: `pip install 'findfmt[filetype]'`): Pure-Python magic-number
  signature backend inspecting up to `8192` bytes from `findfmt`'s non-blocking `O_NONBLOCK` + `fstat`
  regular-file header buffer (reusing that cached read when chained ahead of `identify`), emitting structural
  tags, `binary`, format extension, `mime:<type>`, and `<media_type>`.
- `puremagic` (optional `[puremagic]` extra on Python `>=3.12`: `pip install 'findfmt[puremagic]'`):
  Pure-Python deep magic-signature and container backend (`puremagic` v2.1+) verifying regular-file status via
  `O_NONBLOCK` + `fstat` before inspecting header/footer signatures and deep container members (`.docx`,
  `.xlsx`, `.odt`, `.apk`, `CFBF` `.doc`/`.xls`, `JSON`, Python/text streams). Emits structural tags, `text`
  or `binary`, normalized extension tags, `mime:<type>`, and `<media_type>`. Set `PUREMAGIC_DEEPSCAN=0` for
  shallow table matching only; deep scanning also falls back automatically to shallow matching when
  `/proc/self/fd` is absent on files `>32 MiB` or `ZIP` safety bounds (`65,536` entries / `16 MiB`) are hit.

```{warning}
**Classifier Trade-Offs (see [Hybrid Architecture & Fallback FAQ](../quality/hybrid_architecture.md) for full matrices)**:
1. **Discovery metadata vs. untrusted upload validation**: Classifier outputs are not a security boundary for
   untrusted uploads (`mime_guess` and `mimetypes` inspect extensions only, leading magic bytes do not validate
   full payloads, and unavailable optional backends degrade cleanly to fallbacks).
2. **Static determinism vs. OS-registry overrides (`mime_guess` vs. `mimetypes`)**: Rust `mime_guess` uses a
   fixed compile-time table identical across OSes, whereas `mimetypes` merges host OS `MIME` files / Windows
   Registry entries and honors runtime `mimetypes.add_type()` registrations.
3. **Plain-text `#!` scripts & source-code dialects**: Non-`identify` backends set `shebang=None`; keep
   `identify` at the end of chains (`--classifier mime_guess,infer,magika,identify`) when `#!` interpreter
   extraction and `identify` dialect tags are needed on unmatched files.
4. **Shallow headers vs. deep container scanning**: Bounded-header matchers (`3072` B for `mimetype_detector`;
   `8192` B for `infer`, `tree_magic`, and `filetype`) stop at outer `application/zip` envelopes on `>3 KiB`
   padded `.docx`/`.xlsx`; place `file_format` (or `puremagic`) ahead of shallow header stages for random-access
   `ZIP`/`CFB` container disambiguation.
5. **Host `FreeDesktop` database & `GPL` boundary (`tree_magic`)**: `findfmt` never enables
   `tree_magic_mini/with-gpl-data` (`tree_magic_db`, `GPL-2.0-or-later`); opt-in `classifier-tree-magic` builds
   load host `shared-mime-info` databases dynamically at runtime to preserve 100% `MIT` licensing.
6. **Model footprint, latency, & tiered placement (`magika`)**: Neural feature extraction and `tract` CPU
   inference carry higher compute cost and model weight than extension maps or magic-byte matchers, so standard
   wheels omit `classifier-magika` by default; place `magika` behind fast Tier 1/2 stages
   (`--classifier mime_guess,infer,magika,identify`) so batched ML inference runs only on ambiguous text files.
```

### 3.2. Traversal Controls

`--shebang INTERPRETER` : Filter files whose shebang line contains the specified interpreter name or
substring.

`-d, --dirs-only / --no-dirs-only` : List directories only, suppressing regular file entries.

`-l, --follow-links, --follow-symlinks / --no-follow-links, --no-follow-symlinks` (alias:
`--symlinks / --no-symlinks`) : Follow symbolic links during traversal and classify target file contents (with
cycle and loop detection). By default, symbolic links are emitted as link entries without descending into
symlinked directories or reading link targets.

`-x, --one-file-system / --no-one-file-system` : Confine traversal to the filesystem device of the starting
directory.

`-L, --max-depth LEVEL` : Restrict directory traversal descent to a maximum depth level.

`--filelimit, --file-limit LIMIT` : Skip directories whose immediate child entry count exceeds this threshold.

`--prune / --no-prune` : Omit empty directories and directories containing zero matching files from output.

`-P, --pattern, --include-pattern PATTERN` : List only files matching the wildcard or glob expression.
Supports multiple `-P` flags and `|` alternation (e.g. `*.py|*.md`).

`-I, --exclude-pattern PATTERN` : Omit files and directories matching the wildcard or glob expression.
Supports multiple `-I` flags and `|` alternation (e.g. `*.tmp|*.bak`).

`--ignore-case / --no-ignore-case` : Apply case-insensitive matching across `-P` and `-I` patterns.

`--match-dirs, --matchdirs / --no-match-dirs, --no-matchdirs` : Match directory names against patterns. If a
directory matches, pattern restrictions are disabled for its children.

`--gitignore-file PATH` : Apply a specific external ignore file across the traversal scope.

`--ignore-type PRESET` : Enable one or more registered `IgnoreSource` presets during traversal. Accepts
repeatable flags or comma-separated names (`--ignore-type eslint,prettier`). Honored even when `--no-ignore`
disables default `.gitignore` auto-discovery.

| Preset      | File                          | Dialect        | Nesting   | Semantics & Precedence                                                                                                                    |
| ----------- | ----------------------------- | -------------- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `gitignore` | `.gitignore`                  | `gitignore`    | Nested    | Enabled by default unless `--no-ignore` is passed. Loads global gitignore, `.git/info/exclude`, ancestor, and child files.                |
| `docker`    | `.dockerignore`               | `dockerignore` | Root-only | Loaded from the traversal root only using Go `filepath.Match` + `**` patterns (root-anchored, leading `/` stripped, `!` re-includes).     |
| `eslint`    | `.eslintignore`               | `gitignore`    | Root-only | Loaded from the traversal root only (matching the single root `.eslintignore` rule in `ESLint`; child `.eslintignore` files are ignored). |
| `prettier`  | `.prettierignore`             | `gitignore`    | Root-only | Loaded from the traversal root only (matching root `.prettierignore` discovery in `Prettier`; combines with `.gitignore` by default).     |
| `npm`       | `.npmignore` / `package.json` | `gitignore`    | Nested    | Cascades `.npmignore` across ancestors up to the Git root and child directories; also enforces `package.json` `files` allowlists.         |
| `stylelint` | `.stylelintignore`            | `gitignore`    | Root-only | Loaded from the traversal root only (matching single root `.stylelintignore` discovery in `Stylelint`).                                   |
| `helm`      | `.helmignore`                 | `gitignore`    | Root-only | Loaded from the traversal root only for Kubernetes Helm chart packaging exclusions.                                                       |
| `terraform` | `.terraformignore`            | `gitignore`    | Root-only | Loaded from the traversal root only for Terraform module and workspace upload exclusions.                                                 |
| `cf`        | `.cfignore`                   | `gitignore`    | Root-only | Loaded from the traversal root only for Cloud Foundry application push exclusions.                                                        |

```{note}
**Cross-Source Precedence**: Each active `IgnoreSource` evaluates independently (deepest-to-shallowest within
its own source, combined by logical OR across sources). A `!` negation inside `.dockerignore`,
`.eslintignore`, `.prettierignore`, `.npmignore`, `.stylelintignore`, `.helmignore`, `.terraformignore`, or
`.cfignore` overrides earlier rules from that same source, but does not un-ignore a path excluded by
`.gitignore` (and vice versa). Unlike `.gitignore`, `.dockerignore` patterns are root-anchored by default
(`*.log` matches only at the root unless written `**/*.log`), strip leading and trailing `/`, and descend into
excluded directories when a later `!` rule can re-include descendants (for example `*` followed by
`!src/app.py`). Under the `npm` preset, when the traversal root `package.json` file defines a `"files"` array, `findfmt`
enforces it as a package-root allowlist (supporting brace expansion, `"."` / `"./"` root entries, and always
keeping `package.json`, `README*`, `LICENSE*`/`LICENCE*`, `"main"`, and `"bin"` targets) in place of root
`.npmignore` while still applying nested subdirectory `.npmignore` exclusions — matching `npm-packlist`.
Unlike `npm pack` — where a directory's `.npmignore` replaces `.gitignore` in that directory — `findfmt`
evaluates both when default `.gitignore` handling is active; pass `--no-ignore --ignore-type npm` (or
`--no-ignore --ignore-type docker`) to evaluate a preset standalone.
```

`--ignore-file PATH` : Load and enforce an external ignore file across the traversal scope. Repeatable and
additive with `--gitignore-file`; fails fast with exit code `2` if a specified path does not exist.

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

`-r, --reverse / --no-reverse` : Invert active sort order (e.g. oldest first for time, smallest first for
size, reverse alphabetical for name).

`-U, --unsorted / --no-unsorted` : Do not sort entries; yield files in raw filesystem order (equivalent to
`--sort=none`). Bypasses sorting overhead and memory buffering for massive trees.

`--dirsfirst, --dirs-first, --group-directories-first / --no-dirsfirst, --no-dirs-first, --no-group-directories-first`
: Group all directories before files within each directory level, sorting each group by active criteria.

`--filesfirst, --files-first / --no-filesfirst, --no-files-first` : Group all regular files before directories
within each directory level.

### 3.3. Output Controls

- `-f, --format FORMAT` : Choose the output serialization format (`text`, `json`, `jsonl`, `yaml`, `ipynb`,
  `csv`, `csv-table`, `tsv`, `markdown`, `rst`, `table`, `tree`, `xml`, `html`; aliases `md` and `ndjson`).
  Defaults to `text`. An explicit CLI `--format` overrides lower-precedence config or environment format
  shortcuts (`html`, `tree`, `json`, `xml`), whereas combining conflicting CLI format flags exits with code
  `2`.
  - `text`: Standard line-oriented or NUL-delimited plain text paths.
  - `json`: Deterministic JSON array of file objects with full metadata attributes.
  - `jsonl`: Line-delimited JSON (NDJSON) records for streaming pipelines.
  - `ndjson`: Alias for `jsonl` line-delimited JSON stream.
  - `yaml`: Clean, readable block-style YAML document with lone-surrogate escaping for guaranteed valid UTF-8
    output (renders compact flow-style YAML when combined with `--no-indent`).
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
  - `xml`: Well-formed hierarchical XML document capturing directories, files, tags, and flag-gated metadata
    attributes (size, permissions, owner, group, timestamps, inode, and device are included when requested).
  - `html`: Semantic, accessible HTML5 document with styled directory tree, restrictive default Content
    Security Policy `<meta>` header (when `--intro` and `--outro` are omitted), and scheme-validated
    hyperlinks.

`--tree / --no-tree` : Render output in a hierarchical directory tree (equivalent to `--format tree`).

`-J, --json / --no-json` : Render output as structured JSON records (equivalent to `--format json`).

`-X, --xml / --no-xml` : Render output as a hierarchical XML document (equivalent to `--format xml`).

`-H, --html BASEHREF` : Render output as a semantic HTML5 document with clickable hyperlinks prefixed with
`BASEHREF` (equivalent to `--format html`). `BASEHREF` accepts relative paths or `http`, `https`, and `file`
URI schemes; unsafe schemes (such as `javascript:` or `data:`) are rejected.

`--intro PATH` : Prepend custom HTML fragment file before the directory listing in HTML mode.

`--outro PATH` : Append custom HTML fragment file after the directory listing in HTML mode.

`-T, --title TITLE` : Configure document `<title>` and `<h1>` heading for HTML output (defaults to
`Directory Tree`).

`--nolinks / --no-nolinks` : Suppress hyperlink anchors in HTML output, rendering paths as styled plain text.

`-o, --output PATH` : Send command output directly to a file rather than standard output. Writes atomically
using a temporary file in the destination directory to ensure destination files are never left partially
written or corrupted if execution is interrupted.

`--table-style STYLE` : Configure table border styles for `table`, `csv-table`, and `rst` formats (`rounded`,
`simple`, `minimal`, `double`, `heavy`, `markdown`, `ascii`, `cp437`, `square`, `grid`). Defaults to `rounded`
(`grid` for `rst`, or `cp437` for `table` when `--cp437` is enabled).

`--csv-safe / --no-csv-safe` : Neutralize spreadsheet formula injection by prefixing cells beginning with `=`,
`+`, `-`, `@`, TAB (`\t`), or CR (`\r`) with a single quote (`'`). Useful when exporting file listings to
spreadsheet applications where leading characters can trigger dynamic data exchange (DDE) or formula
execution.

`--pager / --no-pager` : Control interactive terminal paging. Defaults to auto-paging on interactive terminals
when output line count exceeds terminal height. Applies to formatted file listings, `--help`, `--help-all`,
`--known-tags`, `--show-config`, `--generate-config`, and tall `--diagnostics` outputs. Bypassed automatically
when piped or redirected.

`-i, --no-indent / --indent` : Omit branch indentation characters in tree format, emit compact flow-style
YAML, and strip extraneous whitespace and padding in structured formats.

`-A, --ansi-lines / --no-ansi-lines` : Use ANSI/VT100 alternate character set line drawing escapes
(`\033(0...`) for tree indentation lines.

`-S, --cp437 / --no-cp437` : Use Code Page 437 (IBM-PC) console graphics characters for visual text, tree, and
table output. Machine-readable formats (`json`, `jsonl`, `yaml`, `ipynb`, `csv`, `tsv`, `xml`, `html`,
`markdown`, `rst`) always retain UTF-8 encoding.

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
prefixes (`KiB`, `MiB`, `GiB`, `TiB`, `PiB`, `EiB`) using powers of 1024.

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

`--config PATH` : Path to a custom user configuration file overriding default settings (expands leading `~`;
an empty or blank path exits with code `2`).

`--no-config` : Suppress discovery and loading of any configuration file, enforcing built-in factory defaults.

`--show-config` : Display the active configuration file and resolved configuration settings (excluding
CLI-only options such as `--from-file`, `--offline`, `--output`, `--intro`, and `--outro`, and reconciling
effective format overrides), then exit immediately (routed through the interactive pager on TTY sessions
exceeding terminal height).

`--generate-config` : Output an annotated reference TOML configuration containing all canonical settings and
default values to standard output, then exit immediately (routed through the interactive pager on TTY sessions
exceeding terminal height).

`--known-tags` : List all tags supported by the classifier engine and exit immediately (routed through the
interactive pager on TTY sessions exceeding terminal height).

`--locale, --lang LOCALE` : Set display language and locale for console messages, help descriptions, and
diagnostic outputs (e.g. `en_US`, `es`, `fr`, `de`, `ja`, or `C` for raw untranslated strings).

`-v, -V, --version` : Display the version of `findfmt` and exit. When combined with `--verbose`, prints
runtime environment diagnostics (Python runtime, OS platform, identify engine, and Git) via the interactive
pager when exceeding terminal height.

`--verbose` : Enable verbose diagnostic output when paired with `--version`.

`--diagnostics` : Display runtime environment diagnostics (including configuration load diagnostics without
aborting on broken config files) and exit immediately (routed through the interactive pager on TTY sessions
exceeding terminal height).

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

- `NO_COLOR`: When set to a non-empty value, colored output is suppressed per
  [no-color.org](https://no-color.org).
- `CLICOLOR`: When set to `0`, ANSI color codes are disabled; other values defer to TTY auto-detection.
- `CLICOLOR_FORCE`: When non-zero, forces color output even when redirected or piped.
- `FORCE_COLOR`: When set to a non-empty value other than `0`, forces color output even when redirected or
  piped.
- `TERM`: When set to `dumb`, disables colored output by default (explicit color overrides fall back to
  standard ANSI colors).
- `LANGUAGE`: POSIX language lookup order (colon-separated list of locale codes, e.g. `es_ES:es:en`).
- `LC_ALL`: Highest-precedence locale override overriding all other `LC_*` variables.
- `LC_MESSAGES`: Localization category determining message translation catalog selection.
- `LANG`: Default system fallback locale identifier.
- `FINDFMT_CONFIG`: Path to a custom user configuration file overriding defaults (expands leading `~`; setting
  `FINDFMT_CONFIG=""` suppresses TOML config discovery). When unset, `findfmt` merges user configuration at
  `$XDG_CONFIG_HOME/findfmt/config.toml` (or `~/.config/findfmt/config.toml`; `%APPDATA%\findfmt\config.toml`
  on Windows) with project configuration (`.findfmt.toml` or `pyproject.toml` `[tool.findfmt]`) discovered
  upward to the VCS root subject to repository trust boundaries. Refer to the
  [Configuration Guide](../guides/configuration.md) for full schema details.
- `FINDFMT_<KEY>`: Environment-variable overrides for any configuration schema key (e.g.
  `FINDFMT_FORMAT=table`, `FINDFMT_MAX_DEPTH=2`, `FINDFMT_HIDDEN=true`, `FINDFMT_TAGS=python,shell`),
  evaluated above configuration files and below explicit CLI flags.
- `FINDFMT_NO_EXTENSIONS`: When set to `1` (or `true`/`yes`/`on`), bypasses the native `findfmt._rust_ext`
  extension and routes execution through the pure-Python fallback (`src/findfmt/_fallback.py`).
- `PAGER`: Overrides the interactive terminal pager command (executed directly without a shell; defaults to
  `less` when available).
- `TREE_MAGIC_DIR`: Optional directory containing FreeDesktop `shared-mime-info` files for the opt-in
  `tree_magic` classifier backend.
- `PUREMAGIC_DEEPSCAN`: Set to `0` to disable deep container scanning in the optional `puremagic` backend.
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
