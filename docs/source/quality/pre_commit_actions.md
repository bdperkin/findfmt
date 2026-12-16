# Pre-Commit Hooks vs. Dedicated GitHub Actions ADR

This document records the Architecture Decision Record (ADR) and full repository evaluation matrix comparing
dedicated GitHub Actions against `pre-commit.ci` and `tools/quality_steps.py` execution across all `44`
repository blocks in `.pre-commit-config.yaml` (Issue [#750](https://github.com/bdperkin/findfmt/issues/750),
Parent Epics [#587](https://github.com/bdperkin/findfmt/issues/587) and
[#595](https://github.com/bdperkin/findfmt/issues/595)).

______________________________________________________________________

## 1. Context & Evaluation Criteria

`findfmt` enforces repository hygiene through two complementary automation layers established in
[#715](https://github.com/bdperkin/findfmt/issues/715) and
[#749](https://github.com/bdperkin/findfmt/issues/749):

1. **`pre-commit.ci`**: Executes fast, offline file modifiers and syntax hooks on every pull request with
   automatic fix commits (`autofix_prs: true`), skipping only hooks that need the Rust toolchain, the project
   `.venv`, oversized wheels (`semgrep`), networked advisory scans (`uv-audit`, manual stage), or untracked
   style assets (`vale`).
2. **`tools/quality_steps.py` (`verify_quality.py`)**: Runs inside the `quality-gate` job of
   `.github/workflows/ci.yml` on an already-provisioned `uv` + `rustup` runner, with bidirectional hook and
   version parity enforced by `tools/quality_parity.py` and `tools/sync_pre_commit_deps.py`.

Every repository block in `.pre-commit-config.yaml` (`meta`, `41` unique external repositories with
`astral-sh/ruff-pre-commit` configured twice across Stages 1–9, plus `local`) was evaluated against four
criteria:

1. **Upstream Provenance & Security Posture**: Does an actively maintained first-party `action.yml` exist
   upstream that supports 40-character commit SHA pinning and passes `zizmor` and OpenSSF Scorecard audits?
2. **Net Diagnostic or Caching Value**: Does a dedicated action unlock capabilities unavailable to CLI
   invocation—such as GitHub Code Scanning SARIF uploads (`zizmor.yml`) or `actions/cache` persistence of
   untracked style packs (`vale.yml`)—or does a native CLI flag (`RUFF_OUTPUT_FORMAT=github`,
   `TY_OUTPUT_FORMAT=github`, `yamllint -f auto`) emit identical inline pull request annotations?
3. **Runner Overhead & Merge Queue Discipline**: Does adding a standalone workflow or job justify extra runner
   spin-up minutes and status-check fan-out outside `CI Gate`
   ([#731](https://github.com/bdperkin/findfmt/issues/731))?
4. **Version-Drift Surface**: Does adopting an action create a second version pin outside `uv.lock` and
   `.pre-commit-config.yaml` that requires custom synchronization tests?

______________________________________________________________________

## 2. Evaluation Matrix (All 44 Repository Blocks)

### 2.1. Stages 1–4: Hygiene, Packaging, Formatters, Python & Rust Analysis

| Stage | Pre-Commit Repository                       | Upstream First-Party Action                      | Decision                         | Rationale                                                                                                                                    |
| :---: | :------------------------------------------ | :----------------------------------------------- | :------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------- |
| **1** | `meta`                                      | None (built-in harness)                          | **Keep in `pre-commit` only**    | Validates `.pre-commit-config.yaml` applicability and excludes inside the `pre-commit` runner.                                               |
| **1** | `pre-commit-ci/pre-commit-ci-config`        | None (`action.yml` absent)                       | **Keep in `pre-commit.ci`**      | Validates the `ci:` stanza; enforced on pull requests by `pre-commit.ci` and unit tests.                                                     |
| **1** | `pre-commit/sync-pre-commit-deps`           | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Enforced in `quality-gate` via `tools/sync_pre_commit_deps.py` against `uv.lock`.                                                            |
| **1** | `pre-commit/pre-commit-hooks`               | None (`action.yml` absent)                       | **Keep in `pre-commit.ci`**      | Mutating whitespace/EOF/JSON fixers, XML/SVG checks, and Git branch/index guards; read-only parity covered by `ec` and `ruff`.               |
| **2** | `tox-dev/pyproject-fmt`                     | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Runs via version-synced `uvx --from pyproject-fmt==...` in `< 0.3s` with zero extra job overhead.                                            |
| **2** | `ComPWA/taplo-pre-commit`                   | None (`tamasfe/taplo` has none)                  | **Keep in `quality_steps.py`**   | Prebuilt `taplo` wheel runs `fmt --check` and `lint --no-schema` via `uvx` in `< 0.1s`.                                                      |
| **2** | `abravalheri/validate-pyproject`            | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Runs directly from locked `lint` group (`uv run validate-pyproject pyproject.toml`).                                                         |
| **2** | `astral-sh/uv-pre-commit`                   | `astral-sh/setup-uv`                             | **Retain `setup-uv` + CLI**      | `setup-uv` provisions `uv` in CI; `uv-lock`/`uv-audit` run in `quality-gate` (`uv-audit` manual locally) and `uv-export` in `pre-commit.ci`. |
| **2** | `regebro/pyroma`                            | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Audits local package metadata in the synced project environment (`--min=10`).                                                                |
| **3** | `bwhmather/ssort`                           | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Runs `--check` via version-synced `uvx` in `quality-gate` and auto-fixes in `pre-commit.ci`.                                                 |
| **3** | `marcogorelli/absolufy-imports`             | None (repo archived)                             | **Keep in `pre-commit.ci`**      | Per-file AST modifier without `--check`; import hygiene also enforced by `ruff` (`TID252`).                                                  |
| **3** | `asottile/add-trailing-comma`               | None (`action.yml` absent)                       | **Keep in `pre-commit.ci`**      | Per-file AST modifier without `--check`; auto-applied by `pre-commit.ci`.                                                                    |
| **3** | `astral-sh/ruff-pre-commit` (`ruff-check`)  | `astral-sh/ruff-action`                          | **Use Native CLI Annotation**    | `RUFF_OUTPUT_FORMAT=github` in `quality_steps.py` emits identical diff annotations from `uv.lock` without a second Ruff install.             |
| **3** | `jsh9/blank-line-after-blocks`              | None (`action.yml` absent)                       | **Keep in `pre-commit.ci`**      | Per-file AST modifier lacking `--check`; auto-applied before `ruff-format` by `pre-commit.ci`.                                               |
| **3** | `astral-sh/ruff-pre-commit` (`ruff-format`) | `astral-sh/ruff-action`                          | **Keep in `quality_steps.py`**   | `uv run ruff format --check` uses the exact `uv.lock` binary without action drift.                                                           |
| **4** | `astral-sh/ty-pre-commit`                   | None (`astral-sh/ty` has none)                   | **Use Native CLI Annotation**    | `ty` requires project `.venv` imports; `TY_OUTPUT_FORMAT=github` emits native GitHub error annotations.                                      |
| **4** | `osprey-oss/deptry`                         | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Must inspect the synced `.venv` against `pyproject.toml` inside `quality-gate`.                                                              |
| **4** | `jendrikseipp/vulture`                      | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Runs `uv run vulture src tools` in `< 0.2s` from locked `lint` dependencies.                                                                 |
| **4** | `rubik/xenon`                               | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Enforces block/module/average complexity grades alongside `radon` diagnostics.                                                               |
| **4** | `econchick/interrogate`                     | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Enforces `100%` docstring coverage across `src/` and `tools/` from `.venv`.                                                                  |
| **4** | `pylint-dev/pylint`                         | None (`action.yml` absent)                       | **Keep in `quality_steps.py`**   | Runs cross-file `R0801` duplicate-code detection in the project `.venv`.                                                                     |
| **4** | `doublify/pre-commit-rust`                  | `dtolnay/rust-toolchain` + `Swatinem/rust-cache` | **Retain Toolchain + Cargo CLI** | `rust-toolchain` registers built-in `rustc`/`clippy` problem matchers; `quality_steps.py` runs three split `clippy` passes.                  |

### 2.2. Stages 5–9 & Local: Configs, Docs, CI/Security, Prose & Local Invariants

|   Stage   | Pre-Commit Repository                                                                       | Upstream First-Party Action                                 | Decision                                  | Rationale                                                                                                                                                                   |
| :-------: | :------------------------------------------------------------------------------------------ | :---------------------------------------------------------- | :---------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|   **5**   | `lyz-code/yamlfix`                                                                          | None (`action.yml` absent)                                  | **Keep in `quality_steps.py`**            | Runs `--check` via version-synced `uvx` and auto-formats in `pre-commit.ci`.                                                                                                |
|   **5**   | `adrienverge/yamllint`                                                                      | None (third-party wrappers only)                            | **Use Native CLI Annotation**             | Default `-f auto` natively detects `GITHUB_ACTIONS=true` and emits `-f github` annotations.                                                                                 |
|   **5**   | `python-jsonschema/check-jsonschema`                                                        | None (`action.yml` absent)                                  | **Keep in `quality_steps.py`**            | Validates all `9` GitHub, Dependabot, Renovate, Mergify, Codecov, and Read the Docs schemas offline.                                                                        |
|   **5**   | `djlint/djLint`                                                                             | None (`action.yml` absent)                                  | **Use Native CLI Annotation**             | `djlint` natively formats output for GitHub Actions and runs via version-synced `uvx`.                                                                                      |
|   **6**   | `jsh9/markdown-heading-numbering`                                                           | None (`action.yml` absent)                                  | **Keep in `pre-commit.ci`**               | Markdown modifier enforced and auto-committed on pull requests by `pre-commit.ci`.                                                                                          |
|   **6**   | `jsh9/markdown-toc-creator`                                                                 | None (`action.yml` absent)                                  | **Keep in `pre-commit.ci`**               | Markdown TOC modifier lacking `--check`; enforced on pull requests by `pre-commit.ci`.                                                                                      |
|   **6**   | `hukkin/mdformat`                                                                           | None (`action.yml` absent)                                  | **Keep in `quality_steps.py`**            | Needs locked `mdformat-gfm`, `mdformat-frontmatter`, and `mdformat-ruff` plugins in `.venv`.                                                                                |
|   **6**   | `jackdewinter/pymarkdown`                                                                   | None (`action.yml` absent)                                  | **Keep in `quality_steps.py`**            | Runs `pymarkdown scan` via version-synced `uvx` after Stage 6 formatters.                                                                                                   |
|   **7**   | `scop/pre-commit-shfmt`                                                                     | None (third-party wrappers only)                            | **Keep in `pre-commit.ci`**               | Prebuilt Go binary hook enforces `-i 2 -ci -bn -w` on shell scripts in `pre-commit.ci`.                                                                                     |
|   **7**   | `shellcheck-py/shellcheck-py`                                                               | None (`ludeeus/action-shellcheck` is third-party)           | **Keep in `quality_steps.py`**            | Prebuilt `shellcheck-py` wheel scans all `SHELL_TARGETS` via `uvx` in `< 0.2s`.                                                                                             |
|   **7**   | `AleksaC/hadolint-py`                                                                       | `hadolint/hadolint-action`                                  | **Skip Action (Keep `pre-commit.ci`)**    | Repo has a single `Dockerfile` verified by `pre-commit.ci`, `Container Smoke Test`, and Trivy IaC ([#818](https://github.com/bdperkin/findfmt/issues/818)).                 |
|   **7**   | `rhysd/actionlint`                                                                          | None (upstream recommends CLI)                              | **Keep in `pre-commit.ci`**               | `rhysd/actionlint` intentionally ships no `action.yml`; runs on every PR via `pre-commit.ci`.                                                                               |
|   **7**   | `zizmorcore/zizmor-pre-commit`                                                              | `zizmorcore/zizmor-action`                                  | **Retain Paired Action (Hardened)**       | Uploads SARIF to GitHub Code Scanning and runs online SHA/ref audits (`zizmor.yml` pinned to matching `1.33.1`).                                                            |
|   **8**   | `Yelp/detect-secrets`                                                                       | None (`action.yml` absent)                                  | **Keep in `pre-commit.ci`**               | Complemented in CI by GitGuardian Security Checks and live Trivy secret scanning in `.github/workflows/trivy.yml` ([#818](https://github.com/bdperkin/findfmt/issues/818)). |
|   **8**   | `semgrep/pre-commit`                                                                        | `semgrep/semgrep-action` (**Archived**)                     | **Skip Action (Keep `quality_steps.py`)** | `semgrep-action` was archived in 2024 (`archived-uses` violation); offline `.semgrep.yml` runs in `quality-gate` alongside `codeql.yml`.                                    |
|   **8**   | `pre-commit/pygrep-hooks`                                                                   | None (`action.yml` absent)                                  | **Keep in `pre-commit.ci`**               | Fast regex checks reinforced with AST precision by `tools/suppression_auditor.py`, `ruff`, and `ty`.                                                                        |
|   **9**   | `codespell-project/codespell`                                                               | `codespell-project/actions-codespell`                       | **Skip Action (Keep `quality_steps.py`)** | Action is a thin `pip install` wrapper; `uv run codespell` runs in `< 0.3s` using `uv.lock` and `pyproject.toml`.                                                           |
|   **9**   | `PrincetonUniversity/blocklint`                                                             | None (`action.yml` absent)                                  | **Keep in `quality_steps.py`**            | Runs `uv run blocklint` directly from locked `lint` dependencies.                                                                                                           |
|   **9**   | `editorconfig-checker/editorconfig-checker.python`                                          | `editorconfig-checker/action-editorconfig-checker`          | **Skip Action (Keep `quality_steps.py`)** | Action downloads an uncached binary; `uvx --from editorconfig-checker==...` is cached and version-synced.                                                                   |
|   **9**   | `vale-cli/vale`                                                                             | `vale-cli/vale-action`                                      | **Retain Paired Action**                  | Justified in `vale.yml` because `.github/styles/{Google,proselint}` and grammars are untracked and cached via `actions/cache`.                                              |
|   **9**   | `compilerla/conventional-pre-commit`                                                        | None (`amannn/action-semantic-pull-request` is third-party) | **Keep Hook + `pr-title.yml`**            | Commit messages checked locally; PR titles validated by zero-dependency `.github/workflows/pr-title.yml`.                                                                   |
| **Local** | `local` (`line_linter`, `suppression_auditor`, `i18n`, locale-path & public-identity hooks) | Repository-internal Python tools                            | **Keep in `quality_steps.py`**            | First-party `findfmt` audit scripts (`check-no-absolute-locale-paths`, `check-public-identity-hygiene`, etc.) executed in both `pre-commit` and `quality-gate`.             |

______________________________________________________________________

## 3. Architectural Outcomes & Implemented Hardening

1. **Zero New Third-Party GitHub Actions Adopted**: Out of `41` unique external repositories, `33` ship no
   first-party `action.yml`, `1` (`semgrep/semgrep-action`) is archived upstream, `4` (`ruff-action`,
   `hadolint-action`, `actions-codespell`, `action-editorconfig-checker`) duplicate existing `uv` / `uvx` /
   `pre-commit.ci` checks while introducing extra runner spin-up and dual-version drift, and `3` (`setup-uv`,
   `zizmor-action`, `vale-action`, plus `dtolnay/rust-toolchain` and `Swatinem/rust-cache` for Cargo) are
   already deployed where they provide genuine caching, toolchain, or SARIF value.
2. **Hardened `zizmor.yml` Version and Input Parity**: Updated `.github/workflows/zizmor.yml` (`zizmor-action`
   `v0.9.2`) to pass `version: 1.33.1` and `inputs: .github .pre-commit-config.yaml`, matching
   `.pre-commit-config.yaml` and `tools/quality_steps.py` and verified by unit tests.
3. **Zero-Overhead Native GitHub Annotations in `quality-gate`**: Updated `prepare_step_execution()` in
   `tools/quality_steps.py` to inject `RUFF_OUTPUT_FORMAT=github` for `uv run ruff check` and
   `TY_OUTPUT_FORMAT=github` for `uv run ty check` when `GITHUB_ACTIONS=true` (honoring caller overrides),
   complementing `yamllint`'s default `-f auto` and `rust-toolchain`'s Cargo problem matchers without adding
   CI jobs.
