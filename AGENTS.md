# `AGENTS.md`: Developer & AI Agent Guidelines for findfmt

Welcome to the `findfmt` repository. This document serves as the authoritative technical reference,
architecture guide, and behavioral standard for all AI coding agents and human developers contributing to this
codebase.

## 1. Project Overview & Architecture

`findfmt` is a modern, high-performance hybrid Python-Rust command-line utility and library designed for
`.gitignore`-aware file discovery and content format, shebang, and MIME tag classification. The `findfmt_rs/`
PyO3 crate (`findfmt._rust_ext`) exports GIL-released native directory traversal (`find_files_rs`,
`find_files`) and file classification (`classify_file_rs`, `classify_file`, and `classify_batch_rs`) alongside
extension metadata, dispatched through `src/findfmt/core.py` with automatic fallback to the pure-Python engine
(`src/findfmt/_fallback.py`).

### 1.1. Core Module Layout

- `src/findfmt/__init__.py` & `src/findfmt/__main__.py`: Package root exporting the public Python API (for
  example, `FileInfo`, `TraversalConfig`, `find_files`, `classify_file`, `get_formatter`,
  `ConfigurationError`, `FindFmtError`, classifier and ignore-source registries, and backend status helpers
  `is_rust_extension_loaded`, `is_rust_backend_active`, `get_active_backend`; `InvalidPatternError`,
  `NegativeBoundError`, and `OverflowBoundError` are exported from `src/findfmt/exceptions.py`) and
  `python -m findfmt` execution entry point.
- `findfmt_rs/`, `rust-toolchain.toml`, & `src/findfmt/_rust_ext.pyi`: Rust 2024 edition (`>=1.93`) PyO3 crate
  (`abi3-py311`, `cdylib` + `rlib`) compiled to `findfmt._rust_ext` via `hatch-maturin-build`, paired with
  strict PEP 484 type stubs, `proptest` suites (`findfmt_rs/tests/`), `cargo-fuzz` targets
  (`findfmt_rs/fuzz/`), formatting and complexity configurations (`rustfmt.toml`, `clippy.toml`), and Cargo
  license and supply chain configuration files (`deny.toml`, `about.toml`, `osv-scanner.toml`).
- `src/findfmt/core.py`, `src/findfmt/_native_hooks.py`, `src/findfmt/_panic_replay.py`, &
  `src/findfmt/_fallback.py`: Unified runtime dispatch gateway, native classifier hook lifetime management,
  panic-fallback replay helpers, and pure-Python fallback module. Honors `FINDFMT_NO_EXTENSIONS=1` and routes
  `ImportError` or `pyo3_runtime.PanicException` cleanly to the pure-Python traversal and classification
  engines.
- `src/findfmt/cli/`: Command-line interface powered by `Typer` and `Rich`:
  - `main.py`: Primary `Typer` application (`app`) and CLI invocation entry point.
  - `options.py`, `_options_meta.py`, `_options_output.py`, `_options_traversal.py`: CLI option declarations
    (`--hidden`, `--tag`, `--list-tags`, `--format`, boolean negation pairs, etc.).
  - `runner.py`, `_runner_formatting.py`, `_format_provenance.py`: Execution pipeline coordinating traversal,
    format-precedence provenance, classification, formatting, and paging.
  - `config.py`, `_validation.py`, `config_schema.py`, `_config_converters.py`, `_config_paths.py`,
    `_config_trust.py`, `config_template.py`, `_config_reference_sections.py`,
    `_config_reference_sections_tail.py`, `file_config.py`, `env_config.py`: Layered configuration resolution,
    project trust boundaries, schema validation, and reference template generation (`pyproject.toml`,
    `.findfmt.toml`, XDG user configuration, `FINDFMT_*` environment variables, and CLI overrides).
  - `help.py`, `_help_text.py`: Categorized `--help`, `--help-all`, and man-page help rendering.
  - `output_sink.py`, `pager.py`, `_pager_helpers.py`, `_pager_stream.py`, `signals.py`: Atomic `--output`
    file writing, TTY auto-paging, and POSIX signal handling (`SIGINT` exit code `130`, `SIGPIPE` clean
    teardown).
  - `entrypoints.py`, `_entrypoints_argv.py`: Specialized CLI wrapper commands (`findfiles`, `findfilefmt`,
    `findfilemime`, `findfmt0`, `findshebang`, `findsummary`).
  - `diagnostics.py`, `_diagnostics_runtime.py`, `_tree_magic_diagnostics.py`, `summary.py`, `terminal.py`:
    Structured error diagnostics, runtime environment inspection, optional backend availability/fallback
    warnings, summary frequency tables, and terminal sanitization.
- `src/findfmt/traversal/`: Directory walking and filtering engine:
  - `engine.py`, `_walk_loop.py`, `_batch_dispatch.py`: Core traversal loop and batch classification dispatch
    yielding matched `FileInfo` records.
  - `ignore.py`, `_ignore_loader.py`, `_bounded_read.py`, `_git_dir.py`, `_dockerignore.py`, `_npm_files.py`,
    `_gitignore_nfa.py`, `_gitignore_nfa_eval.py`, `_gitignore_nfa_segments.py`: Hierarchical `.gitignore`,
    `.git/info/exclude`, global ignore, `.dockerignore`, and `package.json` `files` evaluation via linear-time
    Thompson NFAs (with `pathspec` retained for custom dialects).
  - `patterns.py`, `_glob_nfa.py`, `_glob_nfa_sparse.py`, `_glob_rules.py`, `filters.py`, `tags.py`,
    `_pruning.py`, `_descendants.py`: Linear-time glob pattern matching (`-P`, `-I`), tag/shebang filters, and
    directory pruning (`--prune`).
  - `boundaries.py`, `devices.py`, `symlinks.py`, `sorting.py`: Depth limits (`-L`), `--filelimit` /
    `--file-limit`, single-filesystem confinement (`-x`), symlink loop detection (`-l`), and deterministic
    sorting.
- `src/findfmt/classifier.py` & `src/findfmt/classifiers/`: File content inspection, extension/filename
  lookup, magic-byte sniffing, shebang interpreter extraction, `identify`, `mime_guess`, `infer`,
  `mimetype_detector` (`mimetype-detector`), `file_format` (`file-format`), `tree_magic` (`tree_magic_mini`),
  `magika` (`magika`), `mimetypes`, and optional `filetype` / `puremagic` backend priority chains, and Tier 4
  custom classifier registration (`protocol.py`, `registry.py`, `identify_backend.py`, `infer_backend.py`,
  `magic_rust_backends.py`, `magika_backend.py`, `tree_magic_backend.py`, `mimetypes_backend.py`,
  `filetype_backend.py`, `puremagic_backend.py`, `_puremagic_scan.py`, `_inspection.py`).
- `src/findfmt/formatters/`: Pluggable output serializers (`_factory.py`, `_factory_kwargs.py`,
  `_hierarchy.py`, `base.py`, `text.py`, `delimited.py`, `_delimited_helpers.py`, `_csv_table_helpers.py`,
  `structured.py`, `_ipynb_helpers.py`, `tree.py`, `_tree_helpers.py`, `visual.py`, `markup.py`,
  `html_formatter.py`, `_html_template.py`, `xml_formatter.py`, `_xml_sanitize.py`, `badges.py`, `glyphs.py`)
  supporting `text`, `table`, `tree`, `json`, `jsonl`, `yaml`, `ipynb`, `csv`, `csv-table`, `tsv`, `markdown`,
  `rst`, `xml`, and `html`.
- `src/findfmt/parsers/`: `--from-file` and `stdin` path-list parsers (`engine.py`, `_bounded_io.py`,
  `_input_reader.py`, `_online_batch.py`, `_sorting.py`, `flat_parser.py`, `tab_parser.py`,
  `symlink_parser.py`) supporting `--offline` virtual classification, NUL-delimited input, and root-boundary
  confinement (`--allow-outside-root`).
- `src/findfmt/models.py`, `_models_validation.py`, `ignore_sources.py`, `ignore_registry.py`, `metadata.py`,
  `sizes.py`, `exceptions.py`, `i18n.py`, `_i18n_locale.py`, `_i18n_numbers.py`, `utils/` (`hyperlinks.py`,
  `strings.py`, `_safe_which.py`, `_strings_internal.py`, `_time_format.py`): Core data models and validation,
  pluggable `IgnoreSource` contract and registry, POSIX metadata formatting, IEC/SI size formatting, domain
  exceptions, and GNU `gettext` internationalization (`src/findfmt/locale/`).
- `tools/`: Maintainer and CI automation scripts (`verify_quality.py`, `quality_cli.py`, `quality_steps.py`,
  `quality_steps_groups.py`, `quality_targets.py`, `quality_parity.py`, `dep_matrix.py`, `rust_coverage.py`,
  `rust_coverage_lcov.py`, `check_public_identity.py`, `line_linter.py`, `line_linter_config.py`,
  `suppression_auditor.py`, `suppression_config.py`, `rust_suppression_scanner.py`, `rust_lexer.py`,
  `api_surface.py`, `i18n.py`, `i18n_catalog.py`, `i18n_catalog_helpers.py`, `i18n_sync.py`,
  `i18n_sync_checks.py`, `i18n_translate.py`, `i18n_po_checks.py`, `i18n_po_format.py`, `i18n_po_parser.py`,
  `i18n_transport.py`, `i18n_validation.py`, `i18n_prompts.py`, `i18n_prompt_data.py`, `i18n_benchmark.py`,
  `i18n_benchmark_models.py`, `hatch_build.py`, `container_install_wheel.sh`, `build_localized_docs.sh`,
  `vale_commit_msg.sh`, `smoke_wheel.py`, `smoke_wheel_archive.py`, `release_notes.py`,
  `verify_release_version.py`, `verify_release_repo.py`, `sync_cli_docs.py`, `sync_cli_docs_checks.py`,
  `sync_codecov_components.py`, `codecov_component_rules.py`, `codecov_yaml_updater.py`, `sync_labels.py`,
  `sync_pre_commit_deps.py`, `sync_pre_commit_rewriters.py`, `generate_assets.py`, `benchmark.py`,
  `benchmark_cli.py`, `benchmark_backends.py`, `benchmark_scenarios.py`, `benchmark_models.py`,
  `benchmark_render.py`, `benchmark_runner.py`, `benchmark_topologies.py`, and GitHub Actions workflow helpers
  under `tools/workflows/`: `workflows/gh_api.py`, `workflows/auto_retry.py`,
  `workflows/auto_retry_classify.py`, `workflows/auto_retry_quota.py`, `workflows/validate_pr_title.py`,
  `workflows/docs_preview.py`, `workflows/welcome_contributor.py`, `workflows/celebrate_merge.py`,
  `workflows/verify_cyclonedx_sbom.py`, `workflows/verify_wheel_contents.py`,
  `workflows/ci_matrix_helpers.sh`, `workflows/ci_packaging_smoke.sh`, `workflows/ci_security_audit.sh`,
  `workflows/finalize_github_release.sh`, `workflows/release_provenance.sh`,
  `workflows/run_rust_fuzz_corpus.sh`, `workflows/verify_ci_gate.sh`, `workflows/verify_container_image.sh`,
  `workflows/verify_release_tag.sh`).
- `tests/`: Comprehensive `pytest` suites mirroring the source layout (`tests/unit/` organized into domain
  packages `test_classifiers/`, `test_cli/`, `test_configs/`, `test_core/`, `test_docs/`, `test_formatters/`,
  `test_i18n/`, `test_parsers/`, `test_rust/`, `test_security/`, `test_tools/`, `test_traversal/`, and
  `test_workflows/`, plus `tests/integration/`, `tests/fuzz/`, and `tests/test_parity.py`).

### 1.2. CLI Entry Points & Wrapper Commands

Defined under `[project.scripts]` in `pyproject.toml`:

| Command        | Entry Point                     | Default Behavior                                  |
| -------------- | ------------------------------- | ------------------------------------------------- |
| `findfmt`      | `findfmt.cli:main`              | Primary CLI with full flag and format control     |
| `findfiles`    | `findfmt.cli:main_findfiles`    | Equivalent to `findfmt --hidden`                  |
| `findfilemime` | `findfmt.cli:main_findfilemime` | Equivalent to `findfmt --hidden --list-tags`      |
| `findfilefmt`  | `findfmt.cli:main_findfilefmt`  | Equivalent to `findfmt --hidden --tag <TAG>`      |
| `findshebang`  | `findfmt.cli:main_findshebang`  | Equivalent to `findfmt --hidden --shebang <EXPR>` |
| `findfmt0`     | `findfmt.cli:main_findfmt0`     | Equivalent to `findfmt --hidden --print0`         |
| `findsummary`  | `findfmt.cli:main_findsummary`  | Equivalent to `findfmt --hidden --summary`        |

## 2. Development & Test Workflow

This project uses a `uv`-first Python toolchain alongside a stable Rust (`rustup`, `cargo`, `maturin`)
toolchain, strict static analysis, and `pre-commit` hooks.

### 2.1. Environment Setup, Rust Prerequisites, & Hybrid Builds

Install Python `>=3.11`, `uv`, and a stable Rust `>=1.93` toolchain (`rustup`, `rustfmt`, `clippy`):

```bash
# Provision stable Rust toolchain/components (also pinned via rust-toolchain.toml) and Cargo quality binaries
rustup toolchain install stable
rustup component add rustfmt clippy llvm-tools-preview
cargo install --locked cargo-llvm-cov cargo-audit cargo-deny cargo-machete

# Sync virtual environment, Python groups, and editable findfmt._rust_ext build
uv sync --all-groups

# Fast incremental rebuild of findfmt._rust_ext during Rust development
uv run maturin develop --manifest-path findfmt_rs/Cargo.toml

# Build native abi3 wheel or Cargo-free pure-Python fallback wheel
uv build
HATCH_MATURIN_DISABLE=1 uv build --wheel
```

### 2.2. Running Tests & Debugging Backends

```bash
# Execute the complete test suite with pytest (enforces 100% statement and branch coverage)
uv run pytest

# Force pure-Python fallback at runtime and inspect active backend diagnostics
FINDFMT_NO_EXTENSIONS=1 uv run pytest
uv run findfmt --diagnostics

# Run Rust unit tests via the rlib target and capture Rust panic backtraces
cargo test --manifest-path findfmt_rs/Cargo.toml --no-default-features
RUST_BACKTRACE=1 uv run pytest

# Collect unified 100% Python (pytest-cov) and Rust (cargo-llvm-cov) coverage
uv run python tools/rust_coverage.py --pytest-cov

# Run the full local quality verification suite
uv run python tools/verify_quality.py
```

### 2.3. Linting, Formatting, and Pre-Commit

Before committing code, ensure all Python, Rust, and `pre-commit` checks pass cleanly:

```bash
# Run all pre-commit hooks across the repository
uv run pre-commit run --all-files --show-diff-on-failure

# Run Python and Rust linters, formatters, type checkers, and license audits directly
uv run ruff check
uv run ruff format --check
uv run ty check
cargo fmt --manifest-path findfmt_rs/Cargo.toml --check
cargo check --manifest-path findfmt_rs/Cargo.toml --locked
cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --lib -- -D warnings
cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --no-default-features --all-targets -- -D warnings
cargo fetch --manifest-path findfmt_rs/Cargo.toml --locked
cargo deny --manifest-path findfmt_rs/Cargo.toml --offline check licenses bans sources
cargo machete findfmt_rs
cargo package --list --manifest-path findfmt_rs/Cargo.toml --allow-dirty
```

When modifying public symbols in `__all__` or translatable strings wrapped in `_()` / `ngettext()`:

```bash
# Regenerate public API surface snapshot after intentional public API updates
uv run python tools/api_surface.py --write

# Extract, AI-translate, validate, and compile gettext message catalogs
uv run python -m tools.i18n extract
uv run python -m tools.i18n translate <locale> --dry-run
uv run python -m tools.i18n validate
uv run python -m tools.i18n compile
```

## 3. Coding Standards & Conventions

- **Python Version & Type Hinting:** Target Python `>=3.11` (tested through Python `3.15` and `3.16-dev`).
  Include `from __future__ import annotations` in every Python module and provide complete, strict type
  annotations verified by `ty`.
- **CLI & Output:** Use `Typer` for command definitions and `Rich` (via `src/findfmt/cli/diagnostics.py`,
  `src/findfmt/cli/terminal.py`, and `src/findfmt/cli/output_sink.py`) for terminal tables, panels, streams,
  and error displays. Do not use raw `print()` statements for core CLI output or errors.
- **Error Handling & Exit Codes:** Fail gracefully with descriptive, localized diagnostics via
  `src/findfmt/cli/diagnostics.py` rather than unhandled tracebacks, honoring the formal exit-code contract
  (`0` success, `1` runtime error or `--exit-status` no-match, `2` usage/configuration error, `130` `SIGINT`).
- **Zero Unjustified Suppressions:** `tools/suppression_auditor.py` runs in strict mode. Never add blanket or
  unapproved `# noqa`, `# type: ignore`, `# ty: ignore[...]`, or `# pragma: no cover` comments; resolve root
  causes directly in code and types.
- **Internationalization & Prose:** Wrap user-facing CLI strings in `_()` or `ngettext()` from `findfmt.i18n`,
  keep `.po`/`.pot` location comments relative (`tools/i18n.py`), and ensure Markdown files pass `mdformat`,
  `pymarkdown`, `codespell`, and `vale`.

## 4. Refactoring & File Decomposition Policy

- **350-Line Ceiling:** `tests/unit/test_configs/test_package_invariants.py` hard-enforces a **350-line**
  maximum on every `.py`, `.pyi`, and `.rs` file under `src/findfmt/`, `findfmt_rs/{src,tests,fuzz}/`,
  `tools/`, and `tests/` (while `tools/line_linter.py` enforces 500 lines for Python/Rust and 600 lines for
  Markdown/YAML).
- **No Obfuscation:** If a file grows too large, **do not** resort to one-liners, nested inline helper
  functions, or dense compression to stay under the limit.
- **Mandatory File Splitting:** Proactively create new files (for example, splitting utilities out of
  monolithic entry points or breaking down large test suites) and import them cleanly. Modular readability
  always overrides file-count minimization.

## 5. AI Agent Guidelines & Behavioral Boundaries

- **Preserve Modularity:** Never dump new CLI flags, matchers, or format rules into monolithic functions. Keep
  concerns strictly separated between gateway dispatch (`src/findfmt/core.py` and `src/findfmt/_fallback.py`),
  native acceleration (`findfmt_rs/` and `src/findfmt/_rust_ext.pyi`), discovery (`src/findfmt/traversal/`),
  classification (`src/findfmt/classifier.py`), and presentation (`src/findfmt/formatters/` and
  `src/findfmt/cli/`).
- **Test Coverage:** Every bug fix, new file format tag, or CLI feature must be accompanied by corresponding
  unit tests in `tests/` maintaining **100% statement and branch coverage**.
- **Atomic Changes:** Make clean, isolated modifications that respect `pre-commit` formatting, linting,
  line-count (`tools/line_linter.py`), suppression-audit (`tools/suppression_auditor.py`), and type-checking
  (`ty`) rules.
