# Hybrid Python-Rust Architecture & Fallback FAQ

This document describes the hybrid Python-Rust architecture introduced across Milestone `v1.4.0` (Epic
[#576](https://github.com/bdperkin/findfmt/issues/576), Issues
[#577](https://github.com/bdperkin/findfmt/issues/577)–[#580](https://github.com/bdperkin/findfmt/issues/580)),
Milestone `v1.4.1` (Epic [#581](https://github.com/bdperkin/findfmt/issues/581), Issues
[#582](https://github.com/bdperkin/findfmt/issues/582)–[#586](https://github.com/bdperkin/findfmt/issues/586)),
and Milestone `v1.4.4` (Epic [#595](https://github.com/bdperkin/findfmt/issues/595), Issue
[#598](https://github.com/bdperkin/findfmt/issues/598)), including the native traversal and classification
engines, runtime dispatch gateway, pure-Python fallback guarantees, multi-platform wheel distribution, build
and environment switches, parity verification, and contributor workflows.

______________________________________________________________________

## 1. Architectural Motivation & Subsystem Layout

Directory traversal, hierarchical `.gitignore` evaluation, shebang extraction, and magic-byte header
inspection execute once per candidate filesystem entry. On large monorepos containing tens of thousands of
files, Python object allocation and per-file I/O overhead dominate total wall-clock execution time. At the
same time, `findfmt`'s command-line interface (`Typer` and `Rich`), 14 structured and visual output
serializers, layered TOML/environment configuration, and GNU `gettext` localization benefit directly from
Python's library ecosystem and PEP 561 static typing.

To combine native I/O throughput with zero-regression portability, `findfmt` separates native acceleration,
runtime dispatch, and pure-Python fallback across four explicit layers:

| Component                       | Path                                                                  | Responsibility                                                                                                                                                   |
| :------------------------------ | :-------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **PyO3 Native Crate**           | `findfmt_rs/` (`Cargo.toml`, `src/lib.rs`, `deny.toml`, `about.toml`) | Rust 2024 edition (`>=1.93`) library (`cdylib` + `rlib`) compiled to `findfmt._rust_ext` with PyO3 `abi3-py311` stable ABI compatibility across Python `3.11+`.  |
| **PEP 484 Type Stub**           | `src/findfmt/_rust_ext.pyi`                                           | Declares static call signatures for symbols exported by `findfmt._rust_ext` so `ty` verifies Python-to-Rust call sites without runtime introspection.            |
| **Runtime Dispatch Gateway**    | `src/findfmt/core.py`                                                 | Loads `findfmt._rust_ext` (unless disabled via `FINDFMT_NO_EXTENSIONS`), inspects usable entrypoints, and wraps calls in `pyo3_runtime.PanicException` recovery. |
| **Pure-Python Fallback Engine** | `src/findfmt/_fallback.py`                                            | Re-exports pure-Python `find_files` (`src/findfmt/traversal/engine.py`) and `classify_file` (`src/findfmt/classifier.py`) with 100% behavioral parity.           |

______________________________________________________________________

## 2. Build-Time vs. Runtime Controls

`findfmt` provides independent controls for package builders (`HATCH_MATURIN_DISABLE`) and end users or test
suites (`FINDFMT_NO_EXTENSIONS`):

| Variable                | Phase                                 | Accepted Enabling Values                    | Effect                                                                                                                                                                        |
| :---------------------- | :------------------------------------ | :------------------------------------------ | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `HATCH_MATURIN_DISABLE` | Package build (`uv build`, Hatchling) | `1`, `true`, `yes`, `on` (case-insensitive) | Skips `MaturinBuildHook.initialize()` and `clean()` in `tools/hatch_build.py`, producing a Cargo-free `py3-none-any` wheel containing compiled `.mo` catalogs and `py.typed`. |
| `FINDFMT_NO_EXTENSIONS` | Runtime execution (CLI & Python API)  | `1`, `true`, `yes`, `on` (case-insensitive) | Skips importing or dispatching to `findfmt._rust_ext` in `src/findfmt/core.py`, routing all operations to `src/findfmt/_fallback.py`.                                         |

### 2.1. Runtime Inspection API & CLI Diagnostics

Callers can inspect extension availability and execution-backend selection from both the CLI and Python:

- **CLI Diagnostics**: `findfmt --diagnostics` (and `findfmt --version --verbose`) prints `Backend: rust` when
  native gateway entrypoints are active or `Backend: python` when running via `src/findfmt/_fallback.py`.
- **`findfmt.is_rust_extension_loaded() -> bool`**: Returns `True` when `findfmt._rust_ext` imported cleanly
  and `FINDFMT_NO_EXTENSIONS` is not enabled.
- **`findfmt.is_rust_backend_active() -> bool`**: Returns `True` when `findfmt._rust_ext` is enabled and
  exposes callable gateway entrypoints (`find_files` or `classify_file`).
- **`findfmt.get_active_backend() -> Literal["rust", "python"]`**: Returns `"rust"` when
  `is_rust_backend_active()` is `True`, or `"python"` otherwise.

______________________________________________________________________

## 3. Architecture & Fallback FAQ

### 3.1. What happens if no prebuilt binary wheel exists for a target platform?

`findfmt` remains 100% functional on every Python `>=3.11` platform without requiring a local Rust toolchain.
Each release publishes eight Tier 1 native `cp311-abi3` wheels (`manylinux_2_17` and `musllinux_1_2` on Linux
`x86_64` and `aarch64`, macOS `x86_64` and `arm64`, and Windows `amd64` and `arm64`) alongside a universal
pure-Python `findfmt-<version>-py3-none-any.whl` fallback wheel and `sdist`
([#598](https://github.com/bdperkin/findfmt/issues/598)). On Tier 2 architectures without a prebuilt binary
wheel (such as `armv7l`, `ppc64le`, `s390x`, `riscv64`, or BSD platforms, tracked in
[#838](https://github.com/bdperkin/findfmt/issues/838)) or on non-`abi3` Python runtimes, `uv`, `pip`, and
`pipx` automatically select `py3-none-any.whl` rather than compiling from `sdist`, and `src/findfmt/core.py`
delegates all `find_files()` and `classify_file()` calls to `src/findfmt/_fallback.py`. Cargo is only required
when explicitly building from a source distribution (`sdist` / `--no-binary findfmt`) or a Git checkout; on
hosts where PyPI provides a prebuilt `maturin` PEP 517 build wheel, set `HATCH_MATURIN_DISABLE=1` to skip
`findfmt_rs` Cargo compilation and build the pure-Python wheel directly.

### 3.2. Why does `findfmt_rs` use PyO3 `abi3-py311`?

Enabling `abi3-py311` targets CPython's Stable Limited API for Python `3.11` and newer. A single compiled
wheel per OS/architecture (`cp311-abi3-*`) installs and runs across Python `3.11`, `3.12`, `3.13`, `3.14`, and
`3.15+` without recompiling separate binaries per minor interpreter release.

### 3.3. What happens if native Rust code panics during execution?

PyO3 converts Rust thread panics across FFI boundaries into `pyo3_runtime.PanicException`, which inherits
directly from Python's `BaseException` (alongside `SystemExit` and `KeyboardInterrupt`). Both
`classify_file()` and `find_files()` in `src/findfmt/core.py` intercept `pyo3_runtime.PanicException` while
allowing all non-panic `BaseException` and `Exception` subclasses to propagate normally. During `find_files()`
iteration, already-emitted `(path, relative_path)` occurrences are tracked with a multiplicity counter so
fallback replay through `src/findfmt/_fallback.py` neither duplicates delivered records nor drops distinct
entries from overlapping search roots.

### 3.4. How is MIT license compliance enforced across Rust crate dependencies?

Binary wheels bundle compiled code from `findfmt_rs` and its transitive Cargo dependencies. Every crate in
`findfmt_rs/Cargo.lock` is audited by `cargo-deny` (`findfmt_rs/deny.toml`, with `all-features = true`) to
permit only OSI-approved permissive licenses (`MIT`, `Apache-2.0`, `Apache-2.0 WITH LLVM-exception`,
`BSD-2-Clause`, `BSD-3-Clause`, `Unicode-3.0`, `Zlib`), and full third-party attribution notices are generated
into `THIRD_PARTY_LICENSES.md` via `cargo-about` and packaged under `.dist-info/licenses/`. For example, the
optional `classifier-tree-magic` Cargo feature (`#813`) depends strictly on the `MIT`-licensed
`tree_magic_mini` engine with `default-features = false` and never enables `tree_magic_mini/with-gpl-data`
(`tree_magic_db`, `GPL-2.0-or-later`), loading host `FreeDesktop` `shared-mime-info` files at runtime instead
so all official `findfmt` artifacts remain 100% `MIT`-compliant.

______________________________________________________________________

## 4. Local Developer Setup & Debugging Runbook

Install `uv` alongside a stable Rust `>=1.93` toolchain via [`rustup`](https://rustup.rs/):

```bash
# Install Rust stable toolchain and static analysis components
rustup toolchain install stable
rustup component add rustfmt clippy llvm-tools-preview

# Sync Python dependency groups and compile the editable findfmt._rust_ext module
uv sync --all-groups

# Fast incremental rebuild during Rust edits in findfmt_rs/ (or opt into classifier-tree-magic / classifier-magika)
uv run maturin develop --manifest-path findfmt_rs/Cargo.toml
uv run maturin develop --manifest-path findfmt_rs/Cargo.toml --features classifier-tree-magic
uv run maturin develop --manifest-path findfmt_rs/Cargo.toml --features classifier-magika

# Execute standalone Rust unit tests via the rlib crate target (minimal and optional features)
cargo test --manifest-path findfmt_rs/Cargo.toml --no-default-features
cargo test --manifest-path findfmt_rs/Cargo.toml --no-default-features \
  --features classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika

# Compare native and pure-Python fallback test runs with panic backtraces enabled
RUST_BACKTRACE=1 uv run pytest
FINDFMT_NO_EXTENSIONS=1 uv run pytest

# Compare Rust vs. pure-Python throughput and memory in isolated subprocesses
uv run python tools/benchmark.py --backend compare --tier medium --runs 3 --warmup 1
```

______________________________________________________________________

## 5. Native Engine Capabilities, Parity & Fuzzing Verification

Milestone `v1.4.1` delivers the complete native execution pipeline in `findfmt_rs`
(`#![forbid(unsafe_code)]`):

- **Streaming Directory Walker (`find_files_rs` / `find_files`)**: Executes recursive traversal in Rust while
  releasing the Python `GIL` (`py.detach`). Supports hierarchical `.gitignore`, `.git/info/exclude` (including
  submodules and linked worktree `commondir` pointers), global ignore files, `--gitignore-file`, linear-time
  PEP 383 `surrogateescape` glob evaluation (`-P`, `-I`, `--ignore-case`, `--match-dirs`), depth and entry
  boundaries (`-L`, `--filelimit`), single-filesystem confinement (`-x`), symlink cycle detection (`-l`),
  resumable `--prune` discovery, `--du` disk-usage accumulation, and deterministic natural version sorting.
- **File Classification (`classify_file_rs` / `classify_file` / `classify_batch_rs`)**: Supports configurable
  classifier priority chains (`identify`, `mime_guess`, `infer`, `mimetype_detector`, `file_format`,
  `tree_magic`, `magika`, `mimetypes`, `mime_guess,infer,identify`, `mimetype_detector,file_format,identify`,
  `tree_magic,infer,identify`, `mime_guess,infer,magika,identify`, `infer,identify`). In `identify` mode,
  opens regular files in `O_NONBLOCK` mode with `fstat` regular-file verification to prevent hangs on swapped
  `FIFO` pipes, extracts `#!` shebang tokens (including `env -S` and multiline `nix-shell -i` headers), sniffs
  text vs. binary magic bytes, and resolves `identify` format and `MIME` tags without holding the `GIL`. In
  `mime_guess` mode (`--classifier mime_guess` / `mime-guess`), resolves trailing extensions directly against
  the compile-time `mime_guess` table inside `GIL`-released Rust with zero file-content `I/O` and zero `FFI`
  calls to Python's `mimetypes._db`, falling back cleanly to Python stdlib `mimetypes` when
  `findfmt._rust_ext` is unavailable or disabled via `FINDFMT_NO_EXTENSIONS=1`. In native built-in `infer`
  chains (`--classifier infer`, `infer,identify`, or `mime_guess,infer,identify`), matches leading magic-byte
  signatures across a single bounded `8192`-byte `O_NONBLOCK` + `fstat` header read inside `GIL`-released Rust
  with zero `C` dependencies and zero `FFI` calls to `mimetypes._db` (reusing that single cached header read
  when falling through to `identify`, and falling back to optional `filetype` or `identify` / pass-through
  when `FINDFMT_NO_EXTENSIONS=1` is set). In native `mimetype_detector` (`--classifier mimetype_detector` /
  `mimetype-detector`, default Cargo feature `classifier-mimetype-detector`) and `file_format`
  (`--classifier file_format` / `file-format`, default Cargo feature `classifier-file-format`) modes (`#812`),
  pairs `3072`-byte bounded ~570-format `MIME`-tree inspection (`mimetype_detector_buffer_rs`) with
  random-access `O_NONBLOCK` + `fstat`-verified container analysis (`file_format_path_rs` /
  `file_format_buffer_rs`), delegating to optional Python `puremagic` (`#114`) on Python `>=3.12` (or
  degrading cleanly to `identify` / pass-through) when native extensions are disabled. In opt-in `tree_magic`
  mode (`--classifier tree_magic` / `tree_magic_mini`, compiled with `--features classifier-tree-magic`),
  walks the host `FreeDesktop` `shared-mime-info` `MIME` subclass graph (`TREE_MAGIC_DIR` or `XDG` data
  directories) across the same bounded `8192`-byte `O_NONBLOCK` + `fstat` header read inside `GIL`-released
  Rust to emit both specific subtype and ancestor `mime:<parent>` tags, degrading cleanly with localized
  diagnostics when the Cargo feature is disabled, `FINDFMT_NO_EXTENSIONS=1` is set, or no host
  `shared-mime-info` database is installed. In opt-in `magika` mode (`--classifier magika`, compiled with
  `--features classifier-magika`, `#814`), reuses pooled pure-Rust `tract` CPU `magika::Session` instances
  across `GIL`-released calls (`O_NONBLOCK` + `fstat` regular-file safety, zero `C++` `onnxruntime` or
  `libmagic` dependencies) and batches unresolved candidates via `Session::identify_features_batch` across
  `NativeWalker` directory batches and `classify_batch_rs` scans (`magika_buffer_rs`, `magika_path_rs`,
  `magika_batch_paths_rs`), resolving extensionless or ambiguous text and code formats (`JSON`, `YAML`,
  Python, Markdown, Shell) while treating generic catch-alls (`txt`, `unknown`, `empty`) as unmatched and
  delegating dynamically to Python's `magika` package (or degrading cleanly to `identify` / pass-through with
  localized diagnostics) when native `classifier-magika` is inactive. In `mimetypes` mode
  (`--classifier mimetypes`), snapshots Python's live `mimetypes._db` (preserving runtime
  `mimetypes.add_type()` overrides) and classifies by extension with zero file-content `open`/`read` syscalls,
  serving as the zero-dependency Tier 1 pure-Python fallback. When the optional pure-Python `filetype`
  (`pip install 'findfmt[filetype]'`, `--classifier filetype`) or `puremagic`
  (`pip install 'findfmt[puremagic]'` on Python `>=3.12`, `--classifier puremagic`) backends, Tier 4 custom
  Python classifiers registered via `register_classifier()`, or a `TraversalConfig(custom_classifier=hook)`
  callback are active, `src/findfmt/core.py` automatically routes classification through
  `src/findfmt/_fallback.py` (reading bounded headers in Python while delegating signature and extension
  lookups to `GIL`-released `infer_buffer_rs`, `mimetype_detector_buffer_rs`, `file_format_path_rs`,
  `tree_magic_buffer_rs`, `magika_path_rs` / `magika_buffer_rs`, and `guess_mime_rs` for mixed chains),
  preserving non-blocking `O_NONBLOCK` + `fstat` regular-file safety and reusing cached header probes when
  `infer`, `mimetype_detector`, `tree_magic`, `filetype`, or unmatched `puremagic` runs ahead of `identify`.
- **Parity, Property Testing & Continuous Fuzzing**: `tests/test_parity.py` asserts 100% field-by-field
  `FileInfo` identity between `findfmt._rust_ext` and `src/findfmt/_fallback.py`. Property-based `proptest`
  suites (`findfmt_rs/tests/`), `cargo-fuzz` targets (`findfmt_rs/fuzz/`), and `ClusterFuzzLite` harnesses
  (`tests/fuzz/`) continuously stress-test arbitrary path bytes, malformed globs, shebang headers, and binary
  buffers against panics and memory leaks.

### 5.1. Tier 2/3 Native Magic Evaluation, Container Accuracy & Benchmark Matrix (`#812`)

Both `mimetype-detector` (`v0.3.14`) and `file-format` (`v0.29.0`) are pure-Rust (`MIT OR Apache-2.0`), 100%
safe (`0` `unsafe` blocks), and carry **zero transitive Cargo dependencies**. Because they occupy
complementary points on the `I/O` vs. deep-container spectrum, `findfmt_rs` exposes both as selectable and
composable backends enabled in default `cp311-abi3` wheels (`990.4 KiB` total Linux `x86_64` wheel footprint
including all Python modules, `.mo` catalogs, and native extensions). Because the first matched stage
short-circuits a priority chain, place `file_format` ahead of `mimetype_detector`
(`--classifier file_format,mimetype_detector,identify`) when deep container disambiguation of `>3 KiB` padded
`.docx`/`.xlsx` archives is required, or use `--classifier mimetype_detector,identify` for bounded `3 KiB`
header scanning with `mime:<parent>` lineage tags:

| Dimension                                 | `mimetype_detector` (`mimetype-detector v0.3.14`)               | `file_format` (`file-format v0.29.0`, 8 `reader-*` features)                       | `puremagic` (`#114`, Python `>=3.12` fallback)                                     |
| :---------------------------------------- | :-------------------------------------------------------------- | :--------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------- |
| **Inspection Window**                     | Bounded `3072`-byte (`3 KiB`) single non-blocking header slice  | `O_NONBLOCK` + `fstat`-verified random-access `Read + Seek` container readers      | Python `O_NONBLOCK` + `fstat` stream + `zipfile`/container deep-scan               |
| **Hierarchy Tags**                        | Emits parent `mime:<parent>` lineage (`MimeType::parent()`)     | Flat `IANA` / `vnd.*` / `x-*` media type + extension                               | Flat media type + extension                                                        |
| **`.docx` (`>3 KiB` padded `ZIP`)**       | `application/zip` (`zip`)                                       | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (`docx`) | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (`docx`) |
| **Compact `.docx` / `.xlsx` / `.epub`**   | Exact `OOXML` / `application/epub+zip` + `mime:application/zip` | Exact `OOXML` (`docx` / `xlsx`) / `application/epub+zip` (`epub`)                  | Exact `OOXML` / `application/epub+zip`                                             |
| **Legacy `CFB` `.doc` & `.xls`**          | `application/x-ole-storage` (`3 KiB` bound)                     | `application/msword` (`doc`) & `application/vnd.ms-excel` (`xls`) via `CLSID`      | `application/msword` & `application/vnd.ms-excel`                                  |
| **`.mkv` (`Matroska`), `.pdf`, `.zip`**   | `video/x-matroska`, `application/pdf`, `application/zip`        | `video/matroska` (`mkv`), `application/pdf` (`pdf`), `application/zip` (`zip`)     | `video/x-matroska`, `application/pdf`, `application/zip`                           |
| **`tools/benchmark.py` (`--tier small`)** | `~7,480 files/s` (`0.72 MB` peak Python heap, **~6.2x** faster) | `~8,540 files/s` (`0.72 MB` peak Python heap, **~7.1x** faster)                    | `~1,210 files/s` (`1.84 MB` peak Python heap, `1.0x` baseline)                     |
