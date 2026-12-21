# Security Policy

## 1. Supported Versions

Only the latest release of `findfmt` is actively supported with security updates.

| Version | Supported          |
| ------- | ------------------ |
| 1.6.x   | :white_check_mark: |
| < 1.6.0 | :x:                |

## 2. Reporting a Vulnerability

We take the security of `findfmt` seriously. If you discover a security vulnerability:

1. **Private Vulnerability Reporting**: Please submit a report through
   [GitHub Private Vulnerability Reporting](https://github.com/bdperkin/findfmt/security/advisories/new).
2. **Email**: If you are unable to use GitHub Advisories, email `bdperkin@gmail.com` with the subject
   `[SECURITY] findfmt vulnerability report`.

Please include:

- A description of the issue and potential impact.
- Steps to reproduce or proof-of-concept code.
- Any suggested fixes or mitigations.

We will acknowledge receipt within 48 hours, provide an initial triage and severity assessment within 7 days,
and work with you to coordinate a patch release (targeting 14 days for Critical/High findings and 30–60 days
for Medium/Low findings) under a standard 90-day coordinated disclosure window.

### 2.1. Vulnerability Response Process

When a vulnerability report is received through GitHub Private Vulnerability Reporting or email, maintainers
follow a structured response workflow:

1. **Intake & Acknowledgement (within 48 hours)**: Confirm receipt privately and open or link a draft GitHub
   Security Advisory (GHSA) so technical discussion remains confidential.
2. **Triage & Severity Assessment (within 7 days)**: Reproduce the issue, determine affected versions and
   engines (`src/findfmt/` and/or `findfmt_rs/`), assign a CVSS severity rating, and communicate the target
   remediation timeline to the reporter.
3. **Private Remediation & Verification**: Develop the fix and regression tests in a temporary private GHSA
   fork, verifying 100% statement and branch coverage plus fuzzing and static-analysis gates without exposing
   exploit details publicly.
4. **CVE Assignment & Coordinated Release**: Request a CVE identifier through GitHub's CVE Numbering Authority
   for qualifying vulnerabilities, publish a patched release with SLSA provenance attestations, and disclose
   the advisory and `CHANGELOG.md` notes on the agreed date (or at the 90-day disclosure window).

### 2.2. Reporter Credit & Recognition

Unless a reporter explicitly requests anonymity, `findfmt` credits every security researcher who reports a
resolved vulnerability by name or handle in the published GitHub Security Advisory and in the corresponding
`CHANGELOG.md` release notes.

______________________________________________________________________

## 3. Security Threat Model & Audit Report

This section documents the formal security architecture, threat vectors analyzed, and defensive mitigations
implemented across `findfmt`'s hybrid Python (`src/findfmt/`) and Rust (`findfmt_rs/`) engines.

### 3.1. Filesystem Traversal & Path Security

#### 3.1.1. Symlink Loops & Resource Exhaustion (DoS)

- **Threat Vector**: Malicious or accidental recursive symbolic directory structures (e.g., `dir/loop -> dir`)
  can cause unbounded recursion, stack overflow (`RecursionError`), or heap exhaustion during deep filesystem
  traversal.
- **Mitigation**: When `--follow-links` (`-l`) is active, the pure-Python walker tracks canonical directory
  paths (`visited_dirs: set[Path]`) and `(st_dev, st_ino)` ancestor keys, while `findfmt_rs` tracks physical
  directory identity (`DirKey` on POSIX and canonical file identifiers on Windows) across both active
  traversal and `--prune` descendant inspection, immediately skipping cyclic entries.

#### 3.1.2. Arbitrary Path Traversal & Boundary Containment

- **Threat Vector**: Ingested paths (via `--from-file`) or nested `.gitignore` files could attempt directory
  traversal outside intended directory boundaries (e.g., absolute paths `/etc/passwd`, path traversal
  sequences `../../`, or symlinks resolving outside the root).
- **Mitigation**: All path comparisons and exclude rules verify boundary alignment using
  `entry_path.is_relative_to(base_dir)` and `_resolve_relative`. For `--from-file` ingestion, `findfmt`
  enforces lexical and canonical (`Path.resolve()`) root confinement by default via `_check_confinement()` and
  `_lexical_candidate()` in `src/findfmt/parsers/_online_batch.py`, rejecting NUL bytes and skipping
  out-of-root entries with a warning to `stderr` before opening or inspecting file contents unless
  `--allow-outside-root` is explicitly enabled.

#### 3.1.3. TOCTOU (Time-of-Check to Time-of-Use) Resiliency & Native Boundary Safety

- **Threat Vector**: Asynchronous filesystem modifications occurring between directory scanning and file
  inspection (e.g., a file is deleted, renamed, or unlinked) could raise uncaught exceptions or trigger native
  extension panics across the FFI boundary.
- **Mitigation**: All stat, scan, and read operations in `src/findfmt/traversal/`,
  `src/findfmt/classifier.py`, and `findfmt_rs/` gracefully handle `OSError` / `std::io::Error` conditions.
  `findfmt_rs` enforces `#![forbid(unsafe_code)]` and
  `deny(clippy::unwrap_used, clippy::expect_used, clippy::dbg_macro)`, and `src/findfmt/core.py` catches
  `pyo3_runtime.PanicException` with automatic fallback to `src/findfmt/_fallback.py`.

### 3.2. File Inspection & Content Engine Security

#### 3.2.1. Bounded Content Reads

- **Threat Vector**: Reading untrusted, multi-gigabyte or stream-backed files into memory to inspect shebangs
  or content signatures can trigger out-of-memory (OOM) denial-of-service conditions.
- **Mitigation**: Built-in header classifiers and metadata readers never read unbounded files into memory:
  default `identify` header inspection in `src/findfmt/classifiers/_inspection.py` (`_read_initial_buffer`)
  and `findfmt_rs/src/header.rs` (`MAX_HEADER_BYTES`) caps regular-file reads at `2,048` bytes (`512` bytes
  for standalone `extract_shebang` calls), `mimetype_detector` (`MIMETYPE_DETECTOR_HEADER_BYTES`) caps header
  reads at `3,072` bytes, and `infer` (`INFER_HEADER_BYTES`), `tree_magic` (`TREE_MAGIC_HEADER_BYTES`), and
  `filetype` (`FILETYPE_HEADER_BYTES`) cap magic-signature header reads at `8,192` bytes. Ignore-file readers
  cap `.gitignore`/`.dockerignore`/`package.json` reads at `4 MiB` (`MAX_IGNORE_FILE_BYTES`), `.git` /
  `commondir` pointers at `64 KiB` (`MAX_GIT_POINTER_BYTES`), `--from-file` / `stdin` records at `64 KiB`
  (`MAX_STREAM_RECORD_BYTES`), and TOML configuration files at `1 MiB` (`MAX_CONFIG_BYTES`). Optional
  `puremagic` bounds initial header/footer probes, caps temporary file-copy staging at `32 MiB` when direct
  `/proc/self/fd` descriptor paths are unavailable (note that `puremagic` deep scanners may still read full
  target payloads such as `JSON` unless `PUREMAGIC_DEEPSCAN=0` is set), and enforces a `65,536`-entry archive
  directory cap plus a `16 MiB` uncompressed-size limit on inspected `ZIP` metadata (`_ZIP_INSPECTED_MEMBERS`)
  and `.fb2` members.

#### 3.2.2. Special Files, Named Pipes (FIFOs), & TOCTOU FIFO Swapping

- **Threat Vector**: Encountering named pipes (FIFOs), character devices (`/dev/random`, `/dev/zero`), UNIX
  domain sockets, or block devices could block execution indefinitely on read calls without an active writer.
  Furthermore, a TOCTOU race where a regular file is replaced with a named pipe or symlink between directory
  discovery and file inspection could hang the process or leak files outside the target tree.
- **Mitigation**: Directory scanning inspects directory entries using `os.DirEntry.is_file()` and
  `os.DirEntry.is_dir()` (and `FileType::is_file()` / `is_dir()` in `findfmt_rs`), which evaluate to `False`
  for FIFOs, device nodes, and sockets. On POSIX platforms where `O_NONBLOCK` is supported, `extract_shebang`,
  `classify_file`, bounded ignore readers, and `findfmt_rs` open descriptors with `O_NONBLOCK | O_RDONLY`
  (adding `O_NOFOLLOW` when `follow_symlinks=False`) and verify regular-file mode (`S_ISREG`) via `fstat(fd)`
  before reading; on Windows (where `O_NONBLOCK` is unavailable), Python opens with `O_RDONLY | O_BINARY`
  followed by `os.fstat(fd)` `S_ISREG` checks, and `findfmt_rs` verifies regular-file metadata (`is_file()`)
  before reading any header bytes.

#### 3.2.3. Regular Expression & Pattern Safety (ReDoS Prevention)

- **Threat Vector**: User-supplied glob patterns, complex `.gitignore` rules, or crafted terminal escape
  sequences in filenames could induce exponential or quadratic backtracking in regular expression engines,
  causing Denial of Service (ReDoS).
- **Mitigation**: `findfmt` mitigates catastrophic backtracking through multi-layered defensive measures:
  1. Compiles `.gitignore`, `.dockerignore`, `package.json` `files`, and CLI `-P` / `-I` glob rules to
     linear-time Thompson `NFA` automatons in both Python (`src/findfmt/traversal/_gitignore_nfa.py`,
     `src/findfmt/traversal/_glob_nfa.py`) and Rust (`findfmt_rs/src/glob_nfa.rs`, `glob_u32.rs`), eliminating
     exponential backtracking (`pathspec` is retained only for custom non-gitignore dialects).
  2. Strips CSI, OSC, DCS/SOS/PM/APC, Fe/Fs/Fp, and 8-bit C1 terminal escape sequences via fixed-point
     multi-pass sanitization and stray-introducer removal (`_ANSI_ESCAPE_RE` in
     `src/findfmt/utils/_strings_internal.py` and `strip_ansi_escapes()` in `src/findfmt/utils/strings.py`),
     eliminating catastrophic regex backtracking on repetitive unterminated control sequences (e.g., 50,000+
     repetitive `\x9d` bytes) while preventing nested escape reconstruction.

### 3.3. Terminal Presentation, Output Formatters, & Configuration Trust (CWE-150)

#### 3.3.1. ANSI Escape Sequence Injection, Output Escaping, & `--output` Safety

- **Threat Vector**: Files named with terminal control characters, markup directives, spreadsheet formula
  prefixes, or hostile URIs can manipulate terminal state, inject directives/scripts into rendered documents,
  or overwrite unintended targets through `--output` symlinks.
- **Mitigation**: `findfmt` provides `-0` / `--print0` to delimit paths with NUL (`\0`) bytes for `xargs -0`,
  `-q` / `--hide-control-chars` to mask control characters with `?`, and `-Q` / `--quote-name` to quote paths.
  Visual Rich formatters (`table`, `tree`, `csv-table`, `--summary`) strip ANSI/BiDi controls before escaping
  Rich markup; `HtmlFormatter` (`src/findfmt/formatters/_html_template.py`) restricts `base_href` to `http`,
  `https`, `file`, or relative paths and emits a restrictive `Content-Security-Policy` `<meta>` header when
  `--intro` / `--outro` are not provided; `RstFormatter` escapes reStructuredText directives and table breaks;
  `--csv-safe` neutralizes spreadsheet formula prefixes; and `src/findfmt/cli/output_sink.py` validates
  `--output` symlinks (rejecting dangling, cross-directory, or foreign-owned links) and stages atomic writes
  with `0600` permissions before `os.replace()`.

#### 3.3.2. Unicode Bidirectional (BiDi) Override Masking & Trojan Source Defense

- **Threat Vector**: Untrusted filenames containing Unicode bidirectional formatting controls (category `Cf`,
  including U+202E Right-to-Left Override, U+2066–U+2069 isolates, and U+200E/U+200F directional marks) can
  visually reverse filenames or extensions in terminal displays (Trojan Source attacks, e.g. displaying
  `payload.exe` visually as `payload_exe.png`).
- **Mitigation**: In interactive TTY display mode, `findfmt` automatically masks all Unicode `Cf`
  bidirectional control characters with `?` via `mask_control_characters()`, neutralizing visual reordering
  spoofing while preserving legitimate non-`Cf` right-to-left scripts (such as Arabic and Hebrew). When output
  is piped, or when literal modes (`-N` / `--literal` or `-0` / `--print0`) are explicitly requested, raw byte
  preservation is maintained for downstream pipeline interoperability.

#### 3.3.3. Untrusted Repository Configuration Trust Boundaries

- **Threat Vector**: Running `findfmt` inside an untrusted repository containing `.findfmt.toml` or
  `pyproject.toml` could silently weaken security defaults, redirect ignore-file reads, inject ANSI escapes
  via invalid settings, or traverse shared parent directories (such as `/tmp`).
- **Mitigation**: `src/findfmt/cli/_config_trust.py`, `src/findfmt/cli/config_schema.py`, and
  `src/findfmt/cli/file_config.py` enforce layered trust controls on auto-discovered project configurations:
  1. Upward VCS config discovery halts at `$HOME` and, on POSIX platforms where `os.geteuid()` is available,
     at UID ownership mismatches, world-writable directories (`0o002`), and filesystem mount boundaries
     (`st_dev`), skipping non-user-owned or world-writable files. On Windows, those POSIX ownership, mode, and
     device checks are skipped while the `$HOME` boundary, bounded-read cap, and restricted-key filters below
     still apply.
  2. Security-sensitive keys (`allow_outside_root`, `follow_symlinks`, `literal`, `gitignore_file`,
     `ignore_files`, `html`, `hyperlink_schema`, `hyperlink_authority`) are stripped with a sanitized warning
     from auto-discovered project configs, and `csv_safe`, `hide_control_chars`, and `one_file_system` cannot
     be downgraded to `false`.
  3. TOML loading caps file reads at `1 MiB` (`MAX_CONFIG_BYTES`), catches `RecursionError`, rejects
     unexpected sibling keys in non-`pyproject.toml` files, validates `sort` eagerly, and restricts `FINDFMT_`
     prefix stripping exclusively to environment variables.

### 3.4. Supply Chain & Dependency Hygiene

#### 3.4.1. Automated Vulnerability Audits

- **Threat Vector**: Known Common Vulnerabilities and Exposures (CVEs) in transitive dependencies could
  introduce vulnerabilities into the toolchain.
- **Mitigation**: Continuous Python dependency vulnerability scanning runs via
  `uv audit --preview-features audit-command` in `tools/verify_quality.py` and `pip-audit` against `uv.lock`
  (after `uv sync --locked` SHA-256 distribution verification) in `tools/workflows/ci_security_audit.sh`,
  paired with `cargo-audit` against both `findfmt_rs/Cargo.lock` and `findfmt_rs/fuzz/Cargo.lock` (monitored
  by Dependabot under `/findfmt_rs` and `/findfmt_rs/fuzz`) plus `cargo-deny` (`findfmt_rs/deny.toml`)
  `advisories`, `licenses`, `bans`, and `sources` checks against SHA-256-locked crates. In addition,
  [Aqua Security Trivy](https://github.com/aquasecurity/trivy) (`.github/workflows/trivy.yml` via
  `aquasecurity/trivy-action`, governed by `.trivyignore.yaml`) scans repository lockfiles (`uv.lock`,
  `findfmt_rs/Cargo.lock`, `findfmt_rs/fuzz/Cargo.lock`, `.clusterfuzzlite/requirements.txt`), `Dockerfile`
  and IaC misconfigurations, embedded secrets, and package licenses on pushes, pull requests, and weekly
  schedules, uploading SARIF findings to GitHub Code Scanning and verifying CycloneDX SBOM discovery
  (`tools/workflows/verify_cyclonedx_sbom.py`). Any temporary CVE suppression in `.trivyignore.yaml` must
  specify an explicit `expired_at: YYYY-MM-DD` review deadline (`exp:` in plain `.trivyignore` syntax) and a
  `statement:` rationale; similarly, any scoped Rust advisory exception in `findfmt_rs/osv-scanner.toml` must
  specify an unquoted TOML `effectiveUntil` review date and `reason` rationale synchronized with
  `tools/workflows/ci_security_audit.sh`.

#### 3.4.2. Absence of Dangerous Shell Executions

- **Threat Vector**: Executing untrusted system commands or shells (`os.system`, `shell=True`) can lead to
  command injection.
- **Mitigation**: Both `src/findfmt/` and `findfmt_rs/` contain zero invocations of `os.system` or
  shell-evaluated subprocesses. Filesystem operations use Python `os`/`pathlib` and memory-safe Rust `std::fs`
  primitives; the only vetted subprocess call sites resolve executables through `safe_which()` (scanning
  absolute `PATH` directories without CWD lookup) and execute explicit argument vectors (`shell=False`):
  1. Global/system gitignore lookup (`git config --global --includes --get core.excludesFile` and
     `git config --system`, never reading repository-local `.git/config` or passing `-C <root>`, with
     `GIT_TERMINAL_PROMPT=0` and a 2-second timeout; `findfmt_rs` parses git config files directly unless an
     `include`/`includeIf` directive requires `git`).
  2. Diagnostics version reporting (`git --version` in `src/findfmt/cli/_diagnostics_runtime.py`, 2-second
     timeout).
  3. Interactive TTY paging (`src/findfmt/cli/_pager_stream.py`), which spawns the vetted pager binary
     (`PAGER`, `less -R`, or `more`) directly with `LESSSECURE=1` default behavior and no shell evaluation.

### 3.5. GitHub Actions & CI/CD Hardening

#### 3.5.1. Principle of Least Privilege

- **Threat Vector**: Over-permissioned GitHub Actions tokens can allow compromised dependencies or scripts to
  modify repositories, create tags, or access secrets.
- **Mitigation**: All GitHub Actions workflows configure restrictive top-level defaults (`permissions: {}` or
  `permissions: contents: read`) and repository settings enforce platform-level full 40-character commit SHA
  pinning (`sha_pinning_required: true`) for all third-party actions. Elevated permissions (such as
  `id-token: write`) are strictly confined to release jobs utilizing ephemeral OpenID Connect (OIDC) tokens
  for PyPI Trusted Publishing and for signing wheel, `sdist`, and container provenance and SBOM attestations.

#### 3.5.2. OIDC Trusted Publisher Environment Scoping

- **Threat Vector**: Unconstrained OIDC trusted publishers allow workflows executing from arbitrary
  environments or untrusted branches to mint PyPI and TestPyPI release tokens.
- **Mitigation**: OpenID Connect (OIDC) trusted publishers on PyPI and TestPyPI are strictly constrained to
  dedicated GitHub environments (`pypi` and `testpypi`). The two publish jobs in
  `.github/workflows/release.yml` each run in one of these environments. The only other jobs that request
  `id-token: write` are `attest-distributions` and `containerize`, which use it strictly to sign build
  provenance and SBOM attestations without `contents: write`. Both jobs run outside `pypi` and `testpypi`, so
  their tokens cannot publish to PyPI. The environments' deployment policies only admit `v*.*.*` tags, so a
  workflow run from a branch cannot deploy to them or mint a publication token. The release workflow also
  fails unless it runs on the requested tag and the built version matches it.

#### 3.5.3. Container Image Provenance

- **Threat Vector**: A container image built separately from the release could carry different code or
  dependencies than the published package, or ship build tooling that widens its attack surface.
- **Mitigation**: The release image installs the exact wheel published to PyPI, with dependencies at the
  versions pinned in `uv.lock`, into a virtual environment. The runtime stage applies Debian security updates,
  strips unused base-image package installers (`pip`, `setuptools`, `ensurepip`), copies only `/opt/findfmt`
  so the image contains no `uv` or build tooling, and runs as an unprivileged user. Both CI
  (`.github/workflows/_ci-deps-container.yml`) and `.github/workflows/release.yml` scan built images with
  Trivy (`scan-type: image`, `scanners: vuln,misconfig,secret`, `severity: HIGH,CRITICAL`,
  `ignore-unfixed: true`) prior to GHCR publication, and CI also validates a CycloneDX JSON image SBOM. The
  release workflow checks that the image reports the release version and passes Trivy scanning before pushing
  it, then publishes an OCI SBOM and build provenance, generates and verifies a CycloneDX JSON SBOM against
  the pushed image digest, and signs provenance and CycloneDX SBOM attestations (`actions/attest`), which
  `gh attestation verify` checks:
  ```bash
  gh attestation verify oci://ghcr.io/bdperkin/findfmt:1.6.2 --owner bdperkin
  ```

#### 3.5.4. Multi-Tier Secret Scanning & Static Analysis

- **Threat Vector**: Accidental inclusion of API keys, private certificates, or credentials in git history.
- **Mitigation**: Every commit and pull request is verified against `detect-secrets`, `detect-private-key`,
  `GitGuardian` (`.gitguardian.yaml`), and GitHub CodeQL semantic analysis.

### 3.6. Supply Chain Governance & OpenSSF Scorecard Posture

#### 3.6.1. Branch Protection & Mandatory Code Review (CodeReviewID)

- **Threat Vector**: Unreviewed, malicious, or erroneous commits pushed directly to primary release branches
  bypass automated verification gates.
- **Mitigation**: Direct pushes, force pushes, and branch deletions on `main` are blocked by an active GitHub
  Repository Ruleset (`Protect main`, targeting `~DEFAULT_BRANCH`) with an empty bypass list so rules apply
  equally to repository administrators, paired with a companion `Protect release tags` Repository Ruleset
  (`#29828742`, targeting `refs/tags/v*`) that blocks deletion, modification, and non-fast-forward updates on
  all release tags without admin bypass. Every change to `main` requires a pull request with resolved review
  threads, stale-review dismissal on new pushes, linear commit history (squash-only merges), up-to-date
  branches (`strict_required_status_checks_policy: true`), and a passing `CI Gate` status check covering the
  full multi-platform matrix (Python 3.11–3.15 on Linux, macOS, and Windows, 100% Python statement and branch
  coverage, 100% Rust line coverage, strict static typing, and linters). Using Repository Rulesets rather than
  legacy classic branch protection rules allows OpenSSF Scorecard to inspect branch rules natively with the
  default `GITHUB_TOKEN` without a long-lived Personal Access Token, achieving `4/10` (`Branch-Protection`
  solo-maintainer ceiling without admin bypass; Tiers 2–5 require `>=1` peer approver once a co-maintainer
  joins). For solo maintainer development, changesets are audited and verified via isolated feature branches
  and squash-merged to preserve linear history; external contributions require mandatory maintainer code
  review and approval.

#### 3.6.2. OpenSSF Best Practices Program (CIIBestPracticesID)

- **Threat Vector**: Inconsistent open-source development, governance, and security engineering practices.
- **Mitigation**: The `findfmt` project is enrolled in the OpenSSF Best Practices Program
  ([Project 15282](https://www.bestpractices.dev/projects/15282)), holding the **Silver** badge
  (`CII-Best-Practices: 7/10`) with documented governance
  ([GOVERNANCE.md](https://github.com/bdperkin/findfmt/blob/main/GOVERNANCE.md)), DCO 1.1 contribution
  provenance, threat modeling and assurance documentation, signed/attested releases, automated static and
  dynamic analysis, 100% Python statement and branch coverage, and 100% Rust line coverage.

#### 3.6.3. Continuous Fuzz Testing Architecture & ClusterFuzzLite (FuzzingID)

- **Threat Vector**: Maliciously crafted inputs, corrupted file headers, truncated shebang sequences, or
  nested cyclic filesystem structures triggering unhandled edge cases, panics, or unexpected crashes.
- **Mitigation**: Continuous fuzz and property-based testing spans both the Python and Rust engines:
  1. **Classification & Traversal Fuzzing** (`tests/fuzz/fuzz_classifier.py`, `tests/fuzz/fuzz_traversal.py`):
     Coverage-guided **Atheris** harnesses bundled with the compiled `findfmt._rust_ext` extension under
     **ClusterFuzzLite** (`address` sanitizer on the Atheris Python runtime, while the stable `abi3` Rust
     wheel builds without sanitizer flags and relies on `cargo-fuzz` for native Rust instrumentation).
  2. **Rust Property & `libFuzzer` Suites** (`findfmt_rs/tests/`, `findfmt_rs/fuzz/`): Deterministic
     `proptest` suites and `cargo-fuzz` targets stress-testing arbitrary byte slices across shebang
     extraction, magic-byte sniffing, natural version sort keys, `.gitignore` glob automata, and synthetic
     directory trees.
  3. **Continuous CI Integration**: Deployed via SHA-256 digest-pinned `.clusterfuzzlite/` builders (with
     `maturin` pin parity against `pyproject.toml`, `mirror.gcr.io` Docker Hub mirror configuration via
     `tools/workflows/configure_docker_mirror.sh`, and `keep-unaffected-fuzz-targets: true`) in
     `.github/workflows/cflite.yml`, resolving OpenSSF Scorecard `FuzzingID`
     ([Code Scanning Alert #48](https://github.com/bdperkin/findfmt/security/code-scanning/48)).

#### 3.6.4. Active Maintenance & Release Hygiene (MaintainedID)

- **Threat Vector**: Abandoned dependencies or unmaintained libraries failing to address upstream security
  advisories.
- **Mitigation**: `findfmt` follows Semantic Versioning with automated multi-platform CI, push/PR and
  scheduled weekly dependency security audits (`uv audit` and `tools/workflows/ci_security_audit.sh`),
  automated CodeQL and Trivy scanning, and a curated changelog whose section for each version becomes that
  release's GitHub Release notes.

#### 3.6.5. Third-Party Rust Crate License & Source Auditing

- **Threat Vector**: Copyleft or unapproved transitive Rust crates, wildcard version specifiers, or unverified
  git/registry sources entering native PyO3 binary wheels (`findfmt_rs`).
- **Mitigation**: `findfmt_rs/deny.toml` enforces [`cargo-deny`](https://github.com/EmbarkStudios/cargo-deny)
  policy checks (`cargo deny --manifest-path findfmt_rs/Cargo.toml check licenses bans sources`) permitting
  only OSI-approved permissive SPDX licenses (`MIT`, `Apache-2.0`, `Apache-2.0 WITH LLVM-exception`,
  `BSD-2-Clause`, `BSD-3-Clause`, `Unicode-3.0`, and `Zlib`), rejecting wildcard crate versions and unreviewed
  duplicate crate versions (with any unavoidable transitive duplicates explicitly scoped and documented under
  `bans.skip`), and restricting crate sources exclusively to `crates.io`. Complete third-party crate license
  texts and copyright attributions are deterministically generated via
  [`cargo-about`](https://github.com/EmbarkStudios/cargo-about) (`findfmt_rs/about.toml` and
  `findfmt_rs/about.hbs`) into `THIRD_PARTY_LICENSES.md` and bundled alongside `LICENSE` in wheel
  `.dist-info/licenses/` metadata (`project.license-files` in `pyproject.toml`).

#### 3.6.6. Immutable Releases, Artifact Attestations & SLSA Provenance (SignedReleasesID)

- **Threat Vector**: Mutable GitHub Releases or unsigned distribution archives could allow post-publication
  tag reassignment, silent asset replacement, or unverified wheel and `sdist` downloads.
- **Mitigation**: GitHub **Immutable Releases** are enabled at the repository level, locking every published
  non-draft release, its Git tag, and its attached assets against post-publication modification or deletion
  (draft releases maintained by `.github/workflows/release-drafter.yml` remain mutable until superseded, and a
  manual `workflow_dispatch` run cannot modify an already-published immutable release). During publication,
  the isolated `attest-distributions` job (`contents: read`, `id-token: write`, `attestations: write`, outside
  `pypi` and `testpypi`) computes a deterministic `SHA256SUMS` manifest across all wheels and the `sdist`,
  signs SLSA v1.0 build provenance (`https://slsa.dev/provenance/v1`) via `actions/attest` covering every
  `dist/*` archive and `SHA256SUMS`, and exports both `findfmt-<version>-provenance.sigstore.json` and
  `findfmt-<version>.intoto.jsonl` for atomic attachment to the GitHub Release alongside `dist/*`:
  ```bash
  # Verify any downloaded wheel, sdist, or SHA256SUMS online against GitHub Attestations
  gh attestation verify findfmt-1.5.6-py3-none-any.whl --owner bdperkin
  gh attestation verify findfmt-1.5.6.tar.gz --owner bdperkin

  # Verify offline using exported trust roots, the attached Sigstore or in-toto bundle, and SHA256SUMS
  gh attestation trusted-root > trusted_root.jsonl  # Export once while online before disconnecting
  gh attestation verify SHA256SUMS --owner bdperkin \
    --bundle findfmt-1.5.6-provenance.sigstore.json \
    --custom-trusted-root trusted_root.jsonl
  sha256sum --ignore-missing -c SHA256SUMS
  ```

### 3.7. Security Requirements, Trust Boundaries & Assurance Case

This section summarizes what users can and cannot expect from `findfmt` in terms of security and provides a
structured assurance case demonstrating how the threat model, trust boundaries, secure design principles, and
defensive controls satisfy those requirements.

#### 3.7.1. Security Requirements & Non-Goals

- **What Users Can Expect**:
  - Safe execution against untrusted directory trees, hostile filenames, crafted file contents, untrusted
    `--from-file` / `stdin` path lists, and untrusted repository-local configuration files (`.findfmt.toml`,
    `pyproject.toml`) without shell injection, catastrophic regex backtracking (ReDoS), FIFO hangs, silent
    symlink/path escapes, interactive TTY terminal injection, HTML/RST injection, CSV/TSV spreadsheet formula
    injection (when `--csv-safe` is enabled), or repo-local security downgrades. Note that non-TTY piped
    output and literal modes (`-N` / `--literal`, `-0` / `--print0`) preserve raw control characters for
    downstream pipeline interoperability unless `-q` / `--hide-control-chars` is passed, and CSV/TSV formula
    neutralization is opt-in via `--csv-safe` (`csv_safe` defaults to `false`).
  - Zero network egress during core CLI and library execution (`findfmt` operates strictly offline on local
    filesystems; no credentials or secrets are stored or transmitted by the CLI).
  - Memory-safe execution across both Python (`src/findfmt/`) and Rust (`findfmt_rs/` with
    `#![forbid(unsafe_code)]`), backed by signed SLSA v1.0 release provenance attestations.
- **What Users Cannot Expect (Out of Scope / Non-Goals)**:
  - `findfmt` is a local user-space utility and does not defend against a compromised operating system, root
    attacker, or malicious locally installed Python/Rust packages in the user's environment.
  - Optional third-party deep content inspectors (such as `puremagic` when `PUREMAGIC_DEEPSCAN` is enabled or
    optional `magika` native models) execute outside an OS sandbox; `findfmt` bounds reads and isolates errors
    where supported, but cannot guarantee zero vulnerabilities inside optional third-party libraries.
  - `findfmt` does not provide file encryption, access control enforcement beyond standard OS file
    permissions, or remote authentication.

#### 3.7.2. Trust Boundaries

| Untrusted Input Boundary                                               | Trust Boundary & Enforced Controls                                                                                                                                                                                                                                                                                                                                           |
| :--------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Untrusted directory trees, symlinks & special files                    | Symlink cycle tracking (`DirKey`/canonical paths), `O_NONBLOCK` + `O_NOFOLLOW` + `fstat(S_ISREG)` regular-file validation, `-x` filesystem confinement, `--filelimit` & `-L` bounds (§3.1, §3.2.2)                                                                                                                                                                           |
| Crafted file contents, ignore files & `.git` pointers                  | Strict byte read caps (`2–8 KiB` headers, `4 MiB` ignore files, `64 KiB` `.git` pointers, `1 MiB` TOML configs), linear-time Thompson NFA matchers, FFI panic containment (§3.1.3, §3.2.1, §3.2.3)                                                                                                                                                                           |
| Untrusted `--from-file` / `stdin` path streams                         | `64 KiB` record bounds, NUL-byte rejection, lexical + canonical root confinement by default (`--allow-outside-root` opt-in) (§3.1.2, §3.2.1)                                                                                                                                                                                                                                 |
| Auto-discovered repo-local configs (`.findfmt.toml`, `pyproject.toml`) | POSIX UID/world-writable/mount/`$HOME` traversal stops, allowlisted safe keys, blocked security-sensitive overrides and downgrades (§3.3.3)                                                                                                                                                                                                                                  |
| Terminal, pager, `--output`, & markup/spreadsheet sinks                | Fixed-point ANSI/C1/BiDi sanitization in interactive TTY and Rich visual formatters (piped/literal streams preserve raw bytes unless `-q` is set), `safe_which()` + `shell=False` + `LESSSECURE=1` paging, `0600` atomic `--output` with symlink validation, HTML URI allowlist + CSP, RST escaping, and opt-in `--csv-safe` formula neutralization (§3.3.1, §3.3.2, §3.4.2) |

#### 3.7.3. Secure Design Principles & Countered Weaknesses

`findfmt`'s architecture systematically applies foundational secure design principles and counters common
implementation weaknesses:

- **Fail-Safe Defaults & Least Privilege**: Root confinement (`--from-file`), symlink non-traversal, TTY BiDi
  and control masking, `LESSSECURE=1` paging, `0600` atomic staging, read-only CI `contents: read` workflows,
  and non-root release containers deny dangerous behaviors unless explicitly opted into.
- **Complete Mediation & Input Allowlisting**: Every untrusted input boundary—CLI flags, TOML keys, `sort`
  criteria, HTML `base_href` schemes (`http`, `https`, `file`, or relative), `path` confinement, and
  executable lookup (`safe_which()`)—validates against explicit allowlists rather than fragile exclusion
  lists.
- **Defense in Depth & Memory Safety**: Combining memory-safe Rust (`#![forbid(unsafe_code)]`, no `unwrap`/
  `expect`) with automatic Python fallback on `PanicException`, linear-time Thompson NFAs, bounded descriptor
  reads, and multi-tier CI verification (100% statement and branch coverage, CodeQL, Trivy, `semgrep`,
  `zizmor`, `cargo-audit`, `cargo-deny`, ClusterFuzzLite Atheris AddressSanitizer, `cargo-fuzz`, and
  `proptest`) directly counters `CWE-22` (Path Traversal), `CWE-78` (OS Command Injection), `CWE-79` (XSS),
  `CWE-150` (Control Sequence Injection), `CWE-367` (TOCTOU), `CWE-400` / `CWE-1333` (Resource Exhaustion /
  ReDoS), and `CWE-1236` (Spreadsheet Formula Injection).
