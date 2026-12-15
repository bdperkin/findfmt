# Rust Code Quality & Dependency Hygiene ADR

This document records the Architecture Decision Record (ADR) and evaluation matrix for Rust-native formatting,
compiler lints, complexity thresholds, manifest hygiene, and dependency checks in `findfmt` (Issue
[#761](https://github.com/bdperkin/findfmt/issues/761), Parent Epic
[#587](https://github.com/bdperkin/findfmt/issues/587)).

______________________________________________________________________

## 1. Context & Evaluation Criteria

`findfmt` ships the `findfmt_rs` native extension crate (`findfmt._rust_ext`) alongside the pure-Python
package in `src/findfmt/`. To match the Python quality suite (`ruff`, `ty`, `vulture`, `xenon`, `interrogate`,
and `suppression_auditor.py`), the project evaluated 11 Rust tooling candidates across four criteria:

1. **Signal-to-Noise Ratio**: Does the check catch real defects, visibility leaks, complexity spikes, or dead
   dependencies without noisy false positives on `PyO3` `cdylib` bindings?
2. **Toolchain Requirements**: Does the check run on stable Rust (`channel = "stable"`, `MSRV` `1.93`), or
   does it require a nightly compiler?
3. **CI & Local Speed**: Can contributors run the check locally inside `pre-commit` or
   `tools/verify_quality.py` and in CI via prebuilt binaries (`taiki-e/install-action`) without compiling
   heavy Cargo subcommands from source?
4. **Configuration Surface**: Does configuration live cleanly inside `rust-toolchain.toml` or `findfmt_rs/`
   without duplicating rules across Python and Rust?

______________________________________________________________________

## 2. Evaluation Matrix (11 Candidates)

| Candidate                             | Toolchain & Speed                                   | Config Surface                          | Decision                                                  | Rationale                                                                                                                                                                            |
| :------------------------------------ | :-------------------------------------------------- | :-------------------------------------- | :-------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **`rustup` & `cargo`**                | Stable (`MSRV` `1.93`), `0s`                        | `rust-toolchain.toml`, `Cargo.toml`     | **Adopt**                                                 | Pins `stable` (`rustfmt`, `clippy`, `llvm-tools-preview`) while preserving `rust-version = "1.93"`.                                                                                  |
| **`rustfmt` (`cargo fmt`)**           | Stable (`style_edition = "2024"`), `< 0.2s`         | `findfmt_rs/rustfmt.toml`               | **Adopt (stable) / Skip (nightly)**                       | Enforces `max_width = 100`, `reorder_imports`, and `2024` vertical trailing commas; skips nightly `imports_granularity`.                                                             |
| **`rustc` unused & visibility**       | Stable, bundled with `cargo check`                  | `findfmt_rs/Cargo.toml`                 | **Adopt**                                                 | Denies `unused`, `unused_qualifications`, `unreachable_pub`, and `unsafe_code` in `[lints.rust]`.                                                                                    |
| **`rustc` `missing_docs`**            | Stable, bundled with `cargo check`                  | `findfmt_rs/Cargo.toml`                 | **Adopt**                                                 | Sets `missing_docs = "deny"` on public crate items, matching `interrogate` `100%` docstring coverage.                                                                                |
| **`clippy` (`cargo clippy`)**         | Stable, `~1s` incremental                           | `findfmt_rs/Cargo.toml`                 | **Adopt**                                                 | Enforces `-D warnings` across `--lib`, `--no-default-features --all-targets`, and optional feature `--lib`, plus `dbg_macro`/`unwrap_used` denials.                                  |
| **`clippy::pedantic`**                | Stable, bundled with `clippy`                       | `findfmt_rs/Cargo.toml`                 | **Adopt**                                                 | Enables `pedantic` (`warn` escalated via `-D warnings`) with five narrow `PyO3` `too_many_arguments` exceptions ([#594](https://github.com/bdperkin/findfmt/issues/594)).            |
| **`clippy::cognitive_complexity`**    | Stable, bundled with `clippy`                       | `findfmt_rs/clippy.toml`                | **Adopt**                                                 | Caps cognitive complexity at `15` across library and test targets, matching the Python `xenon` Grade B ceiling.                                                                      |
| **`cargo-sort` vs. `taplo`**          | Prebuilt `taplo`, `< 0.1s`                          | `taplo.toml`, `.pre-commit-config.yaml` | **Adopt (`taplo`) / Skip (`cargo-sort`)**                 | `taplo` formats and lints `pyproject.toml`, `rust-toolchain.toml`, and `findfmt_rs/**/*.toml` without dual-formatter drift ([#742](https://github.com/bdperkin/findfmt/issues/742)). |
| **`cargo-deny`**                      | Stable prebuilt, `< 0.2s` offline                   | `findfmt_rs/deny.toml`                  | **Adopt (offline + CI advisories)**                       | Runs `--offline check licenses bans sources` in `verify_quality.py`, while `tools/workflows/ci_security_audit.sh` runs `cargo audit` and `cargo deny check`.                         |
| **`cargo-machete` vs. `cargo-udeps`** | Stable (`machete`, `< 0.05s`) vs. Nightly (`udeps`) | `Cargo.toml`, `fuzz/Cargo.toml`         | **Adopt (`cargo-machete`) / Skip (`cargo-udeps`)**        | `cargo-machete` scans crates on stable Rust in milliseconds without per-test-target false positives; `cargo-udeps` requires nightly.                                                 |
| **`clippy::cargo` & `cargo package`** | Stable, `< 0.2s`                                    | `findfmt_rs/Cargo.toml`                 | **Adopt (`cargo` + `package --list`) / Skip (`publish`)** | `publish = false` bundles `findfmt_rs` into Python wheels and `sdist` archives; `clippy::cargo` and `cargo package --list` validate manifests.                                       |

______________________________________________________________________

## 3. Architectural Rationale & Edge Cases

### 3.1. Split `cargo clippy` Target Invocations for `PyO3`

Enabling `pyo3/extension-module` (the default feature on `findfmt_rs`) instructs Cargo to leave `libpython` C
API symbols unresolved at link time so the host Python interpreter resolves them dynamically on import.
Linking standalone Rust unit-test and `proptest` executables under `--all-targets --all-features` therefore
fails at the system linker. `tools/quality_steps.py` and `.pre-commit-config.yaml` instead run three
complementary `clippy` passes:

```bash
# Default PyO3 extension-module cdylib bindings (py_bridge.rs, py_walker.rs, lib.rs)
cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --lib -- -D warnings

# Standalone rlib core, inline #[cfg(test)] unit tests, and proptest targets
cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --no-default-features --all-targets -- -D warnings

# Opt-in optional classifier Cargo features (tree_magic, magika)
cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --lib \
  --features classifier-tree-magic,classifier-magika -- -D warnings
```

### 3.2. Stable `rustfmt` vs. Nightly Import Grouping

`rustfmt` reserves `imports_granularity`, `group_imports`, and explicit `trailing_comma` configuration keys
for the nightly compiler channel, emitting unstable-option warnings on stable Rust. Setting `edition = "2024"`
and `style_edition = "2024"` in `findfmt_rs/rustfmt.toml` provides stable vertical trailing commas,
deterministic `use` sorting (`reorder_imports = true`), module sorting (`reorder_modules = true`), and
shorthand idioms (`use_field_init_shorthand = true`, `use_try_shorthand = true`) with zero nightly coupling.

### 3.3. Surfaced Findings & Follow-Up Tracking

Evaluating the codebase against the stricter lint and dependency suite surfaced four concrete cleanup items:

1. **Internal Crate Visibility (`unreachable_pub`)**: Narrowed `63` internal `pub` items across submodule
   boundaries to `pub(crate)`, leaving only the intentional `findfmt_rs` public API surface exported.
2. **Redundant Path Qualifications (`unused_qualifications`)**: Removed redundant module prefixes across
   library and test targets.
3. **Test Cognitive Complexity (`> 15`)**: Decomposed seven monolithic Rust test functions (previously scoring
   `17`–`20`) into focused scenario tests so both production and test code satisfy `<= 15`.
4. **Unused `ignore` Crate Dependency**: `findfmt_rs/Cargo.toml` retained a placeholder `ignore = "0.4"` entry
   (`use ignore as _;` in `findfmt_rs/src/lib.rs`) from the initial workspace bootstrap before `#582` built
   `gitignore.rs` on `globset`. Issue [#773](https://github.com/bdperkin/findfmt/issues/773) removed
   `ignore = "0.4"` and regenerated `THIRD_PARTY_LICENSES.md` via `cargo-about`.
