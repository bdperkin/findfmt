# Contributing to findfmt

Thank you for your interest in contributing to `findfmt`! We welcome contributions ranging from bug reports
and documentation fixes to major features.

For architecture guides, API reference, and user tutorials, consult our online documentation at
[https://bdperkin.github.io/findfmt](https://bdperkin.github.io/findfmt). For the technical architecture
reference, file decomposition policy, and behavioral standards for AI coding agents and developers, see
[AGENTS.md](AGENTS.md).

## 1. Reporting Issues & Proposing Features

We use structured GitHub Issue Forms to ensure essential reproduction details and context are provided
upfront:

- **[Bug Reports](https://github.com/bdperkin/findfmt/issues/new?template=bug_report.yml)**: Report unexpected
  behavior, incorrect exit codes, or CLI crashes with command invocations and environment details.
- **[New Format / Tag Requests](https://github.com/bdperkin/findfmt/issues/new?template=new_format_request.yml)**:
  Propose new classification tags, MIME types, or shebang patterns with a minimal snippet or fixture.
- **[Misclassification Reports](https://github.com/bdperkin/findfmt/issues/new?template=misclassification_report.yml)**:
  Report misidentified files or directory traversal edge cases (`.gitignore`, `--hidden`, `--no-ignore`).
- **[Feature Requests](https://github.com/bdperkin/findfmt/issues/new?template=feature_request.yml)**: Propose
  new CLI flags, output formatters, or Python API enhancements.
- **[Documentation Improvements](https://github.com/bdperkin/findfmt/issues/new?template=documentation.yml)**:
  Report typos, unclear phrasing, or missing documentation guides.
- **Security Inquiries**: For security vulnerabilities, follow our private reporting process via
  [GitHub Security Advisories](https://github.com/bdperkin/findfmt/security/advisories/new).

## 2. Issue & Pull Request Label Taxonomy

We organize issues and pull requests using a structured, prefixed label taxonomy:

- **`area:*` (Codebase Subsystems)**:
  - `area:cli`: Command line interface, arguments, output formatters.
  - `area:classifier`: File content inspection, MIME detection, shebang parsing.
  - `area:traversal`: Directory walking, `.gitignore` rules, symlinks, filtering.
  - `area:format`: Output formatting, tables, trees, JSON, XML, HTML.
  - `area:i18n`: Internationalization and localization catalogs.
  - `area:packaging`: PyPI packages, wheels, Docker images, dependencies.
  - `area:docs`: Documentation guides, API reference, man pages, README.
  - `area:rust`: Rust extension crate (`findfmt_rs`), PyO3 bindings, and `maturin` build integration.
- **`os:*` (Operating Systems)**:
  - `os:linux`, `os:macos`, `os:windows`: Platform-specific behaviors and tests.
- **`status:*` (Triage & Review Workflow)**:
  - `status:needs-info`: Awaiting author reproduction details or answers.
  - `status:needs-reproduction`: Bug requires a confirmed minimal reproduction.
  - `status:blocked`: Blocked on an external dependency or prerequisite PR.
  - `status:in-review`: Actively under code review.
  - `status:ready-to-merge`: Approved and queued for merge upon CI success.
- **`priority:*` (Urgency & Severity)**:
  - `priority:critical`, `priority:high`, `priority:medium`, `priority:low`.
- **`size:*` (Effort Estimation)**:
  - `size:S`, `size:M`, `size:L`, `size:XL`.
- **`format:*` (Classification Families)**:
  - `format:python`, `format:shell`, `format:data`, `format:binary`, `format:markup`.
- **`type:*` & Core Tags**:
  - `type:chore`, `type:rfc`, `bug`, `enhancement`, `documentation`, `security`.

## 3. Development Setup

`findfmt` uses `uv` for Python package management alongside a stable Rust toolchain (`>=1.93`, edition 2024)
and `maturin` (`hatch-maturin-build`) to compile the `findfmt_rs/` PyO3 native extension into
`findfmt._rust_ext`.

1. **Install Rust Toolchain Prerequisites**:

   Install [`rustup`](https://rustup.rs/) with `rustfmt`, `clippy`, and `llvm-tools-preview` (plus
   `cargo-llvm-cov`, `cargo-audit`, `cargo-deny`, `cargo-machete`, and `cargo-about` for coverage, security
   auditing, and Cargo dependency updates):

   ```bash
   rustup toolchain install stable
   rustup component add rustfmt clippy llvm-tools-preview
   cargo install --locked cargo-llvm-cov cargo-audit cargo-deny cargo-machete cargo-about
   ```

2. **Fork and Clone**:

   ```bash
   git clone https://github.com/bdperkin/findfmt.git
   cd findfmt
   ```

3. **Sync Dependencies & Build Editable Extension**:

   ```bash
   uv sync --all-groups
   ```

   During iterative Rust work in `findfmt_rs/`, recompile the in-tree `findfmt._rust_ext` extension directly
   with `maturin`:

   ```bash
   uv run maturin develop --manifest-path findfmt_rs/Cargo.toml
   ```

   To build a pure-Python `py3-none-any` wheel without invoking `maturin` or `cargo` (for example, in
   documentation-only or Rust-free environments), set `HATCH_MATURIN_DISABLE=1`:

   ```bash
   HATCH_MATURIN_DISABLE=1 uv build --wheel
   ```

4. **Install Pre-Commit Hooks & Sync Vale Styles**:

   ```bash
   uv run pre-commit install
   uv run pre-commit run vale-sync --hook-stage manual --all-files
   ```

### 3.1. Debugging Hybrid Python-Rust Code

- **Inspect Extension & Active Backend State**: Run `uv run findfmt --diagnostics` (or
  `uv run python -c "import findfmt; print(findfmt.is_rust_extension_loaded(), findfmt.get_active_backend())"`)
  to confirm whether `findfmt._rust_ext` is loaded and which execution backend is active.
- **Isolate Pure-Python vs. Native Behavior**: Prefix any CLI command or `pytest` invocation with
  `FINDFMT_NO_EXTENSIONS=1` to bypass `findfmt._rust_ext` and route execution through
  `src/findfmt/_fallback.py` without uninstalling the compiled binary:
  ```bash
  FINDFMT_NO_EXTENSIONS=1 uv run pytest
  FINDFMT_NO_EXTENSIONS=1 uv run findfmt --diagnostics
  ```
- **Rust Unit Tests, Coverage & Backtraces**: Because `findfmt_rs/Cargo.toml` declares
  `crate-type = ["cdylib", "rlib"]` with `extension-module` gated as a default feature, run standalone Rust
  unit tests with `--locked --no-default-features` (and optionally test all feature-gated classifiers with
  `--features classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika`),
  collect unified Python + Rust coverage via `tools/rust_coverage.py --pytest-cov`, and enable
  `RUST_BACKTRACE=1` to inspect panics across the PyO3 boundary:
  ```bash
  cargo test --manifest-path findfmt_rs/Cargo.toml --locked --no-default-features
  uv run python tools/rust_coverage.py --pytest-cov
  RUST_BACKTRACE=1 uv run pytest -k core_gateway
  ```
- **Interactive Native Debugging**: Build a debug extension
  (`uv run maturin develop --manifest-path findfmt_rs/Cargo.toml`) and attach `rust-lldb` or `rust-gdb` to the
  virtual environment interpreter
  (`rust-lldb -- .venv/bin/python -m pytest tests/unit/test_core/test_core_gateway.py`).

## 4. Quality and Testing Standards

All pull requests must satisfy our coding standards, testing policy, and automated quality gate before
merging:

- **Coding Standards**:
  - **Python**: Contributions must follow [PEP 8](https://peps.python.org/pep-0008/),
    [PEP 257](https://peps.python.org/pep-0257/) (Google-style docstrings verified by `interrogate` and `ruff`
    `D` rules), and [PEP 484](https://peps.python.org/pep-0484/) strict type annotations
    (`from __future__ import annotations`, verified by `ty`), adhering to the `ruff` rules in `pyproject.toml`
    and the 350-line per-file ceiling documented in [AGENTS.md](AGENTS.md).
  - **Rust**: Contributions to `findfmt_rs/` must follow the official
    [Rust Style Guide](https://doc.rust-lang.org/style-guide/) enforced by `rustfmt`
    (`findfmt_rs/rustfmt.toml`) and `clippy` (`clippy::pedantic`, `#![forbid(unsafe_code)]`, and denied
    `unwrap_used`, `expect_used`, and `dbg_macro` lints in `findfmt_rs/Cargo.toml`).
- **New Functionality & Regression Testing Policy**: Every new feature, CLI option, output formatter,
  classifier rule, and bug fix **must** include automated unit and/or integration tests (including targeted
  regression tests for every fixed defect) maintaining **100% Python statement and branch coverage**
  (`pytest --cov-fail-under=100`) and **100% Rust line coverage** (`tools/rust_coverage.py`).
- **Full Verification Suite**:
  ```bash
  uv run python tools/verify_quality.py
  ```
- **Pre-Commit Quality Suite**: Run all pre-commit hooks across the repository (including the local
  `no-commit-to-branch` guardrail against direct commits to `main`, `check-xml`, and `pretty-format-json`):
  ```bash
  uv run pre-commit run --all-files --show-diff-on-failure
  ```
  The flag prints the diff when hooks modify files. Stage the fixes and run the command again. Include
  `--show-diff-on-failure` in new automated invocations of `pre-commit run --all-files`. Manual-stage hooks
  (`identity`, `vale-sync`, and the online `uv-audit` vulnerability check) run on demand:
  ```bash
  uv run pre-commit run identity --hook-stage manual --all-files
  uv run pre-commit run uv-audit --hook-stage manual --all-files
  ```
- **100% Test Coverage**: Every line and branch must be covered.
  ```bash
  uv run pytest
  ```
- **Strict Linting and Formatting**: Python files are linted and formatted with `ruff`, and Markdown files are
  formatted with `mdformat` (with `mdformat-frontmatter`, `mdformat-gfm`, and `mdformat-ruff`); both
  `uv run mdformat` and the `mdformat` pre-commit hook share `.mdformat.toml`:
  ```bash
  uv run ruff check
  uv run ruff format --check
  uv run mdformat --check *.md docs/
  ```
- **Strict Type Checking & Rust Static Analysis**: Verify Python type annotations (including
  `src/findfmt/_rust_ext.pyi`) with `ty` and verify Rust formatting, compilation, and lints (including
  optional classifier features) with `rustfmt`, `cargo check`, and `clippy`:
  ```bash
  uv run ty check
  cargo fmt --manifest-path findfmt_rs/Cargo.toml --check
  cargo check --manifest-path findfmt_rs/Cargo.toml --locked
  cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --lib -- -D warnings
  cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --no-default-features --all-targets -- -D warnings
  cargo clippy --manifest-path findfmt_rs/Cargo.toml --locked --no-default-features \
    --features classifier-file-format,classifier-mimetype-detector,classifier-tree-magic,classifier-magika \
    --all-targets -- -D warnings
  ```
- **Documentation Build Verification**: Ensure Sphinx HTML builds cleanly with zero warnings (`-W`):
  ```bash
  uv run sphinx-build -M html docs/source docs/_build -W
  ```
- **Prose and Documentation Linting**: All Markdown files (`.md`) are linted using [Vale](https://vale.sh/)
  with style rules defined in `.vale.ini` and project vocabulary in `.github/styles/`:
  ```bash
  vale *.md docs/
  ```
- **CI/CD Static Security Analysis & Schema Validation**: GitHub Actions workflows (`.github/workflows/`),
  `.github/codecov.yml`, `.github/dependabot.yml`, `.github/ISSUE_TEMPLATE/`, `.github/mergify.yml`,
  `.github/renovate.json`, `.readthedocs.yaml`, and `.pre-commit-config.yaml` are audited with
  [zizmor](https://github.com/zizmorcore/zizmor) and validated against SchemaStore JSON schemas with
  [check-jsonschema](https://github.com/python-jsonschema/check-jsonschema) (including mandatory per-job
  `timeout-minutes`) in pre-commit and CI:
  ```bash
  uvx zizmor .github/ .pre-commit-config.yaml
  uv run pre-commit run check-github-workflows --all-files
  uv run pre-commit run check-github-workflows-require-timeout --all-files
  ```
  Suppress accepted `zizmor` risks inline with `# zizmor: ignore[<audit>] -- <reason>`; every suppression must
  include a justification comment after `--`.
- **Vulnerability, IaC, Container & SBOM Scanning (Trivy)**: GitHub Actions runs
  [Aqua Security Trivy](https://github.com/aquasecurity/trivy) across repository lockfiles (`uv.lock`,
  `findfmt_rs/Cargo.lock`, `findfmt_rs/fuzz/Cargo.lock`, `.clusterfuzzlite/requirements.txt`), `Dockerfile`/
  IaC misconfigurations, secrets, and licenses in `.github/workflows/trivy.yml` (uploading SARIF to GitHub
  Code Scanning and validating a CycloneDX JSON SBOM via `tools/workflows/verify_cyclonedx_sbom.py`), audits
  both `findfmt_rs/Cargo.lock` and `findfmt_rs/fuzz/Cargo.lock` alongside `uv.lock` in
  `tools/workflows/ci_security_audit.sh`, and scans built container images plus CycloneDX image SBOMs in
  `.github/workflows/_ci-deps-container.yml` and `.github/workflows/release.yml` using `.trivyignore.yaml`.
  Because Trivy is a standalone Go binary that downloads an online vulnerability database rather than a PyPI
  package, it is kept optional locally rather than mandated in `pre-commit` or `tools/verify_quality.py`; run
  it locally via `trivy` or a container runtime:
  ```bash
  trivy fs --scanners vuln,misconfig,secret,license --severity HIGH,CRITICAL \
    --skip-dirs .git,.venv,findfmt_rs/target --ignorefile .trivyignore.yaml .
  trivy image --scanners vuln,misconfig,secret --severity HIGH,CRITICAL \
    --ignore-unfixed --ignorefile .trivyignore.yaml findfmt:verify
  ```
  When triaging findings in `.trivyignore.yaml`, scope rule exceptions narrowly with `paths:`, document the
  technical justification in `statement:`, and attach an explicit `expired_at: YYYY-MM-DD` review date to any
  temporary `vulnerabilities:` suppression.
- **Public API Snapshot**: `tests/unit/test_tools/test_api_surface.py` fails when a name in any module's
  `__all__` (or its signature) changes. For intentional changes, regenerate the snapshot and record the change
  in `CHANGELOG.md` (see the API stability policy in the documentation):
  ```bash
  uv run python tools/api_surface.py --write
  ```
- **Rust Dependency License Auditing**: When adding or updating Cargo dependencies in `findfmt_rs/Cargo.toml`,
  verify OSI-permissive license, duplicate-crate, and registry-source compliance with `cargo-deny`
  (`findfmt_rs/deny.toml`) and regenerate `THIRD_PARTY_LICENSES.md` with `cargo-about`
  (`findfmt_rs/about.toml`):
  ```bash
  cargo deny --manifest-path findfmt_rs/Cargo.toml check licenses bans sources
  cargo about generate --all-features --manifest-path findfmt_rs/Cargo.toml --config findfmt_rs/about.toml \
    findfmt_rs/about.hbs -o THIRD_PARTY_LICENSES.md
  ```
- **Localization Tooling & Message Catalogs**: Wrap runtime user-facing strings in `_()` or `ngettext()` from
  `findfmt.i18n`, use deferred `N_()` markers for module-level help, panel, and config-reference constants so
  `--locale` translates at runtime, and keep Rich markup tags outside translated strings. For an offline
  workflow, extract the POT template, update all `.po` catalogs, complete any new translations and resolve
  fuzzy entries, then validate and compile (or use `sync` / `translate <locale> --dry-run` for AI-assisted
  translation workflows):
  ```bash
  uv run python -m tools.i18n extract
  uv run python -m tools.i18n update
  # Complete new translations and resolve fuzzy entries in src/findfmt/locale/*/LC_MESSAGES/findfmt.po
  uv run python -m tools.i18n validate
  uv run python -m tools.i18n compile
  ```
  The documentation has its own Sphinx catalogs under `docs/source/locale/`. After changing documentation
  text, regenerate and check them:
  ```bash
  make -C docs intl-update   # extract strings and update every language's .po catalog
  make -C docs html-all      # compile catalogs and build all languages
  ```
  `intl-update` drops obsolete `#~` entries (`--no-obsolete`). Changed paragraphs are kept and marked fuzzy
  for review, but a translation whose source text was removed is deleted.
  `tests/unit/test_docs/test_docs_catalogs.py` fails when a page has no catalog in some language.

### 4.1. Dependency Resolution Testing

`findfmt` validates dependency declarations in `pyproject.toml` across `uv` resolution strategies (`highest`,
`lowest`, `lowest-direct`), pre-release policies (`disallow`, `allow`, `if-necessary`, `explicit`,
`if-necessary-or-explicit`), and fork strategies (`fewest`, `requires-python`). Pull requests run a 2-cell
smoke matrix in `.github/workflows/_ci-deps-container.yml` (orchestrated by `.github/workflows/ci.yml`:
**M1**: `lowest-direct` + `disallow`; **M2**: `highest` + `allow`), while
`.github/workflows/dependency-matrix.yml` runs all 6 pruned cells (**M1–M6**) nightly and via
`workflow_dispatch` (see `docs/source/quality/dependency_matrix.md`).

Run the dependency matrix locally in isolated temporary virtual environments via `tools/verify_quality.py`:

```bash
uv run python tools/verify_quality.py --smoke
uv run python tools/verify_quality.py --full
uv run python tools/verify_quality.py --resolution lowest-direct --prerelease disallow --fork-strategy fewest
```

When a matrix cell fails, `tools/verify_quality.py` prints a three-stage diagnostic report:

1. **Inspect `uv pip tree` and Version Deltas**: Review Stage 1 (`uv pip tree`) and Stage 2 (deltas against
   `uv.lock`) to identify which downgraded or pre-release package triggered the failure.
2. **Bisect and Raise Lower Bounds**: If `lowest-direct` (**M1**/**M4**) or transitive `lowest` (**M5**)
   fails, test candidate versions in an ephemeral environment (`uv pip install --python <venv> <pkg>==<ver>`),
   update the minimum floor in `pyproject.toml` (`[project].dependencies` or `[dependency-groups].test`), and
   run `uv lock`.
3. **Handle Upstream Pre-Releases**: If `prerelease=allow` (**M2**/**M4**) fails due to an upstream alpha,
   beta, or release candidate, update the affected call site or add a temporary upper-bound constraint in
   `pyproject.toml`.

### 4.2. Multi-Python Local Test Runner

`tools/verify_quality.py` serves as the unified local runner for both dependency resolution matrices and
multi-Python interpreter testing (`3.11` through `3.15`). It reads the supported Python version list directly
from the `Programming Language :: Python :: 3.X` classifiers in `pyproject.toml`, executes each interpreter
inside an isolated temporary `uv` virtual environment, and automatically skips interpreters that are not
installed locally:

```bash
# List all configured Python interpreter sessions (py3.11-py3.15) and dependency matrix cells
uv run python tools/verify_quality.py --list

# Run the test suite across every supported Python interpreter installed locally (3.11-3.15)
uv run python tools/verify_quality.py --all-pythons

# Run the test suite against a specific subset of Python versions
uv run python tools/verify_quality.py --pythons 3.11,3.15
```

For the evaluation comparing `tools/verify_quality.py` against `nox`, `tox` + `tox-uv`, Hatch environments,
and standalone command runners, see `docs/source/quality/dependency_matrix.md`.

## 5. Commit Guidelines

We use [Conventional Commits](https://www.conventionalcommits.org/) to power our automated semantic release
and changelog pipelines:

- `feat:` A new feature (triggers minor release)
- `fix:` A bug fix (triggers patch release)
- `docs:` Documentation only changes
- `style:` Code style / formatting changes
- `refactor:` Code restructuring without behavior changes
- `perf:` Performance improvements
- `test:` Test additions or fixes
- `ci:` CI workflow changes
- `build:` Build system or dependency changes
- `chore:` Maintenance tasks
- `revert:` Reverts a previous commit
- `sec:` Security hardening and vulnerability fixes

Pull request titles must also follow Conventional Commits (validated in CI by
`.github/workflows/pr-title.yml`) because squash-merged pull request titles become commit subjects on `main`
and populate automated draft release notes.

### 5.1. Developer Certificate of Origin (DCO)

All contributions to `findfmt` are subject to the
[Developer Certificate of Origin (DCO) version 1.1](https://developercertificate.org/). By adding a
`Signed-off-by:` trailer to your commits, you certify that you authored the contribution or otherwise have the
legal right to submit it under the project's [MIT License](LICENSE):

```bash
git commit -s -m "feat: add support for MIME categories"
```

## 6. Pull Request & Review Process

1. **Branch & Tag Protection**: Direct pushes, force pushes, and branch deletions on `main` are blocked by the
   `Protect main` GitHub Repository Ruleset (`~DEFAULT_BRANCH`), and release tags (`refs/tags/v*`) are
   protected by the `Protect release tags` Ruleset—both enforced for all collaborators and administrators
   (empty bypass list), requiring pull requests, resolved review threads, linear history (squash merges), and
   a passing `CI Gate` check on `main`.
2. **Feature Branches**: Create a dedicated feature branch off the latest `main` (e.g.,
   `feature/issue-number-short-description`).
3. **Local Verification**: Ensure all tests, typing, and quality gates pass locally before opening a PR:
   ```bash
   uv run pre-commit run --all-files --show-diff-on-failure
   uv run python tools/verify_quality.py
   vale *.md docs/
   ```
4. **Code Review & Quality Gates**:
   - Every PR triggers our full automated CI suite (Ubuntu across Python 3.11–3.15 plus experimental 3.16-dev,
     and macOS and Windows on Python 3.11 and 3.15; native `findfmt._rust_ext` and pure-Python
     `HATCH_MATURIN_DISABLE=1` fallback wheel checks; 100% test and branch coverage, strict `ty` type
     checking, pre-commit suite, CodeQL, Trivy, zizmor, ClusterFuzzLite, Vale prose linting, container smoke
     tests—skipped automatically on `TODO.md`-only PRs—and dependency review) and automated AI review via
     CodeRabbit (`.coderabbit.yaml`). All status checks must pass before merging.
   - **Draft PR Fast-Iteration Path**: Opening a Draft PR (`gh pr create --draft`) runs the fast
     `ubuntu-latest` CI suite alongside automated CodeRabbit AI review (`reviews.auto_review.drafts: true` in
     `.coderabbit.yaml`) while skipping `macos-latest` and `windows-latest` matrix builds during rapid push
     and review cycles. Once ready for final validation, run `gh pr ready` (`ready_for_review` event) to
     trigger the full `ubuntu-latest`, `macos-latest`, and `windows-latest` gating matrix required before
     merging to `main`.
   - Pull requests touching `docs/source/` (or included documentation sources) receive live Sphinx preview
     builds via Read the Docs (`.readthedocs.yaml`) and automated page-level preview links via
     `.github/workflows/docs-preview.yml`.
   - Community contributions require thorough code review and approval from repository maintainers.
   - For solo maintainer development, changesets are tracked via individual feature branches and validated
     through GitHub Actions CI prior to squash-merging.
5. **Linear History**: All pull requests are merged using GitHub Squash & Merge to maintain a clean, linear
   commit history.
6. **Stale Lifecycle Management**: Issues and pull requests receive a polite `status:stale` reminder after 30
   days of inactivity and close automatically after 7 additional days without activity
   (`.github/workflows/stale.yml`). For non-exempt items, new comments or pushes cause the next scheduled run
   to remove `status:stale` (if a `status:stale` item later becomes exempt, maintainers should remove
   `status:stale` manually). Items with an assignee or milestone, draft pull requests, issues labeled
   `security`, `epic`, `subtask`, `status:blocked`, `priority:critical`, `priority:high`, `good first issue`,
   or `help wanted`, and pull requests labeled `wip`, `status:blocked`, `status:in-review`,
   `status:ready-to-merge`, `automerge`, or `security` are exempt.
7. **Contributor Onboarding**: First-time non-bot contributors automatically receive a welcome message with
   project links when opening their initial issue or pull request, as well as a congratulatory note when their
   first pull request is merged (`.github/workflows/welcome.yml`).

## 7. Release Process (Maintainers)

Releases are built, attested, and published by `.github/workflows/release.yml`,
`.github/workflows/_release-wheels.yml`, and `.github/workflows/_release-provenance.yml`
(`PyO3/maturin-action` cross-platform `cp311-abi3` binary wheels alongside the `py3-none-any.whl` fallback
wheel, `sdist`, `SHA256SUMS`, and SLSA v1.0 provenance bundles). A release always starts from an annotated
`vMAJOR.MINOR.PATCH` tag:

1. Merge the release-preparation pull request and confirm CI is green on `main`. It turns the CHANGELOG
   `[Unreleased]` entries into a `## [X.Y.Z] - YYYY-MM-DD` section, adds the comparison link, and synchronizes
   fallback and crate versions (`version.fallback-version` in `pyproject.toml`, `_FALLBACK_VERSION` in
   `src/findfmt/__init__.py`, `findfmt_rs/Cargo.toml` / `Cargo.lock`, `findfmt_rs/fuzz/Cargo.lock`, and
   `SECURITY.md`) by running:
   ```bash
   uv run python tools/verify_release_version.py --tag vX.Y.Z --write
   ```
   That CHANGELOG section becomes the GitHub Release notes (`tools/release_notes.py`), and the workflow fails
   before building anything if it is missing or if the fallback versions are out of sync. Release Drafter
   (`.github/release-drafter.yml` via `.github/workflows/release-drafter.yml`) continuously maintains a
   categorized draft GitHub Release from merged pull requests, and `uvx git-cliff --unreleased --tag vX.Y.Z`
   drafts entries from the commit history.
2. Check the distributions locally. `twine` must report no warnings, `check-wheel-contents` and
   `tools/workflows/verify_wheel_contents.py` must pass, and the wheel must hold only the `findfmt` package
   (with `py.typed`, `_rust_ext.pyi`, and the compiled `*.mo` catalogs) and its `.dist-info` metadata
   (including `licenses/LICENSE` and `licenses/THIRD_PARTY_LICENSES.md`):
   ```bash
   uv build --clear
   uv run twine check --strict dist/*
   uv run check-wheel-contents --no-config dist
   uv run python tools/workflows/verify_wheel_contents.py dist
   unzip -l dist/*.whl
   ```
   CI's packaging smoke test installs the wheel on the minimum and maximum supported Python on Linux, macOS,
   and Windows (plus the sdist and `HATCH_MATURIN_DISABLE=1` pure-Python fallback wheel on Linux), runs
   `tools/smoke_wheel.py` (with `--expect-rust` for native wheels or `--pure-python` for fallback wheels), and
   checks that `pip` refuses Python 3.10. Release builds verify all 9 wheels via
   `tools/verify_release_version.py --tag vX.Y.Z --dist-dir dist --expect-wheels 9` (8 cross-platform
   `cp311-abi3` wheels + 1 `py3-none-any` fallback wheel) and confirm the target GitHub milestone has zero
   open issues (`tools/workflows/verify_release_tag.sh`). To repeat the smoke test locally:
   ```bash
   uv venv --python 3.11 /tmp/smoke && uv pip install --python /tmp/smoke dist/*.whl
   /tmp/smoke/bin/python tools/smoke_wheel.py --wheel dist/*.whl --expect-rust
   uv venv --python 3.11 /tmp/smoke-sdist && uv pip install --python /tmp/smoke-sdist dist/*.tar.gz
   /tmp/smoke-sdist/bin/python tools/smoke_wheel.py --sdist dist/*.tar.gz
   ```
3. Tag the release commit and push the tag, which starts the workflow:
   ```bash
   git tag -a vX.Y.Z -m "findfmt X.Y.Z"
   git push origin vX.Y.Z
   ```
4. The workflow publishes to TestPyPI before production PyPI, so the TestPyPI upload is the dry run: if it
   fails, nothing reaches PyPI. Once the release is out, confirm that TestPyPI lists the new version, that
   PyPI installs it (don't install from TestPyPI, which would also take the dependencies from there), and that
   the GitHub Release assets pass `gh attestation verify` and `SHA256SUMS` checks:
   ```bash
   curl -s https://test.pypi.org/pypi/findfmt/X.Y.Z/json | jq -r .info.version
   uvx --from findfmt==X.Y.Z findfmt --version
   gh release download vX.Y.Z --dir /tmp/release-verify -p "SHA256SUMS" -p "findfmt-X.Y.Z.tar.gz"
   gh attestation verify /tmp/release-verify/findfmt-X.Y.Z.tar.gz --owner bdperkin
   (cd /tmp/release-verify && sha256sum --ignore-missing -c SHA256SUMS)
   ```
5. Confirm that `.github/workflows/release.yml` closed the GitHub milestone for the released tag (or close it
   manually if needed), and record the completed release and milestone closure in `TODO.md` (header audit
   trail and `## 5. Milestone Plan`):
   ```bash
   milestone_num="$(gh api "repos/bdperkin/findfmt/milestones?state=all" --jq '.[] | select(.title == "vX.Y.Z") | .number')"
   gh api "repos/bdperkin/findfmt/milestones/${milestone_num}" -X PATCH -f state=closed
   ```
6. To recover a release run that failed **before** `publish-pypi` succeeded, start the workflow **on the
   tag**: choose the tag in **Actions → Release & Publish → Run workflow → Use workflow from**, and enter the
   same tag (for example `vX.Y.Z`), or run `gh workflow run release.yml --ref vX.Y.Z -f tag=vX.Y.Z`. The
   `pypi` and `testpypi` environments only deploy `v*.*.*` tags, so a run started from a branch fails. If a
   downstream job (`attest-distributions`, `create-github-release` prior to publication, or `containerize`)
   fails **after** `publish-pypi` has succeeded, use **Re-run failed jobs** (`gh run rerun <run-id> --failed`)
   on that existing run rather than starting a new `workflow_dispatch` (which would re-attempt and fail the
   duplicate production PyPI upload). Because GitHub **Immutable Releases** are enabled on the repository,
   neither `workflow_dispatch` nor job reruns can modify, overwrite, or upload additional assets to an
   already-published non-draft GitHub Release; any post-publication fix requires a new patch version tag.

The workflow refuses to publish a mismatched build. It fails before the quality gate unless the input is a
`vMAJOR.MINOR.PATCH` tag, the workflow runs on that tag, and the checked-out commit is that tag, and it fails
before any upload unless the built wheel and sdist both carry the tag's version
(`tools/verify_release_version.py`). TestPyPI uploads skip files that already exist, so a failed release can
be re-run; production PyPI uploads do not, so a duplicate upload fails loudly. The container image is built
from the same wheel (the `dist` artifact), and the workflow checks that it reports the release version before
pushing it to GHCR with an SBOM and a signed provenance attestation. CI's container smoke test builds and runs
the image on every pull request; run it locally with
`FINDFMT_CONTAINER_TESTS=1 uv run pytest tests/integration/test_container.py --no-cov`.
