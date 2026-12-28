# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.7.0] - 2026-12-27

### Added

- *(i18n)* Add full **Punjabi (`pa`)** GNU `gettext` catalog (303/303 entries, Gurmukhi script, CLDR two-form
  zero-singular `nplurals=2; plural=(n > 1);`), `DD/MM/YYYY` timestamp fallback, and Sphinx localized
  documentation catalogs and India flag (`docs/source/_static/flags/pa.svg`) (`#220`, `#1020`).
- *(i18n)* Add full **Brazilian Portuguese (`pt_BR`)** GNU `gettext` catalog (303/303 entries using PT-BR
  developer terminology, `nplurals=2; plural=(n > 1);`), comma decimal / dot thousands formatting and
  `DD/MM/YYYY` timestamp fallback, and Sphinx localized documentation catalogs and Brazil flag
  (`docs/source/_static/flags/pt_BR.svg`) (`#224`, `#1021`).
- *(i18n)* Add full **Italian (`it`)** GNU `gettext` catalog (303/303 entries,
  `nplurals=2; plural=(n != 1);`), comma decimal / dot thousands formatting and `DD/MM/YYYY` timestamp
  fallback, and Sphinx localized documentation catalogs and Italy flag (`docs/source/_static/flags/it.svg`)
  (`#246`, `#1022`).
- *(i18n)* Add full **Korean (`ko`)** GNU `gettext` catalog (303/303 entries, Hangul CJK double-width
  alignment, single-form `nplurals=1; plural=0;`), `YYYY년 MM월 DD일` timestamp fallback, and Sphinx localized
  documentation catalogs and South Korea flag (`docs/source/_static/flags/ko.svg`), closing out the Japonic &
  Koreanic epic (`#258`, `#205`, `#1026`, `#1027`).
- *(i18n)* Add full **Turkish (`tr`)** GNU `gettext` catalog (303/303 entries, dotted/dotless I orthography
  with locale-independent ASCII glob matching, `nplurals=2; plural=(n != 1);`), comma decimal / dot thousands
  formatting and `DD.MM.YYYY` timestamp fallback, and Sphinx localized documentation catalogs and Turkey flag
  (`docs/source/_static/flags/tr.svg`) (`#261`, `#1029`).
- *(i18n)* Add full **Vietnamese (`vi`)** GNU `gettext` catalog (303/303 entries, NFC/NFD stacked diacritic
  width verification, single-form `nplurals=1; plural=0;`), comma decimal / dot thousands formatting and
  `DD/MM/YYYY` timestamp fallback, and Sphinx localized documentation catalogs and Vietnam flag
  (`docs/source/_static/flags/vi.svg`), bringing shipped localization support to **21 languages** and
  completing the Tier 3 localizations milestone (`#267`, `#1030`).

### Fixed

- *(deps)* Require `docutils>=0.23.1` and scope the `docs` dependency group to Python `>=3.13`, resolving
  `GHSA-c3cf-rq9c-2hg9` and `GHSA-v94f-35v7-v735` (`#1023`).
- *(rust)* Simplify chained `if` condition in `findfmt_rs/src/glob_u32.rs` to satisfy Rust `1.101` Clippy
  `ifs_as_logical_ops` (`#1026`).
- *(ci)* Scope the `cargo-llvm-cov` GitHub Actions cache key by Python matrix version to prevent cross-Python
  shared-library cache poisoning (`#1028`).

### Maintenance

- *(ci)* Switch Mergify queue update method to `merge` (`#1018`), remove deprecated `merge_queue.mode`
  (`#1025`), update GitHub Actions (`#1013`), `pre-commit` hooks (`#1019`), lock files (`#1017`), and record
  the `v1.6.2` release and milestone closure (`#1015`).

## [1.6.2] - 2026-12-20

### Added

- *(i18n)* Add full **Arabic (`ar`)** GNU `gettext` catalog (303/303 entries, CLDR six-form pluralization
  `zero`/`one`/`two`/`few`/`many`/`other`), RTL `FSI`/`PDI` cell-isolation and `<html lang="ar" dir="rtl">` +
  `<bdi>` verification with `harakat` combining marks, Western ASCII numerals and `DD/MM/YYYY` timestamp
  fallback, and Sphinx localized documentation catalogs and Saudi Arabia flag
  (`docs/source/_static/flags/ar.svg`) (`#225`, `#1009`).
- *(i18n)* Add full **Russian (`ru`)** GNU `gettext` catalog (303/303 entries, first Cyrillic script catalog
  and first shipped three-form Slavic pluralization `1`, `2–4`, `5–0` / teens `11–14`), non-breaking space
  (`\u00a0`) thousands grouping / comma decimal and `DD.MM.YYYY` timestamp fallback, and Sphinx localized
  documentation catalogs and Russia flag (`docs/source/_static/flags/ru.svg`) (`#226`, `#1010`).
- *(i18n)* Add full **Indonesian (`id`)** GNU `gettext` catalog (303/303 entries, first Austronesian catalog
  with single-form pluralization `nplurals=1; plural=0;`), dot thousands / comma decimal and `DD/MM/YYYY`
  timestamp fallback, and Sphinx localized documentation catalogs and Indonesia flag
  (`docs/source/_static/flags/id.svg`), bringing shipped localization support to **15 languages** and
  completing the Tier 2 localizations milestone (`#227`, `#1011`).

## [1.6.1] - 2026-12-19

### Added

- *(i18n)* Add full **Bengali (`bn`)** GNU `gettext` catalog (303/303 entries, CLDR two-form zero-singular
  `nplurals=2; plural=(n > 1);`), Bengali script conjunct and South Asian lakh/crore (`[3, 2, 0]`) grouping
  tests, `DD/MM/YYYY` timestamp fallback, and Sphinx localized documentation catalogs and Bangladesh flag
  (`docs/source/_static/flags/bn.svg`) (`#218`, `#1004`).
- *(i18n)* Add full **Urdu (`ur`)** GNU `gettext` catalog (303/303 entries, `nplurals=2; plural=(n != 1);`) as
  the first shipped Right-to-Left (RTL) message catalog, with Perso-Arabic RTL `FSI`/`PDI` cell-isolation and
  `<html lang="ur" dir="rtl">` + `<bdi>` verification, `DD/MM/YYYY` timestamp fallback, and Sphinx localized
  documentation catalogs and Pakistan flag (`docs/source/_static/flags/ur.svg`) (`#219`, `#1005`).
- *(i18n)* Add full **European Portuguese (`pt`)** GNU `gettext` catalog (303/303 entries using PT-PT
  terminology, `nplurals=2; plural=(n != 1);`), comma decimal / dot thousands formatting and `DD/MM/YYYY`
  timestamp fallback, and Sphinx localized documentation catalogs and Portugal flag
  (`docs/source/_static/flags/pt.svg`), bringing shipped localization support to **12 languages** (`#223`,
  `#1006`).
- *(i18n)* Complete foundational **Right-to-Left (RTL) & Bidirectional (BiDi)** terminal and HTML formatting
  infrastructure following the **Option 1: Implicit Terminal BiDi** ADR (`#448`, `#229`), backed by 16
  cross-OS golden RTL snapshots (`tests/fixtures/rtl_snapshots.json`) and width/logical-order/`#403`/HTML
  invariant suites covering `ar`, `ur`, `fa`, and `he` (`#450`, `#1001`).
- *(format)* Emit script-aware `<html lang="..." dir="rtl|ltr">` (supporting `ar`, `ur`, `fa`, `he`, `nqo`,
  and `ku_Arab`/`ckb` RTL vs. Latin `ku`/`ku_Latn` LTR), `<bdi>` path isolation, CSS logical margins, and
  LTR-isolated `<pre class="tree">` blocks in `HtmlFormatter` (`#449`, `#1000`).

### Fixed

- *(format)* Isolate strong-RTL cells, headers, titles, badges, summary labels, and tree nodes with balanced
  zero-width Unicode `FSI`/`PDI` (`\u2068`–`\u2069`) after `#403` `Cf` masking in `RichTableFormatter`,
  `RichTreeFormatter`, `CsvTableFormatter`, `format_tag_badge()`, and `format_summary_panel()` without
  `python-bidi` or `CSI 8 l`, keeping borders and connectors aligned while leaving LTR/CJK and piped outputs
  byte-identical (`#449`, `#1000`).

### Documentation

- *(i18n)* Close out RTL/BiDi formatting support (`#229`, `#1002`) and the i18n Platform Infrastructure epic
  (`#276`, `#1003`), update the `i18n` badge to `12 languages` across `README.md` and `docs/source/index.md`,
  and synchronize `ACCESSIBILITY.md` and `docs/source/guides/localization_plan.md` (`#218`, `#219`, `#223`,
  `#1004`, `#1005`, `#1006`).

### Maintenance

- *(roadmap)* Record the `v1.6.0` release and milestone closure (`#998`) and add Tier 4 localization
  milestones `v1.7.1` and `v1.7.2` in `TODO.md` (`#999`).

## [1.6.0] - 2026-12-18

### Added

- *(i18n)* Add full **Simplified Chinese (`zh_CN`)** GNU `gettext` catalog (303/303 entries,
  `nplurals=1; plural=0;`), CJK double-width table/tree/HTML validation, Sphinx localized documentation
  catalogs and flag (`docs/source/_static/flags/zh_CN.svg`), and BCP-47 `lang` attribute normalization in the
  Sphinx language switcher (`#216`, `#993`).
- *(i18n)* Add full **Hindi (`hi`)** GNU `gettext` catalog (303/303 entries, CLDR two-form zero-singular
  `nplurals=2; plural=(n > 1);`), Devanagari rendering and South Asian lakh/crore number grouping tests,
  Indian `DD/MM/YYYY` timestamp fallback, and Sphinx localized documentation catalogs and flag
  (`docs/source/_static/flags/hi.svg`) (`#217`, `#994`).
- *(i18n)* Add full **British English (`en_GB`)** GNU `gettext` catalog (303/303 entries with UK spellings),
  exact-locale UK `DD/MM/YYYY` timestamp fallback (`en_gb` -> `%d/%m/%Y %H:%M:%S`) keeping `en`/`en_US`
  unchanged, Sphinx localized documentation catalogs, and US/UK flag switcher split (`en` -> US flag `en.svg`
  / `English (US)`, `en_GB` -> Union Jack `en_GB.svg` / `English (UK)`) (`#234`, `#995`).
- *(i18n)* Add full **Traditional Chinese - Taiwan (`zh_TW`)** GNU `gettext` catalog (303/303 entries using
  idiomatic Taiwan computing terminology, `nplurals=1; plural=0;`), CJK double-width rendering and CLI locale
  tests, and Sphinx localized documentation catalogs and flag (`docs/source/_static/flags/zh_TW.svg`),
  bringing shipped localization support to **9 languages** (`#238`, `#996`).

### Fixed

- *(i18n)* Add `safe_strftime()` in `src/findfmt/utils/_time_format.py` so non-ASCII literal timestamp formats
  (such as CJK `年`/`月`/`日`) render reliably on macOS Python 3.11 under `LC_CTYPE=C` (`#216`, `#993`).

### Documentation

- *(i18n)* Record the Terminal BiDi Rendering Strategy Architecture Decision Record
  (`docs/source/guides/terminal_bidi_adr.md`) evaluating Implicit Terminal BiDi vs. `python-bidi` vs. none
  across GNOME Terminal/VTE, `Konsole`, iTerm2, Windows Terminal, and `mlterm`, selecting **Option 1: Implicit
  Terminal BiDi** and aligning follow-up RTL issues `#449`, `#450`, `#229`, and `#276` (`#448`, `#992`).
- *(docs)* Update the `i18n` badge to `9 languages` across `README.md` and `docs/source/index.md` and update
  supported locale documentation in `ACCESSIBILITY.md` and `docs/source/guides/localization_plan.md` (`#216`,
  `#217`, `#234`, `#238`, `#993`, `#994`, `#995`, `#996`).

### Maintenance

- *(ci)* Configure Mergify's serial in-place merge queue (`speculative_checks: 1`, `merge_method: squash`,
  `update_method: merge`) compatible with the `Protect main` ruleset (`#991`) and record the `v1.5.6` release
  and milestone closure in `TODO.md` (`#990`).

## [1.5.6] - 2026-12-17

### Added

- *(i18n)* Complete pre-`v1.6` GNU `gettext` internationalization readiness across CLI, configuration
  templates, formatters, and parsers: add deferred `N_()` extraction markers for runtime CLI help, panel, and
  wrapper translation (`--locale <lang> --help`, `--help-all`), localize remaining user-facing messages and
  complete pluralized sentences without Rich markup inside `gettext` calls, emit active BCP-47
  `<html lang="...">`, and re-extract and sync `findfmt.pot` and all 5 shipped catalogs (`en`, `es`, `fr`,
  `de`, `ja`) to 100% translated with zero fuzzy or obsolete entries (`#803`, `#969`, `#970`, `#974`, `#976`).

### Fixed

- *(i18n)* Fix POSIX `C` / `C.UTF-8` `LANGUAGE` precedence, BCP-47 hyphen/`@modifier` normalization, and stale
  host OS `localeconv()` / `nl_langinfo()` leakage when target OS locales are uninstalled; expand regional
  defaults and Tier 1-3 plural-rule specs (`#969`, `#971`, `#974`, `#975`).
- *(i18n,tooling)* Fix `_PLURAL_HEADER_RE` truncation on `n` expressions, skip `#, fuzzy` and empty plural
  entries in `tools/hatch_build.py` `.mo` compilation, enforce contiguous `0..nplurals-1` arity and stacked
  Rich/CLI-flag/BiDi validation in `tools/i18n_validation.py`, remove hardcoded `"0.8.0"` catalog headers, and
  prevent placeholder token collisions across `(msgid, msgid_plural)` (`#971`, `#975`).

### Security

- *(packaging)* Audit native `cp311-abi3` wheels, pure-Python fallback wheels, `sdist`, Cargo crate metadata,
  and supply chain compliance: update yanked `serde_core` and `serde_derive` (`1.0.229` → `1.0.230`) in
  `findfmt_rs/fuzz/Cargo.lock`, extend `tools/workflows/ci_security_audit.sh` to audit
  `findfmt_rs/fuzz/Cargo.lock`, add `/findfmt_rs/fuzz` security-only Dependabot monitoring, enforce `maturin`
  version-pin parity across `uv.lock`/ClusterFuzzLite/release workflows, and fix HTML-escaped quotes in
  `findfmt_rs/about.hbs` and `THIRD_PARTY_LICENSES.md` (`#804`, `#977`).

### Documentation

- *(community)* Audit and synchronize all six root community and governance documents (`README.md`, `LICENSE`,
  `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `SECURITY.md`, `ACCESSIBILITY.md`), align the PyPI and README
  summary with GitHub repository metadata, refresh badges (`46` → `44`) across `README.md`,
  `docs/source/index.md`, and Sphinx locale catalogs, and eliminate all 115 Vale prose warnings across the
  repository (`#983`, `#978`, `#987`).

### Maintenance

- *(ci,pre-commit)* Add `no-commit-to-branch`, `check-xml`, `pretty-format-json` (`--indent=2`), and manual
  `uv-audit` (`ci.skip`) pre-commit hooks (`#964`, `#966`); align Mergify rules with CodeRabbit-skipped bot
  and `automerge` PRs plus `renovate/stability-days` cooldown (`#967`, `#968`, `#987`); configure
  `mirror.gcr.io` Docker Hub mirroring in CI and ClusterFuzzLite (`keep-unaffected-fuzz-targets: true`),
  resolve Code Scanning Alert `#115` with a SHA-pin regression test, and skip `Container Smoke Test` on
  `TODO.md`-only PRs (`#973`, `#978`); sync `.github/labels.yml` and `.github/labeler.yml` and remove
  completed `.github/prompts/create-language-epic.md` and `.github/ISSUE_TEMPLATE/rust_port.yml` (`#983`,
  `#987`); pin Rust toolchain/cache in `dependency-matrix.yml` (`#977`); and refresh lockfiles (`#938`).
- *(release)* Complete the pre-`v1.6` contract stability, i18n pipeline, packaging, root-documentation, and
  Go/No-Go readiness epic (`#801`, `#805`).

## [1.5.5] - 2026-12-15

### Changed

- *(api)* Harden public Python API and model contracts ahead of `v1.6.x` localization: normalize and validate
  `TraversalConfig.sort_by` via `resolve_sort_key()`, coerce
  `root_paths`/`include_patterns`/`exclude_patterns` to immutable tuples, introduce
  `ConfigurationError(FindFmtError, ValueError)`, promote public `InvalidPatternError` and
  `OverflowBoundError`, enforce `accumulated_size >= 0` parity across Python and Rust, coerce `str` paths in
  `get_formatter()`, sanitize diagnostics across older `FindFmtError` subclasses, and tighten `_rust_ext.pyi`
  stubs and `tools/api_surface.py` signature checks (`#802`, `#948`, `#954`).
- *(config)* Add `--no-*` negation pairs for 7 config-backed boolean flags plus `--file-limit`,
  `--dirs-first`, and `--files-first` kebab-case aliases; make format precedence Click parameter-source aware;
  exclude CLI-only parameters from `--show-config`; allow glob character classes in `FINDFMT_*` list values
  with explicit syntax errors; reject unexpected sibling top-level keys in standalone TOML configs; validate
  `sort` eagerly; guard `hide_control_chars` against repo-local downgrades; isolate `FINDFMT_` prefix
  stripping to environment variables; and expand `~` with empty-path rejection (`#950`, `#956`).

### Fixed

- *(cli,format)* Route the `findfmt` script entry point through `findfmt.cli:main`, handle `BrokenPipeError`
  cleanly on `--version` across all 7 commands, pass wrapper prog names into `--help-all`, allow
  `--known-tags`/`--diagnostics` config-bypass behavior, contain output-streaming `OSError` and `SIGINT`
  unpaged-buffer flushing, escape lone surrogates and handle `--no-indent` in `YamlFormatter`, guard `--cp437`
  and `NO_COLOR` pager safety for machine-readable formats, and emit explicit `<error>`/`<symlink>` metadata
  in `XmlFormatter` (`#949`, `#955`).

### Security

- *(scorecard)* Migrate `main` from classic branch protection to an active GitHub Repository Ruleset
  (`Protect main`, empty bypass list, `strict_required_status_checks_policy: true`), resolving OpenSSF
  Scorecard `Branch-Protection` (`-1` → `4/10` solo-maintainer ceiling without admin bypass) (`#865`, `#947`,
  `#962`).
- *(governance)* Achieve the OpenSSF Best Practices **Silver** badge for Project `15282` (`CII-Best-Practices`
  `5/10` → `7/10`, raising the aggregate OpenSSF Scorecard score to `7.8/10`): add `GOVERNANCE.md` (governance
  model, roles, 7-day access continuity plan, bus factor roadmap, DCO 1.1), document Python/Rust coding
  standards, 100% testing policy, and DCO 1.1 sign-off in `CONTRIBUTING.md`, add private vulnerability
  response workflow, reporter credit policy, and Security Requirements / Trust Boundaries / Assurance Case in
  `SECURITY.md`, and add end-to-end Scorecard governance invariants closing Epic `#862` (`#866`, `#862`,
  `#960`, `#961`, `#962`).

### Documentation

- *(docs)* Synchronize `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `SUPPORT.md`,
  `ACCESSIBILITY.md`, `docs/performance.md`, and all Sphinx user/CLI/quality guides with `v1.5.5` flags,
  configuration keys, exit codes, and hybrid workflows; align Python Google-style docstrings, Rust `///`/`//!`
  doc comments, and `src/findfmt/_rust_ext.pyi` type stubs; and add end-to-end doc/stub parity invariants
  closing Epic `#798` (`#799`, `#800`, `#798`, `#957`, `#958`, `#959`).

### Maintenance

- *(style,deps)* Apply deterministic blank-line-after-block formatting and decompose `>350`-line modules
  (`#945`, `#946`), and update pre-commit hook revisions (`#943`).

## [1.5.4] - 2026-12-14

### Security

- *(cli,format)* Harden terminal/ANSI sanitization with fixed-point multi-pass CSI/OSC/DCS/SOS/PM/APC and C1
  stripping, sanitize Rich Table/Tree/CSV-Table/Summary and HTML title/badge/MIME/metadata fields against
  ANSI/BiDi injection, eliminate shell invocation in Rich paging and CWD binary hijacking on Windows, escape
  reStructuredText directives (`.. include::`) and tables, restrict HTML `base_href` schemes and add a default
  Content-Security-Policy header, and harden CSV formula neutralization, OSC-8 hyperlinks, and `--output`
  symlink/permission handling (`#923`, `#928`, `#791`, `#940`).
- *(config)* Enforce trust boundaries on auto-discovered repository-local configs (blocking restricted
  security-sensitive keys and security downgrades), add POSIX ownership/world-writable/mount/`$HOME` guards to
  ancestor config discovery, cap TOML reads at 1 MiB with `RecursionError` handling and sanitized diagnostics,
  and restrict global `.gitignore` discovery to user/system git configuration rather than untrusted repository
  `.git/config` (`#924`, `#929`).
- *(engine)* Bound ignore-file and `.git`/`commondir` reads via non-blocking `O_NONBLOCK` + `fstat` regular
  file checks, replace quadratic/ReDoS glob matching with linear-time Thompson NFA simulation and pattern
  caps, enforce `O_NOFOLLOW` on regular-file reads and remove blocking `identify` fallbacks, honor `-x` and
  `--filelimit` in `--du` and `--prune` (with `saturating_add` in Rust), and harden `--from-file` stream
  record caps, symlink-escape confinement, and OS-independent NUL-byte path rejection (`#925`, `#930`, `#790`,
  `#939`).
- *(tooling)* Enforce HTTPS for remote i18n translation endpoints, loopback-only HTTP for local Ollama,
  redirect blocking, and bounded response reads; reject unexpected control/ANSI/Rich sequences in translated
  `.po` catalogs; switch `tools/container_install_wheel.sh` to `mktemp -d`; enforce `yaml.SafeLoader`,
  `hatch-vcs` lower bounds, narrower Ruff security rules, `cargo-deny` `unmaintained = "all"`, and flag-prefix
  validation in `tools/sync_labels.py` (`#926`, `#931`).

### Testing

- *(coverage)* Complete repository-wide Python and Rust statement/branch coverage and dead-code audit, prune
  seven unreachable compatibility shims, and permanently enforce 100% statement and branch coverage across
  both `src/findfmt/` and all 56 `tools/` modules (`--cov=findfmt --cov=tools --cov-fail-under=100`), closing
  Epic `#785` (`#786`, `#787`, `#785`, `#927`, `#933`, `#936`).
- *(fuzz)* Expand Rust `cargo-fuzz` targets (`fuzz_patterns_and_ignore` + seed corpus), `proptest` suites, and
  Python↔Rust differential property harnesses; add deterministic CI-fast adversarial fuzz suites under
  `tests/fuzz/` for `--from-file`/stdin parsers, layered TOML/env config and glob/shebang patterns, all 14
  output formatters on hostile filenames, and end-to-end fuzz governance invariants closing Epic `#788`
  (`#789`, `#790`, `#791`, `#788`, `#932`, `#939`, `#940`, `#941`).

### Dependencies

- *(deps)* Refresh Rust lockfiles (`memchr` `2.8.4`, `cc` `1.13.0`, `find-msvc-tools` `0.1.17`) and
  `THIRD_PARTY_LICENSES.md`, update `types-pyyaml` (`6.0.12.20261206`), and update SHA-pinned GitHub Actions
  (`astral-sh/setup-uv` `v10.4.2`, `taiki-e/install-action` `v2.90.16`) (`#860`, `#935`, `#937`).

## [1.5.3] - 2026-12-12

### Performance

- *(cli)* Reduce CLI cold-start and import latency through PEP 562 lazy package exports (`__getattr__`),
  deferred heavy CLI/formatter/fallback imports, single-parse `pyproject.toml` configuration discovery, and a
  `--version` fast-path (`#910`, `#914`).
- *(rust)* Eliminate hot-loop NFA/glob allocations in `findfmt_rs` via reusable `NfaScratch` with reverse rule
  short-circuiting and literal/suffix fast-paths, remove per-file `OwnerCaches` cloning and per-root
  `git config` subprocess forks, deduplicate traversal/header syscalls, cache `Arc<MimeSnapshot>`, skip
  `scoped_rust_hooks` on native walks, and bound sorted streaming panic-replay memory to O(1) (`#911`,
  `#916`).
- *(format)* Replace per-line `stream.reconfigure()` flushes with single-configure `surrogateescape` streaming
  I/O, accelerate JSON/XML/control-character sanitizers and locale number/time formatting, add streaming
  output for `json`, `yaml`, and `markdown`, replace O(N²) `--from-file` sorting with chunked
  `classify_batch_rs` FFI batching, and optimize pure-Python fallback traversal and classifier paths (`#912`,
  `#915`).

### Fixed

- *(traversal)* Stop skipping non-executable (`0o644`) extensionless `#!` shebang scripts under
  `--tag <interpreter>` (including `--prune`) in both Python and Rust, and derive `INTERPRETER_TAGS` from
  `identify.interpreters.INTERPRETERS` with cross-backend parity tests (`#900`, `#902`).
- *(cli)* Comment out default entries in `--generate-config` and preserve wrapper command defaults above TOML
  configuration files, stop treating `-h` (`--human-readable`) as a help flag, fix `--show-config` negated
  format reporting and `--` option pre-scanners, and convert unhandled parser, `OverflowError`, and
  `MarkupError` failures into localized diagnostics (`#898`, `#906`).
- *(cli)* Harden `--output` handling for `/dev/null`, FIFOs, and symlinks without mutating process-wide
  `os.umask`, fix `_StreamingPagerStream` first-screen duplication and O(N²) line counting while preserving
  `--literal`/`--print0` bytes under `NO_COLOR=1`, emit valid XML 1.0 under `--literal`, and guard `SIGPIPE`
  descriptor teardown (`#899`, `#907`).
- *(parity)* Resolve traversal, `--prune`, `.dockerignore` Thompson NFA, invalid glob bracket range
  (`InvalidPatternError`), `package.json` `"files"`/`"bin"`, ignore, and sorting divergences between
  `findfmt_rs` and `_fallback.py` (`#903`, `#908`).
- *(parity)* Align `PermissionDenied` (`chmod 000`) and TOCTOU FIFO-swap classification in Rust with Python
  fallback, fix `file_format` compound-extension tags and `UnsupportedClassifierError` backend lists, guard
  `magika_backend` cache access with a lock, and route online `--from-file` classification through
  `findfmt.core.classify_file` (`#904`, `#909`).

### Testing

- *(refactor)* Decompose all remaining unit test modules exceeding 350 lines into behavior-grouped suites
  (bringing `src/`, `findfmt_rs/`, `tools/`, and `tests/` to zero files over 350 lines) and add permanent
  modularity and suppression-audit invariants in `tests/unit/test_configs/test_package_invariants.py`, closing
  Epic `#792` (`#796`, `#797`, `#792`, `#918`, `#919`, `#920`).
- *(parity)* Complete hybrid Python/Rust architecture, parity, and performance audits (`#782`, `#783`,
  `#784`), harden streaming panic-replay recovery, and add end-to-end parity verification closing Epic `#781`
  (`#781`, `#901`, `#905`, `#913`, `#917`).

## [1.5.2] - 2026-12-11

### Changed

- *(core,rust)* Decompose remaining oversize Python runtime modules (`formatters/__init__.py`,
  `traversal/engine.py`, `i18n.py`) and Rust modules (`tree_magic.rs`, `classifier_helpers.rs`,
  `ignore_stack.rs`, `classifier_stages.rs`, `npm_json.rs`, and Rust test suites) to stay at or below the
  350-line operational ceiling, and audit and remove 15 internal and type-checking suppressions across
  `src/findfmt/` and `findfmt_rs/` while preserving 100% Python and Rust coverage and public API stability
  (`#794`, `#895`).
- *(cli)* Decompose all six oversize `src/findfmt/cli/` modules (`config_schema.py`, `runner.py`, `help.py`,
  `pager.py`, `entrypoints.py`, `options.py`) into focused private helper modules at or below 350 lines,
  eliminate two `PLR0913` suppressions via `FormatterRenderOptions`, and synchronize gettext catalog locations
  and `AGENTS.md` (`#793`, `#894`).
- *(tools)* Decompose all oversize `tools/` maintainer scripts below 350 lines, add `# ty: ignore[...]`
  auditing to `tools/suppression_auditor.py`, and migrate legacy line-numbered `pyproject.toml` suppression
  allowlist entries to inline justifications (`#795`, `#892`).

### Testing

- *(unit)* Organize `tools/` unit tests into `tests/unit/test_tools/` and relocate all remaining top-level
  `tests/unit/test_*.py` suites into domain packages (`test_configs/`, `test_core/`, `test_docs/`,
  `test_i18n/`, `test_rust/`, `test_cli/`, `test_formatters/`, `test_security/`) with an invariant guard in
  `tests/unit/test_configs/test_package_invariants.py` (`#833`, `#834`, `#891`, `#893`).

## [1.5.1] - 2026-12-10

### Features

- *(traversal)* Add native Python and Rust (`findfmt_rs`) presets for `.helmignore` (`helm`),
  `.terraformignore` (`terraform`), and `.cfignore` (`cf`), add root `package.json` `"files"` allowlist
  evaluation (with brace expansion, `"."` / `"./"` entries, mandatory root files, and `"main"` / `"bin"` entry
  point retention) under the `npm` preset, and add container build-context and linter-conscious traversal
  guides (`#111`).
- *(rust)* Implement native GIL-released `IgnoreSource` evaluation in `findfmt_rs` (`findfmt._rust_ext`) for
  all built-in presets (`gitignore`, `docker`, `eslint`, `prettier`, `npm`, `stylelint`), explicit
  `--ignore-file` paths, and root-only `.dockerignore` Go `filepath.Match` + `**` patterns (via a linear-time
  Thompson NFA with descendant-aware `!` directory pruning), expanding `NATIVE_IGNORE_SOURCES` to all built-in
  presets with 100% Rust/Python behavioral parity (`#843`).
- *(traversal)* Implement root-only `.dockerignore` (`docker` preset, `IgnoreDialect.DOCKERIGNORE`) with
  Docker `moby/patternmatcher` Go `filepath.Match` + `**` semantics, leading/trailing `/` normalization,
  last-match-wins `!` re-includes (including descending into excluded directories for re-included descendants
  such as `*` + `!src/app.py`), and comprehensive Docker parity tests (`#446`).
- *(traversal)* Register built-in `gitignore`-dialect `IgnoreSource` presets for `.eslintignore` (`eslint`,
  root-only), `.prettierignore` (`prettier`, root-only), `.npmignore` (`npm`, nested), and `.stylelintignore`
  (`stylelint`, root-only) alongside CLI/configuration reference tables documenting nesting and cross-source
  precedence rules (`#447`).
- *(cli)* Add repeatable `--ignore-type` (comma-separated or repeatable `IgnoreSource` presets) and
  `--ignore-file` (repeatable external ignore file paths) CLI options alongside matching layered configuration
  keys (`ignore_types` / `ignore_files` with singular aliases `ignore_type` / `ignore_file`), `FINDFMT_*`
  environment variables, `--show-config` / `--generate-config` reporting, and `--help-all` / reference
  documentation (`#445`).

### Changed

- *(traversal)* Introduce the pluggable `IgnoreSource` contract and registry (`IgnoreSource`, `IgnoreDialect`,
  `IgnoreMatcher`, `UnsupportedIgnoreSourceError`, `register_ignore_source()`, `unregister_ignore_source()`,
  `get_ignore_source()`, `get_registered_ignore_sources()`, `clear_ignore_sources()`,
  `normalize_ignore_types()`, and `TraversalConfig.ignore_types` / `TraversalConfig.ignore_files`) with
  per-source independent evaluation and automatic pure-Python fallback dispatch in `findfmt.core` (`#444`,
  closing Epic `#383` via end-to-end cross-backend parity tests in `#887`).

### Security

- *(scorecard,release)* Enable GitHub Immutable Releases, sign SLSA v1.0 build provenance attestations
  (`actions/attest`) for all wheels, `sdist`, and `SHA256SUMS` manifests, attach explicit
  `findfmt-<version>-provenance.sigstore.json` and `findfmt-<version>.intoto.jsonl` bundles to GitHub
  Releases, extract reusable release/CI workflow scripts under `tools/workflows/`, and document wheel and
  `sdist` verification commands in `SECURITY.md` (`#864`, `#880`).
- *(ci)* Pin all `dtolnay/rust-toolchain` workflow call sites to the append-only `v1` commit with explicit
  `toolchain: stable` inputs to prevent orphaned-commit provenance drift and resolve `zizmor` Code Scanning
  alerts `#92`–`#111` (`#888`).

## [1.5.0] - 2026-12-08

### Features

- *(classifier)* Add pluggable multi-tier content classification architecture
  (`--classifier <BACKEND[,BACKEND...]>`, `FINDFMT_CLASSIFIER`, `[findfmt].classifier`, `ClassifierBackend`,
  `CustomClassifier`, `ClassifierContext`, `ClassificationOutcome`, `register_classifier()`,
  `unregister_classifier()`, `normalize_classifier_chain()`, and `findfmt --diagnostics` backend reporting)
  supporting ordered priority chains across native Rust and pure-Python engines (`#382`, `#112`–`#114`,
  `#810`–`#814`, `#852`–`#855`, `#857`, `#861`, `#872`, `#875`).
- *(classifier,python)* Add built-in stdlib `mimetypes` extension lookup (`#112`, `#852`) and optional
  pure-Python `filetype` (`pip install 'findfmt[filetype]'`, `#113`, `#853`) and `puremagic`
  (`pip install 'findfmt[puremagic]'`, bounded ZIP and OOXML central-directory container inspection, `#114`,
  `#854`) classification backends with localized fallback diagnostics when optional extras are absent.
- *(classifier,rust)* Add compiled-in `mime_guess` (`#810`, `#855`) and `infer` (`#811`, `#857`) GIL-released
  Rust backends alongside opt-in Cargo-feature backends for `file-format` (`classifier-file-format`) and
  `mimetype-detector` (`classifier-mimetype-detector`, `#812`, `#872`), `tree_magic_mini`
  (`classifier-tree-magic`, `freedesktop.org` `shared-mime-info` subclass hierarchy DAG resolution, `#813`,
  `#861`), and `magika` (`classifier-magika`, pure-Rust `tract` CPU neural text and source-code inference with
  pooled session batching across `classify_batch_rs`, `#814`, `#875`).

### Security

- *(scorecard,rust)* Add a time-bounded `findfmt_rs/osv-scanner.toml` unmaintained-crate exception for
  transitive `paste` `1.0.15` (`RUSTSEC-2024-0436`, unused behind `classifier-magika`) and enforce
  `osv-scanner` configuration validation in CI (`#876`, `#877`), resolving OpenSSF Scorecard Code Scanning
  Alert `#80`.

### Changed

- *(deps,ci)* Raise `findfmt_rs` MSRV to `rust-version = "1.93"`, expand `THIRD_PARTY_LICENSES.md`
  (`cargo-deny` and `cargo-about` permissive policy parity), rebalance pre-`v1.6` roadmap milestones in
  `TODO.md`, and update GitHub Actions (`trivy` `v0.77.0`, `codeql-action` `v4.39.5`, `action-gh-release`
  `v3.0.5`, `taiki-e/install-action` `v2.90.11`), Python development dependencies (`ty` `v1.2.0`, `docutils`
  `0.23.1`), and `pre-commit` hooks (`pyproject-fmt` `v2.31.4`, `uv-pre-commit` `0.13.13`, `djLint` `v1.54.5`,
  `pre-commit-shfmt` `v3.15.0-1`, `semgrep` `v1.188.0`, `vale` `v3.30.0`) (`#851`, `#858`, `#859`, `#873`,
  `#874`, `#875`).

## [1.4.4] - 2026-12-04

### Security

- *(ci,security)* Integrate Aqua Security Trivy (`.github/workflows/trivy.yml`, governed by
  `.trivyignore.yaml` with mandatory review deadlines) across repository lockfiles, `Dockerfile` and IaC
  misconfigurations, secrets, and signed `CycloneDX` `SBOM` container attestations, add `cargo-audit`,
  `cargo-deny`, `pip-audit`, and Dependabot Cargo monitoring, and migrate PR-comment workflows
  (`docs-preview.yml`, `welcome.yml`) off `pull_request_target` (`#595`, `#597`, `#818`, `#826`, `#828`,
  `#830`, `#836`).

### Bug Fixes

- *(release,ci)* Synchronize `findfmt_rs/fuzz/Cargo.lock` alongside `findfmt_rs/Cargo.toml` and
  `findfmt_rs/Cargo.lock` in `tools/verify_release_version.py` (`--write`), add bounded `HTTP 5xx` retry
  backoff, supersession re-checks, and partial-start idempotency around `gh run rerun --failed` in
  `tools/workflows/auto_retry.py`, and align `cliff.toml` unreleased heading casing and zero-padded
  Conventional Commit group parsers (`#841`, `#847`).

### Documentation

- *(rust,packaging)* Generate Sphinx API reference documentation for the compiled `findfmt._rust_ext` PyO3
  module (`docs/source/api/findfmt.rst`, `docs/source/conf.py`) and align `README.md`,
  `docs/source/guides/installation.md`, and `docs/source/quality/hybrid_architecture.md` (with synchronized
  localized `.po` catalogs) to `v1.4.4`'s eight `cp311-abi3` binary wheels, automatic `py3-none-any.whl`
  fallback, and standalone multi-stage `Dockerfile` builds (`#770`, `#832`, `#842`, `#848`).

### Changed

- *(release,packaging)* Configure cross-platform `PyO3/maturin-action` wheel building
  (`.github/workflows/_release-wheels.yml`, `.github/workflows/release.yml`,
  `tools/workflows/verify_wheel_contents.py`) publishing eight `cp311-abi3` binary wheels (`manylinux_2_17`
  and `musllinux_1_2` on Linux `x86_64`/`aarch64`, macOS `x86_64`/`arm64`, and Windows `amd64`/`arm64`)
  alongside the universal `py3-none-any.whl` pure-Python fallback wheel and `sdist`, and migrate
  `.github/release-drafter.yml` to the Release Drafter `v7` category schema (`#595`, `#598`, `#821`, `#827`,
  `#839`).
- *(ci,workflows)* Expand the CI test matrix to execute both compiled Rust and `FINDFMT_NO_EXTENSIONS=1`
  pure-Python fallback backends across Linux, macOS, and Windows, decompose monolithic workflows into reusable
  `.github/workflows/_ci-*.yml` modules with standalone Python helpers under `tools/workflows/`, harden
  `GITHUB_TOKEN` rate-limit quota backoff in `auto-retry.yml`, and evaluate `pre-commit` GitHub Actions
  counterparts with `zizmor` hardening (`#595`, `#596`, `#750`, `#771`, `#820`, `#829`, `#831`, `#835`,
  `#837`).
- *(rust)* Remove the unused `ignore` crate dependency from `findfmt_rs/Cargo.toml` and regenerate
  `THIRD_PARTY_LICENSES.md` (`#595`, `#773`, `#840`).

## [1.4.3] - 2026-12-02

### Security

- *(packaging,docker)* Enforce air-gapped (`--no-index --offline`) and SHA-256 `--require-hashes` installation
  for wheels, `--no-build-isolation` source distributions, and locked dependencies across
  `tools/container_install_wheel.sh` and `tools/ci_packaging_smoke.sh` (backed by a synchronized
  `[dependency-groups].build` lock group in `pyproject.toml`), resolving OpenSSF Scorecard
  `PinnedDependenciesID` Code Scanning Alerts `#87`–`#91` (`#815`, `#823`).

### Changed

- *(docker)* Update `Dockerfile` to a digest-pinned multi-stage Debian Bookworm (`rust:1.94.1-slim-bookworm` +
  `uv` + `python:3.14-slim-bookworm`) build with `tools/container_install_wheel.sh`, compiling and verifying
  `findfmt._rust_ext` in the builder stage while excluding Rust, C, and `uv` toolchains from the unprivileged
  `appuser` runtime image (`#592`, `#593`, `#808`).
- *(tools)* Extend `tools/suppression_auditor.py` (`tools/rust_lexer.py`, `tools/rust_suppression_scanner.py`)
  to audit Rust `#[allow(...)]` and `#[expect(...)]` attributes, `tools/line_linter.py` to enforce line-length
  and file-size budgets on `.rs` sources, and `tools/smoke_wheel.py` (`--expect-rust`, `--pure-python`) to
  verify native `findfmt._rust_ext` vs. pure-Python fallback distributions (`#592`, `#594`, `#809`).
- *(ci)* Extract duplicated and multi-step embedded workflow shell blocks into standalone `shellcheck`- and
  `shfmt`-verified POSIX scripts under `tools/` (`build_localized_docs.sh`, `verify_release_tag.sh`,
  `verify_container_image.sh`, `ci_packaging_smoke.sh`, `ci_matrix_helpers.sh`, and `run_rust_fuzz_corpus.sh`)
  (`#807`, `#822`).
- *(config)* Standardize schema-aware canonical key and list sorting with unit-test enforcement across TOML,
  YAML, and JSON repository configs, and relocate `codecov.yml`, `.mergify.yml`, and `renovate.json` into
  `.github/` (`#742`, `#751`, `#817`, `#819`).

## [1.4.2] - 2026-11-30

### Features

- *(cli,a11y)* Route Rust-originated filesystem and classification errors through localized `gettext`
  diagnostics and terminal control-character sanitization, enforcing `NO_COLOR`, `FORCE_COLOR`, and
  `TERM=dumb` accessibility parity across both hybrid backends (#589, #735).

### Testing

- *(coverage)* Configure cross-platform unified `100%` Python (`pytest-cov`) and Rust (`cargo-llvm-cov`)
  coverage collection (`tools/rust_coverage.py`), isolated `unittests`/`rust` Codecov flag and Test Analytics
  uploads, and 12-component module sync (`tools/sync_codecov_components.py`) (#590, #756, #767, #769).

### Changed

- *(lint,rust)* Integrate `rustfmt` (`findfmt_rs/rustfmt.toml`), `clippy` (`all`, `pedantic`, `cargo`, and
  `cognitive_complexity` via `findfmt_rs/clippy.toml`), `rustc` lints, pinned `rust-toolchain.toml`,
  `cargo-deny`, `cargo-machete`, and `taplo` into `tools/verify_quality.py` and `.pre-commit-config.yaml`
  (#588, #591, #732, #736, #761, #774).
- *(pre-commit)* Reorganize `.pre-commit-config.yaml` into a standardized 9-stage pipeline adding official
  `vale-cli/vale` prose and commit-message linting, `.editorconfig` compliance, `pylint` duplicate-code
  detection (`R0801`), expanded `vulture`/`xenon`/`interrogate` static analysis across `tools/`, enforced hook
  ordering and inline rationales, and bidirectional `tools/quality_steps.py` parity checks (#587, #715, #724,
  `#716`–`#725`, #727, #728, #741, #748, #749, #753, #754, #755, #762, #766, #775).
- *(ci)* Trim `macos-latest` and `windows-latest` test matrices to supported Python extremes (`3.11` and
  `3.15`), add `Swatinem/rust-cache`, enable the Linux-only Draft PR fast path and CodeRabbit draft reviews,
  and consolidate `main` branch protection and `.mergify.yml` status checks behind a single `CI Gate` fan-in
  job (#729, #730, #731, #733, #734, #776).
- *(deps)* Update `globset` to `v0.4.22`, `cargo-fuzz` Cargo lockfile dependencies, GitHub Actions pins, and
  pre-commit hook revisions (`pyproject-fmt` `v2.31.3`, `uv-pre-commit` `0.13.10`, `djLint` `v1.54.2`, and
  `vale` `v3.29.0`) (#757, #758, #760, #764, #772).

## [1.4.1] - 2026-11-24

### Performance

- *(traversal)* Implement GIL-released `.gitignore`-aware directory walker in `findfmt_rs` (`find_files_rs`,
  `find_files`) supporting hierarchical `.gitignore`/`.git/info/exclude`/global excludes, linked worktrees,
  `-P`/`-I` globs, `--prune`, `-L`/`--filelimit`/`-x` boundaries, `-l` symlink cycle detection, natural
  version sorting, and lossless surrogate-escaped paths, delivering `3.6x`–`6.0x` end-to-end CLI speedups
  (#581, #582, #707, #709).
- *(classifier)* Port FIFO-safe header inspection, shebang parsing, `identify` tag lookup, and MIME type
  resolution (`classify_file_rs`, `classify_batch_rs`) to `findfmt_rs` (#583, #704).
- *(benchmark)* Extend `tools/benchmark.py` (`--backend python|rust|compare`) to compare native `findfmt_rs`
  vs. pure-Python fallback throughput, first-file latency, and memory usage (#586, #702).

### Security

- *(fuzz,policy)* Pin ClusterFuzzLite Rust toolchain and `maturin` build dependencies by SHA-256 digest in
  `.clusterfuzzlite/Dockerfile`, route standalone `extract_shebang()` through non-blocking `O_NONBLOCK` +
  `fstat` regular-file verification, and update `SECURITY.md` with coordinated disclosure timelines and hybrid
  Python-Rust threat-model controls (#710).

### Testing

- *(parity)* Add parameterized `tests/test_parity.py` suite proving 100% behavioral identity between
  `findfmt._rust_ext` and `src/findfmt/_fallback.py` across `.gitignore` rules, boundaries, symlink loops,
  sorting, Unicode case-folding, and error callbacks (#584, #581, #705, #709).
- *(fuzz)* Add `proptest` property suites (`findfmt_rs/tests/`), `cargo-fuzz` `libFuzzer` targets
  (`findfmt_rs/fuzz/`), and native PyO3 ClusterFuzzLite Atheris builds (#585, #706).

### Changed

- *(deps)* Update Rust crates (`globset` to `v0.4.21`, `ignore` to `v0.4.34`, `proptest` to `v1.12.0`), align
  `rust-version = "1.88"` MSRV and `let_chains` idioms, add Renovate `rust-dependencies` Cargo grouping, and
  refresh Python lock file and pre-commit hook pins (#671, #703, #708, #712).

## [1.4.0] - 2026-11-20

### Features

- *(core)* Add hybrid Python-Rust runtime dispatch gateway (`findfmt.core`, `findfmt._fallback`,
  `get_active_backend()`, `is_rust_backend_active()`, `is_rust_extension_loaded()`, and
  `FINDFMT_NO_EXTENSIONS=1` override) with automatic `ImportError` and `pyo3_runtime.PanicException` fallback
  (#578).

### Changed

- *(build)* Initialize the `findfmt_rs` PyO3 (`abi3-py311`, Rust 2024 edition) crate, PEP 484 `_rust_ext.pyi`
  type stub, `hatch-maturin-build` integration, and `HATCH_MATURIN_DISABLE=1` pure-Python wheel fallback
  (#577).
- *(license)* Audit MIT license parity across Python and Rust manifests, configure `cargo-deny`
  (`findfmt_rs/deny.toml`) and `cargo-about` (`findfmt_rs/about.toml`), and bundle `THIRD_PARTY_LICENSES.md`
  in wheels and source distributions (#579).
- *(docs)* Document hybrid Python-Rust developer setup, build commands, and the Architecture and Fallback FAQ
  across `CONTRIBUTING.md`, `AGENTS.md`, `README.md`, and localized Sphinx documentation (#580, #576).
- *(ci)* Enable `fail-fast` on OS matrices, guard `auto-retry.yml` against deterministic failures, and skip PR
  title linting and CodeRabbit status checks on Mergify merge-queue draft pull requests (#689, #692).

### Fixed

- *(deps)* Constrain `trove-classifiers>=2025.5.8.13` under `[build-system]` and `[tool.uv]` for
  `--resolution lowest` matrix runs and preserve Rich `13.8` help ANSI colors outside GitHub Actions (#700).

## [1.3.3] - 2026-11-18

### Changed

- *(ci)* Configure Release Drafter (`.github/release-drafter.yml`, `.github/workflows/release-drafter.yml`),
  Conventional Commit pull request title validation (`.github/workflows/pr-title.yml`), and superseded draft
  cleanup in `.github/workflows/release.yml` (#632).
- *(docs)* Configure Read the Docs multilingual pull request previews (`.readthedocs.yaml` across `en`, `es`,
  `fr`, `de`, and `ja`), automated preview link comments (`.github/workflows/docs-preview.yml`), and
  `check-readthedocs` schema validation in `.pre-commit-config.yaml` (#633).
- *(ci)* Update `.github/workflows/stale.yml` to warn after 30 days of inactivity and close after 7 days using
  the `status:stale` label while exempting milestones, assignees, security/pinned items, and draft pull
  requests (#634).
- *(ci)* Add zero-checkout contributor onboarding workflow (`.github/workflows/welcome.yml`) greeting
  first-time issue and pull request authors and celebrating first merged pull requests (#635, #627, #625).

## [1.3.2] - 2026-11-17

### Changed

- *(pre-commit)* Add `check-jsonschema` hooks (`check-github-workflows`,
  `check-github-workflows-require-timeout`, `check-dependabot`, `check-github-issue-forms`,
  `check-github-issue-config`, `check-codecov`, `check-renovate`, `check-mergify`) and enforce explicit
  `timeout-minutes` on every GitHub Actions workflow job (#470).
- *(pre-commit)* Enable `check-hooks-apply` and manual-stage `identity` built-in meta hooks in
  `.pre-commit-config.yaml` and remove the no-op `check-symlinks` hook (#471, #380).
- *(markdown)* Configure shared `.mdformat.toml` with `mdformat-frontmatter`, `mdformat-gfm`, and
  `mdformat-ruff` plugins across `pyproject.toml`, `.pre-commit-config.yaml`, and `tools/verify_quality.py`
  (#472).
- *(ci)* Integrate CodeRabbit AI pull request review configuration (`.coderabbit.yaml`) with path filters and
  subsystem-specific review instructions (#628).
- *(deps)* Configure Renovate (`renovate.json`) for grouped Python dependency and GitHub Action updates with
  SHA pinning, 7-day minimum release age, and `uv.lock` synchronization (#629, #671).
- *(ci)* Configure Mergify (`.mergify.yml`) for automated PR merge queue management (`squash` merge,
  `pre-commit.ci`, Codecov, CodeRabbit, and CI checks) and automated PR diff-size labeling (`size:S`,
  `size:M`, `size:L`, `size:XL`) (#630, #631, #626).
- *(ci)* Replace deprecated `actions/attest-build-provenance` with `actions/attest` (`v4.2.2`) in
  `.github/workflows/release.yml` (#671).
- *(deps)* Upgrade `typer` to `v0.29.0`, `ruff` to `v0.17.5`, `ty` to `v0.0.105`, and GitHub Actions workflow
  pins (#673, #674, #675, #676).

### Fixed

- *(docs)* Ignore unauthenticated GitHub `/stargazers` URL in Sphinx `linkcheck_ignore` (#665).

## [1.3.1] - 2026-11-15

### Features

- *(docs)* Replace top-left Sphinx sidebar branding with the high-resolution square icon
  (`docs/source/_static/icon.svg`, scaled up to `max-width: 240px`) while preserving the horizontal banner
  logo on the documentation index page (#302).
- *(docs)* Display representative country flag icons (`docs/source/_static/flags/*.svg` and emoji metadata in
  `html_context["languages"]`) alongside each language option in the Furo sidebar language switcher (#574).
- *(docs)* Enable expandable hierarchical heading navigation (`SIDEBAR_NAVIGATION_MAXDEPTH = 4` and
  `titles_only=False` via Furo's `get_navigation_tree`) in the Sphinx left sidebar with keyboard-accessible
  `role="switch"` toggles and document the architecture decision record in
  `docs/source/quality/sidebar_navigation.md` (#309, #379).

### Changed

- *(types)* Upgrade Astral `ty` static type checker from `v0.0.84` to `v0.0.104` across `pyproject.toml` and
  `.pre-commit-config.yaml` and enable `strict-equality-semantics` and `strict-generic-narrowing` (#292).
- *(readme)* Expand status, security, and governance badges in `README.md` and `docs/source/index.md` with
  GitGuardian, Dependabot, Semantic Versioning 2.0.0, and Pull Requests Welcome badges (#312).
- *(pre-commit)* Configure `yamlfix` formatting rules under `[tool.yamlfix]` in `pyproject.toml` (#313).
- *(lint)* Standardize the repository-wide line-length limit to 110 columns across `ruff`, `mdformat`,
  `yamllint`, `yamlfix`, `pymarkdown`, and `tools/line_linter.py` (separating per-line character thresholds
  from total file-line-count thresholds) (#314).

### Fixed

- *(ci)* Pass `GH_REPO` and `--repo` explicitly to `gh run rerun` in `.github/workflows/auto-retry.yml`
  (#648).

## [1.3.0] - 2026-11-15

### Features

- *(config)* Add a `FINDFMT_*` environment-variable configuration layer (`findfmt.cli.env_config`) between
  TOML configuration files and CLI flags (`CLI > FINDFMT_* > TOML > default`), supporting boolean, integer,
  path, string, choice, and comma/colon-separated list settings with validation errors naming the offending
  `FINDFMT_*` variable (#456).
- *(config)* Layer XDG user configuration (`~/.config/findfmt/config.toml`) with project configuration
  (`.findfmt.toml` or `pyproject.toml` `[tool.findfmt]`) discovered by walking up from the current working
  directory to the `.git`/`.hg`/`.svn` repository root, merging layers per key while treating `--config` /
  `FINDFMT_CONFIG` as an explicit single-file override (#455).
- *(config)* Provide a production-ready sample `examples/config.toml`, an annotated reference
  `examples/config.reference.toml` (`findfmt.data`), and a `--generate-config` / `--dump-default-config` CLI
  flag (`render_reference_config()`) that emits a self-documenting, schema-synchronized TOML configuration
  template (#310).
- *(config)* Annotate every `--show-config` entry with its effective provenance (`# (default)`, `# (<path>)`,
  `# (env: FINDFMT_<KEY>)`, `# (CLI)`) using `click.Context.get_parameter_source` and per-key configuration
  layer tracking (#458, #332).
- *(cli)* Improve configuration validation diagnostics (`findfmt.cli.config_schema`) to report all validation
  errors in a single pass, suggest close matches for unknown keys via `difflib.get_close_matches`, include
  `{value!r} ({type(value).__name__})` in type error messages, and reject duplicate alias and
  hyphen/underscore key collisions in the same configuration table (#340, #381).

### Deprecated

- *(config)* Deprecate legacy boolean format keys (`tree = true`, `json = true`, `xml = true`) in favour of
  `format = "tree" | "json" | "xml"`, emitting a `DeprecationWarning` when enabled and ignoring `false` values
  so they never clobber an explicit `format = "..."` setting (#457).

## [1.2.2] - 2026-11-13

### Features

- *(parsers)* Auto-detect NUL-delimited (`\0`) `--from-file` and `stdin` (`-`) input streams (`find -print0`,
  `fd -0`, `findfmt -0`) so filenames containing embedded newlines (`\n`) or carriage returns (`\r`) are
  preserved intact (#461).
- *(parsers)* Add `--allow-outside-root` / `--no-allow-outside-root` (`allow_outside_root` configuration key)
  to explicitly opt in to resolving `--from-file` paths outside the traversal root directory (#463).
- *(ci)* Add `.github/workflows/auto-retry.yml` (`workflow_run` watcher on `CI`) to automatically re-run
  failed or canceled CI jobs up to two times (`run_attempt < 3`) (#624).
- *(tools)* Add `tools/sync_cli_docs.py` and extend `tools/verify_release_version.py` to enforce bidirectional
  Source-of-Truth (`SoT`) parity across `options.py`, `config_schema.py`, `README.md`, `docs/source/`,
  `AGENTS.md`, `SECURITY.md`, `ACCESSIBILITY.md`, and `SUPPORT.md` (#623).

### Fixed

- *(parsers)* Strip ASCII `tree --charset=ascii` branch prefixes (`|--`, `` `-- ``, `|`) and ignore `tree`
  summary trailer lines (`N directories, M files`, `0 directories`) in `--from-file` tab/tree parser (#459).
- *(parsers)* Confine `--from-file` paths to the traversal root by default using lexical and canonical
  (`Path.resolve()`) boundary checks (`_is_within_root`), skipping out-of-root entries with a warning to
  `stderr` before opening or reading file contents (#463, #334, #386).
- *(parsers)* Use quote-aware boundary scanning (`_find_last_unquoted_arrow`) in `parse_symlink_target` to
  split on the last unquoted `' -> '` delimiter and strip only a single matching outer quote pair while
  preserving interior quotes and whitespace (#355, #348).

### Documentation

- *(readme)* Modernize, deduplicate, and categorize `README.md` status, quality, security, and metadata badges
  into 5 pure-Markdown thematic rows (#618).
- *(config)* Document all 62 canonical configuration keys from `src/findfmt/cli/config_schema.py` in
  `docs/source/guides/configuration.md` and synchronize top-level Markdown guides (#623, #636).

## [1.2.1] - 2026-11-11

### Features

- *(cli)* Dynamically generate `--help-all` output from Click command parameter introspection
  (`get_command(app)`), grouping options by `rich_help_panel` and formatting all option flags, negative
  toggles, and `Choice` values directly from the registered CLI schema (#365, #346).
- *(traversal)* Replace recursive directory traversal (`_traverse_subdirs`), `--prune` descendant scanning
  (`has_matching_descendants`), and `--du` size calculation (`calculate_accumulated_sizes`) with iterative
  explicit-stack implementations so deep directory trees never hit `RecursionError` (#372, #336).

### Performance

- *(cli)* Stream formatted output directly to interactive TTYs via `_StreamingPagerStream` until output
  exceeds the terminal height before engaging the pager, preserving already-emitted lines on `SIGINT` (#331).

### Changed

- *(cli)* Pass `click.Context` (`ctx.obj["argv"]`) explicitly to eager callbacks and help rendering instead of
  walking caller stack frames via `inspect.currentframe()`, and avoid mutating `typer.rich_utils` module-level
  attributes during `--help` capture (#342).
- *(models)* Validate `TraversalConfig` in `__post_init__` (rejecting negative `max_depth` and `file_limit`,
  conflicting `dirs_first`/`files_first`, and unknown `output_format` values) and normalize `include_tags` and
  `exclude_tags` into lowercase `frozenset[str]` sets (#342).

## [1.2.0] - 2026-11-10

### Fixed

- *(cli)* Derive value-taking options dynamically from the Click command in wrapper entry points
  (`findfilefmt` and `findshebang`) and handle attached short flags (`-tpython`, `-sbash`) so options such as
  `-o report.txt` or `-L 2` never misinterpret or truncate positional arguments (#319).
- *(cli)* Catch `FindFmtError` in `findfmt.cli.runner` to emit localized user-friendly error panels with exit
  code `2` unless `--verbose` is passed, and disable Typer pretty-exceptions tracebacks by default (#329).
- *(cli)* Validate numeric CLI options (`--max-depth` / `-L` and `--filelimit` with `min=0`) and clarify
  `--verbose` / `-V` help text (#366).
- *(i18n)* Defer `set_locale()` initialization until CLI entry (`FindfmtCommand.make_context` and wrapper
  entry points) so `import findfmt` leaves process `LC_ALL` / `LC_NUMERIC` unchanged, and fall back cleanly
  when a locale candidate cannot be applied (#451).
- *(parsers)* Read `--from-file` files and `stdin` as raw bytes (`sys.stdin.buffer`) and decode individual
  path lines via `os.fsdecode()` (`surrogateescape`) so non-UTF-8 POSIX filenames never raise
  `UnicodeDecodeError` (#460).

### Changed

- *(api)* Lazy-load `main`, `main_*`, and `_` from the `findfmt` package root and `Rich*Formatter` classes
  from `findfmt.formatters` via module `__getattr__` with `DeprecationWarning`, eliminating eager `typer` and
  `rich` imports on `import findfmt` (#452).
- *(cli)* Relocate CLI-only modules (`diagnostics`, `entrypoints`, `summary`, `terminal`) under `findfmt.cli`
  and retain lazy `DeprecationWarning` compatibility shims at `findfmt.*`, completing core library decoupling
  from CLI dependencies (#453, #324).
- *(release)* Centralize `_FALLBACK_VERSION` in `src/findfmt/__init__.py` and extend
  `tools/verify_release_version.py` (`--repo` and `--write`) to synchronize and validate fallback versions
  across `pyproject.toml` and `src/findfmt/` (#609).

## [1.1.5] - 2026-11-09

### Features

- *(i18n)* Complete the canonical German (`de`) localization catalog
  (`src/findfmt/locale/de/LC_MESSAGES/findfmt.po`, 147/147 messages) and localized Sphinx homepage
  (`docs/source/locale/de/LC_MESSAGES/index.po`), and enroll `de` in `COMPLETE_LOCALES` for pre-commit catalog
  completeness enforcement (#215).
- *(i18n)* Complete the canonical French (`fr`) localization catalog
  (`src/findfmt/locale/fr/LC_MESSAGES/findfmt.po`, 147/147 messages with non-breaking spaces before high
  punctuation and verified elisions) and localized Sphinx homepage
  (`docs/source/locale/fr/LC_MESSAGES/index.po`), and enroll `fr` in `COMPLETE_LOCALES` (#222).
- *(i18n)* Complete the canonical Japanese (`ja`) localization catalog
  (`src/findfmt/locale/ja/LC_MESSAGES/findfmt.po`, 147/147 messages with single-form pluralization and
  half-width/full-width CJK typography) and localized Sphinx homepage
  (`docs/source/locale/ja/LC_MESSAGES/index.po`), and enroll `ja` in `COMPLETE_LOCALES` (#228).

### Documentation

- *(docs)* Configure `.github/workflows/docs.yml` to build all localized Sphinx documentation subdirectories
  (`docs/_build/html/{en,es,fr,de,ja}/`) via `make -C docs html-all` and add a sidebar language switcher
  (`docs/source/_templates/sidebar/variant-selector.html`) (#233).

## [1.1.4] - 2026-11-08

### Features

- *(i18n)* Add `tools/i18n_translate.py` and `uv run python -m tools.i18n translate` for batch AI translation
  of GNU `gettext` `.po` message catalogs via OpenAI, Anthropic, Ollama, and deterministic mock backends with
  placeholder/markup validation and retry fallback (#306).
- *(i18n)* Add `tools/i18n_sync.py`, the `i18n-catalog-check` pre-commit hook, and
  `uv run python -m tools.i18n sync` to enforce POT/PO synchronization and 100% translation completeness
  across completed locales (`en`, `es`) and automate one-command extraction, update, AI translation,
  validation, and `.mo` compilation (#566).
- *(deps)* Add `tools/dep_matrix.py` and extend `tools/verify_quality.py` (`--smoke`, `--full`,
  `--resolution`, `--prerelease`, `--fork-strategy`) with a local `uv` dependency resolution matrix runner and
  3-stage failure diagnostic engine (#427).

### Documentation

- *(agents)* Add `AGENTS.md` developer and AI coding agent architecture guide, testing/linting standards, and
  350/500-line file decomposition policy (#556).
- *(deps)* Document local and CI dependency resolution matrix testing and lower-bound/pre-release remediation
  workflows in `CONTRIBUTING.md` (#430, #425).
- *(i18n)* Add `docs/source/guides/localization_platforms.md` evaluating managed SaaS localization platforms
  (POEditor, Crowdin, Localazy) versus local open-source CLI automation (#307, #308), and document the
  end-to-end AI translation runbook and locale onboarding steps (#564).

### Changed

- *(release)* Automatically close the matching GitHub milestone in `.github/workflows/release.yml` once a
  release is published (#546).
- *(ci)* Add `.github/workflows/dependency-matrix.yml` for nightly scheduled and `workflow_dispatch` execution
  of the 6-cell pruned `uv` dependency resolution matrix with step summaries, and raise test dependency lower
  bounds (`click>=8.2`, `pytest>=8.4`, `pytest-cov>=7`, `hatchling>=1.25`) for `--resolution lowest`
  compatibility (#429, #425).
- *(tools)* Add multi-Python local test runner support (`--all-pythons`, `--pythons`, `--list`) to
  `tools/verify_quality.py` reading supported interpreters (`3.11`–`3.15`) from `pyproject.toml`, and
  de-duplicate the `quality-gate` job in `.github/workflows/ci.yml` (#349, #385).

## [1.1.3] - 2026-11-08

### Documentation

- *(release)* Document GitHub milestone closure and `TODO.md` roadmap tracking in the maintainer release
  checklist in `CONTRIBUTING.md` (#545).

### Security

- *(ci)* Add `zizmor` static analysis pre-commit hook and `.github/workflows/zizmor.yml` SARIF code-scanning
  workflow for GitHub Actions, Dependabot, and pre-commit configurations, and harden workflows with
  `persist-credentials: false`, job-scoped permissions, and environment-bound template expressions (#468).

### Changed

- *(deps)* Pin `dependency-smoke-matrix` in `.github/workflows/ci.yml` to the minimum supported Python
  (`3.11`), add `typing-extensions>=4.4; python_version<'3.12'` to `[build-system].requires`, and make
  `Dependency Smoke Matrix` a required status check on `main` (#325).
- *(packaging)* Add `package-check` CI job (`Package Metadata & Wheel Contents`) running `uv build`,
  `twine check --strict`, and `check-wheel-contents --no-config` on every PR and in `release.yml`, and
  register it as a required status check on `main` (#475, #344).
- *(packaging)* Expand `packaging-smoke-test` in `.github/workflows/ci.yml` and `tools/smoke_wheel.py`
  (`--sdist`) to install and smoke-test source distributions (`dist/*.tar.gz`) on Linux across supported
  Python extremes (#358, #344).
- *(ci)* Align `ruff` (`0.17.3`) and shared lint tool versions across `.pre-commit-config.yaml` and `uv.lock`,
  implement drift enforcement and `--write` synchronization in `tools/sync_pre_commit_deps.py` wired into
  `tools/verify_quality.py`, standardize `codecov/codecov-action` comments, and move Sphinx `linkcheck` in
  `.github/workflows/docs.yml` to scheduled and manual dispatch runs (#360, #344).

## [1.1.2] - 2026-11-06

### Features

- *(i18n)* Expand Spanish (`es`) gettext message catalog to 100% coverage and localize documentation index
  (#221).
- *(i18n)* Add `tools/i18n_prompts.py` with domain context system prompt builder, CLI terminology glossary,
  `ngettext` multi-form pluralization prompt rules, and CLI flag preservation validator (#305).

### Bug Fixes

- *(traversal)* Resolve relative `root` paths in `traverse_directory` so `.gitignore` rules match relative
  roots and subdirectories (#322).
- *(traversal)* Align global and ancestor `.gitignore` discovery with Git: drop the `~/.gitignore` fallback,
  run `git -C <root> config --get core.excludesFile`, and stop ancestor `.gitignore` collection at the Git
  repository root (#323).
- *(api)* Add optional `root: Path | None = None` parameter to `find_global_gitignore_path` and
  `load_global_gitignore_spec` (#323).
- *(traversal)* Emit symbolic links by default with `FileInfo.path` preserved at the link location, populate
  `symlink_target` via `os.readlink`, and classify target content when `follow_symlinks` (`-l`) is active
  (#321).
- *(api)* Add optional keyword-only `follow_symlinks: bool = False` parameter to `classify_file` (#321).
- *(api)* Add optional keyword-only `entry` and `follow_symlinks` parameters to `check_device_boundary`
  (#337).

### Performance

- *(traversal)* Eliminate redundant per-file `os.stat`, `os.access`, and `Path.is_dir` syscalls across
  classification, pattern matching, and `-x` device boundary checks, and eliminate double classification of
  files under `--prune` (#337).

### Documentation

- *(deps)* Add Architecture Decision Record (`docs/source/quality/dependency_matrix.md`) evaluating matrix
  orchestration runners and defining the pruned 6-cell `uv` dependency resolution matrix and failure
  diagnostic pipeline (#426).

### Changed

- *(tests)* Eliminate all 53 `# pragma: no cover` annotations across `src/`, `tests/`, and `tools/`, remove
  the unreachable trailing `return 0` in `entrypoints.py`, add unit tests covering `terminal.py` height
  fallbacks, `__main__` execution (`findfmt.__main__` and `findfmt.cli.main`), `< 3.12` / `>= 3.12` `override`
  version gates, and POSIX `ImportError` (`pwd`, `grp`, `resource`) shims, and enforce zero
  `# pragma: no cover` usage in `test_api_stability.py` (#353).
- *(lint)* Add `tools/suppression_auditor.py`, `[tool.suppression-auditor]` configuration in `pyproject.toml`,
  and the `suppression-audit` pre-commit hook to audit and enforce justification for all inline linter and
  type-checker suppression directives across `src/`, `tests/`, and `tools/` (#540).
- *(tests)* Isolate `compile_locale_catalogs_for_tests` session fixture in `tests/conftest.py` to compile
  `.mo` catalogs into `tmp_path_factory` instead of `src/findfmt/locale/` and verify test dependency group
  sufficiency (#359).

## [1.1.1] - 2026-11-05

### Features

- *(api)* Add optional keyword-only `on_error: Callable[[OSError], None] | None = None` callback to
  `find_files`, `traverse_directory`, `collect_directory_entries`, `has_matching_descendants`, and
  `yield_matching_items` (#320).
- *(i18n)* Add `tools/validate_po_placeholders.py` and `--mask` / `--unmask` utilities to validate and protect
  Python format placeholders, CLI flags, Rich markup tags, and ANSI escapes during AI translation (#304).

### Bug Fixes

- *(traversal)* Report missing root paths and unreadable subdirectories to stderr
  (`findfmt: cannot open '<path>': <reason>`) and exit with status 1 while continuing to list accessible paths
  (#320).
- *(api)* Raise `TraversalError` on negative `max_depth` or `file_limit` and `ParserError` when `--from-file`
  cannot read the input file (#320).
- *(config)* Wrapper entry-point defaults (`findfiles`, `findfilefmt`, `findfilemime`, `findfmt0`,
  `findshebang`, `findsummary`) no longer override values configured in `.findfmt.toml` or `pyproject.toml`
  (#454).
- *(format)* Enforce consistent broken-pipe (`SIGPIPE` / `BrokenPipeError`) exit codes across Rich visual
  formatters and honor `--sort` and `--reverse` in `--tree`, `--format html`, and `--format xml` (#341, #384).
- *(format)* Encode `--cp437` (`-S`) and `--table-style cp437` box-drawing glyphs as CP437 bytes (`0xB3`,
  `0xC4`, `0xC3`, `0xC0`, etc.) instead of Latin-1 code points that rendered as mojibake (#343, #384).
- *(format)* XML output keeps the `mtime` and `ctime` attributes for files whose timestamp is the Unix epoch
  (`0.0`) instead of dropping them (#513).

### Documentation

- *(cli)* Document the formal CLI exit-code contract (`0`, `1`, `2`, `130`, `141`) in the README, CLI
  reference, and `--help-all` with an exhaustive test matrix (#369, #347).
- *(i18n)* Add the comparative benchmark and evaluation guide for open-source Python gettext AI translators
  (`gettext-translator`, `pytlai`, `auto-gettext-translator`, and LiteLLM/Ollama) (#303).

### Changed

- *(api)* `findfmt.cli.trap_cli_signals` is annotated as returning `Generator[None]` instead of
  `Iterator[None]`, which ty deprecates for `@contextmanager`. Runtime behavior is unchanged (#513).
- *(traversal)* Remove unused internal `_load_active_specs` helper and test-only engine aliases while
  preserving `findfmt.traversal.__all__` (#351).

## [1.1.0] - 2026-10-24

findfmt 1.1.0 requires Python 3.11 or newer; Python 3.10 users should pin `findfmt<1.1`. Upgrading from 1.0.x?
See [Upgrading to 1.1](https://bdperkin.github.io/findfmt/guides/upgrading.html) for what changes and what to
do.

### Breaking Changes

- *(build)* Dropped support for Python 3.10 (EOL 2026-10-01); the minimum supported version is now Python
  3.11. Removed the `tomli` dependency and the 3.10 compatibility shims (#441).
- *(api)* `SortKey` and `OutputFormat` are now `enum.StrEnum` subclasses, so `str()`, `format()`, and
  f-strings render a member's value (`"size"`) instead of `"SortKey.SIZE"`. Equality with strings, hashing,
  JSON output, CLI help, and configuration handling are unchanged (#441).
- *(format)* Human-readable sizes use IEC binary unit labels: CLI `-h` output changes from `1.5 K` to
  `1.5 KiB`, and `findfmt.sizes.format_size()` from `1.5 KB` to `1.5 KiB`. Values are unchanged (#352).
- *(cli)* Wrapper commands (`findfiles`, `findfilefmt`, `findfilemime`, `findfmt0`, `findshebang`,
  `findsummary`) exit with status 1 instead of 0 when they stop with an error that carries a message (#373).

### Features

- *(cli)* Add `--exit-status` to exit with status 1 when no files match (#367).

### Bug Fixes

- *(traversal)* Preserve significant leading whitespace and escaped trailing whitespace in `.gitignore`
  patterns, matching git (#354).
- *(parsers)* Sort `--from-file` entries by status-change time for `--sort ctime` instead of modification time
  (#462).
- *(format)* `-f ipynb` notebooks run: the manifest cell loads its data with `json.loads` (#330).
- *(packaging)* Correct the "A.gitignore-aware" typo in the PyPI summary (#443).
- *(cli)* On Windows with Python 3.11–3.14, piped or redirected output no longer fails with
  `UnicodeEncodeError` when it contains characters the ANSI code page (such as cp1252) cannot encode, such as
  the `--help` panel borders or non-Latin file names. findfmt writes UTF-8, as Python 3.15 does by default,
  unless `PYTHONIOENCODING` or `PYTHONUTF8=0` is set (#496).
- *(benchmark)* `tools/benchmark.py --keep-temp` keeps the generated tree instead of deleting it (#489).

### Documentation

- *(guides)* Add the "Upgrading to 1.1" guide (#499), state the supported Python range in the README,
  installation guide, and quickstart, and complete the README CLI options table (#494).
- *(cli)* Correct symlink flag references in the configuration guide, CLI reference, and security policy
  (#364), and list `--csv-safe` in `--help-all` (#494).
- *(i18n)* Regenerate the documentation translation catalogs, drop obsolete entries on update, and guard
  catalogs against missing pages (#469).
- *(quality)* Document the Python version support lifecycle procedure (#442), and use `--show-diff-on-failure`
  in every documented `pre-commit run --all-files` (#476).
- *(api)* Document the public API stability policy, and pin the public API in a snapshot test so changes are
  caught in review (#493).
- *(cli)* Correct the exit-code tables in `--help-all` and the CLI reference: no matches exits 0 unless
  `--exit-status` is given (#493).

### CI/CD & Packaging

- *(ci)* Python 3.15 is the supported maximum and now gates every merge on Linux, macOS, and Windows; the
  quality gate, documentation build, release, and wheel smoke test run on 3.15. A non-gating `3.16-dev` job
  gives early warning for the next release (#335, #440).
- *(docker)* The container image now runs Python 3.14 (was 3.13), still on Debian bookworm (#440).
- *(docker)* The container image installs the release wheel (the same one published to PyPI), so
  `findfmt --version` reports the release version instead of `1.0.2.dev0`. Dependencies are installed from
  `uv.lock`, and the image no longer ships `uv`. Releases verify the image's version before pushing it and
  publish an SBOM, build provenance, and a signed attestation. A new CI job builds and tests the image on
  every pull request. To build it locally, run `uv build --wheel` first (#328).
- *(release)* The release workflow always builds the requested tag (also when re-run via `workflow_dispatch`),
  refuses anything but a `vMAJOR.MINOR.PATCH` tag, verifies that the built wheel and sdist carry the tag's
  version before publishing, no longer skips duplicate production PyPI uploads, and tags dispatched container
  images with the release version instead of only `latest` (#327).
- *(release)* GitHub Release notes now come from the version's CHANGELOG section instead of generated commit
  summaries, and the release fails before building anything if that section is missing (#498).
- *(ci)* Run `uv sync --locked` everywhere (#356), fetch full history for version-sensitive jobs (#357), add a
  dependency-resolution smoke matrix to pull requests (#428), make the test suite hermetic against the
  developer's global git config (#326), and guard the supported Python range with policy tests (#442).
- *(ci)* The packaging smoke test installs the built wheel on the minimum and maximum supported Python (3.11
  and 3.15) on Linux, macOS, and Windows, runs `tools/smoke_wheel.py` against it, and checks that `pip`
  refuses to install it on Python 3.10. End-to-end tests cover every behavior change since 1.0 (#496).
- *(packaging)* The wheel no longer ships the `*.po`/`*.pot` catalog sources (only the compiled `*.mo`
  catalogs, which are all it reads), and the sdist no longer picks up `*.mo` files built under `docs/` (#495).

### Security

- *(deps)* Update dev-only dependencies to resolve security advisories: `virtualenv` 21.14.13
  (`GHSA-cx6f-vjhg-g3cc`), `setuptools` 84.2.1 (`GHSA-xmj3-9gf7-h52w`), and `filelock` 4.2.4
  (`GHSA-v4x8-3wr5-3wq8`, `GHSA-9vhv-jxww-xfm5`, `GHSA-567q-5qvw-pf92`, `GHSA-2g95-wg33-c5x2`,
  `GHSA-jqc4-5cvw-7w85`, `GHSA-crv4-6mhj-j5jh`). The `filelock` fixes require Python 3.11+ (#441).
- *(release)* The `pypi` and `testpypi` deployment environments only admit `v*.*.*` tags, and the release
  workflow fails unless it runs on the requested tag, so a branch can't mint a PyPI publishing token (#495).

## [1.0.2] - 2026-10-21

### Security

- *(security)* Complete Security Hardening Epic covering terminal sanitization, ReDoS prevention, filesystem
  FIFO safety, and threat model documentation (#338, #422).
- *(classifier)* Prevent infinite hang during file type classification when regular files are swapped for
  FIFOs/named pipes (#363, #404).
- *(format)* Mask Unicode bidirectional control/override characters (`U+202A`–`U+202E`, `U+2066`–`U+2069`) in
  TTY mode to prevent Trojan Source visual spoofing (#362, #403).
- *(format)* Eliminate quadratic ReDoS vulnerability in C1-OSC terminal escape regex by strictly bounding
  inner characters to linear-time evaluation (#361, #402).
- *(format)* Neutralize spreadsheet formula injection by prefixing formula trigger characters (`=`, `+`, `-`,
  `@`, `\t`, `\r`) with single quotes via `--csv-safe` flag (#339, #411, #412).
- *(format)* Escape raw HTML metacharacters (`<`, `>`, `&`) in Markdown output table and list formatters
  (#333, #410).

### Features

- *(cli)* Ensure atomic file output for `-o`/`--output` flag using staging temporary files and atomic
  filesystem replacement (#368, #413, #414).
- *(i18n)* Add canonical gettext translation catalogs and Sphinx-intl localized documentation support for
  English (`en`) (#214, #421).

### Bug Fixes

- *(format)* Audit and enforce cell-width alignment for CJK double-width characters and emoji across table and
  tree formatters (#230, #420).

### CI/CD & Dependencies

- *(ci)* Configure Dependabot groups for `codeql-action` and package ecosystems (#415, #416).
- *(deps)* Bump `virtualenv` from 21.14.5 to 21.14.12 addressing GHSA-vxj4-q4g9-crj7.
- *(deps)* Bump `astral-sh/setup-uv` from 5.4.2 to 10.3.0 (#419).
- *(deps)* Bump actions group across GitHub Actions workflows (#418).
- *(deps)* Bump codeql-action group (#417).
- *(deps)* Bump `codecov/codecov-action` from 5.5.5 to 7.1.1 (#405).

## [1.0.1] - 2026-10-20

### Features

- *(i18n)* Localize file sizes, numeric separators, and timestamps per regional locale standards (#231, #397).

### Bug Fixes

- *(format)* Handle non-UTF-8 filenames with `surrogateescape` error handling and binary stdout dispatch
  across all output serializers and formatting modes (#315, #387, #388, #389).
- *(cli)* Preserve raw control characters under `-0` and piped text output to avoid truncating filenames
  containing newlines or tabs, while retaining sanitization on interactive terminals (#316, #390).
- *(i18n)* Emit `Content-Type: text/plain; charset=UTF-8` header in pure-Python MO compiler so wheels built
  without GNU `msgfmt` decode non-ASCII translations properly (#317, #391).
- *(traversal)* Guard symlink traversal against `OSError` and cyclic link loops across platforms, preventing
  recursive prune loops and Windows loop `RuntimeError` (#318, #393, #394).
- *(traversal)* Prevent crash in `--sort version` when handling non-ASCII numeric Unicode characters such as
  superscript digits (#370, #395).
- *(traversal)* Eliminate `os.scandir` iterator handle leaks on early traversal termination and enforce
  `ResourceWarning` error tracking in tests (#371, #396).
- *(test)* Support platforms without native POSIX `nl_langinfo` constants in localized timestamp tests (#398).

### Testing

- *(i18n)* Automated verification suite for complex multi-tier gettext pluralization rules covering English,
  German, French, Spanish, Russian, Polish, and Arabic (#232, #399).

### Documentation

- *(roadmap)* Realign internationalization roadmap across open 1.0.Z release milestones (#392).

## [1.0.0] - 2026-10-19

### Overview & Stability Commitment

This release represents the first major production-ready release of **findfmt** (v1.0.0 GA). Starting with
v1.0.0, `findfmt` strictly adheres to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). All
public Python APIs exported from the top-level `findfmt` package (`find_files`, `FileInfo`, `TraversalConfig`,
`get_formatter`, `classify_file`, `OutputFormat`, `FindFmtError`), as well as all CLI command options,
configuration schemas, environment variables, and exit codes, are guaranteed backwards-compatible across
future 1.x releases.

### Flagship Highlights

- **Intelligent Content Classification**: File classification powered by `identify` and shebang heuristics,
  reliably detecting script interpreters and MIME types even in the absence of file extensions.
- **Hierarchical Traversal Engine**: High-performance, `.gitignore`-aware directory walker with early subtree
  pruning, maintaining constant $O(1)$ streaming memory across massive repositories.
- **Multi-Format Serialization Suite**: Built-in support for 14 serialization formats (`text`, `json`,
  `jsonl`, `yaml`, `ipynb`, `csv`, `csv-table`, `tsv`, `markdown`, `rst`, `table`, `tree`, `xml`, `html`) with
  Rich terminal styling, customizable borders, and OSC 8 terminal hyperlinks.
- **Hierarchical Configuration System**: Cascading configuration resolution supporting CLI arguments,
  environment variables, user configuration files (`~/.config/findfmt/config.toml` or Windows `%APPDATA%`),
  and `pyproject.toml` (`[tool.findfmt]`).
- **Terminal Security & Signal Resilience**: Automatic ANSI escape sequence stripping and control-character
  masking for untrusted filenames by default, paired with graceful Unix signal handling (`SIGPIPE`, `SIGINT`).
- **Internationalization & Localization**: Native `gettext` runtime architecture (`findfmt.i18n`) supporting
  localized console messages, help descriptions, and locale-aware number/date formatting.

### Added

- *(config)* Hierarchical configuration file support with `--config`, `--no-config`, `--show-config`,
  `FINDFMT_CONFIG` environment variable, XDG and Windows AppData discovery, and `pyproject.toml`
  `[tool.findfmt]` table integration (#281, #285).
- *(perf)* Official v1.0.0 traversal throughput and memory baselines establishing canonical performance
  benchmarks across flat (10k), deep (20-level hierarchy), and monorepo topologies (#284, #290).
- *(api)* Public module boundary audit, explicit `__all__` across all 49 submodules under `findfmt`, and
  top-level package exports for seamless library integration (#277, #288).
- *(format)* Full multi-format serialization suite supporting 14 output targets with intro/outro templating
  and OSC 8 terminal hyperlinks (#172, #173, #174).

### Changed

- *(security)* Enforce automatic ANSI escape sequence stripping and control-character masking for untrusted
  filenames by default across all formatters, Rich tables, tree views, Markdown, and XML serializers, with
  `--literal`/`-N` for raw output (#283, #287).
- *(signals)* Robust Unix signal handling (`SIGPIPE`, `SIGINT`) across CLI runner, entrypoints, and pager
  dispatch, terminating gracefully with zero Python tracebacks when piped to `head`, `sed`, or closed
  downstream processes (#282, #286).
- *(deps)* Updated pre-commit hooks and pinned stable dependencies (`uv-pre-commit 0.13.1`,
  `ruff-pre-commit v0.17.1`, `pymarkdown v0.9.41`, `pyroma 5.0.1`, `ty-pre-commit v0.0.84`) (#291).

### Fixed

- *(audit)* Comprehensive cross-platform edge cases, broken symlink resilience, cyclic symlink loop detection,
  and Windows drive path normalization in `build_file_uri` (#280, #289).

### Documentation

- *(sphinx)* Documentation, discoverability, quickstart guides, CLI reference synchronization, and manual
  pages polish for v1.0.0 release (#278, #293).

### Packaging & Security

- *(packaging)* Comprehensive packaging, distribution, and supply chain security verification for v1.0.0,
  including OIDC Trusted Publishing, global MO catalog compilation in wheels and source distributions, and
  release quality gate automation (#279, #294).

## [0.9.0] - 2026-10-15

### Bug Fixes

- *(i18n)* Sanitize absolute paths in message catalogs and enforce relative paths (#196)

### Documentation

- *(i18n)* Add comprehensive localization plan guide and language epic prompt (#271)
- *(community)* Update root governance, security, contributing, and changelog documents (#272)
- *(sphinx)* Audit and expand user guides, CLI reference, and man page (#273)
- Complete repository documentation audit and synchronization (#40) (#274)

## [0.8.0] - 2026-10-15

### Features

- *(i18n)* Implement core `gettext` runtime engine and message wrapping (#59) (#191)
- *(i18n)* Implement message catalog extraction, Hatchling MO compilation build hook, and Sphinx-intl (#60)
  (#192)
- *(i18n)* Implement locale-aware date/number formatting, pluralization, and multi-locale support (#36) (#193)

## [0.7.0] - 2026-10-14

### Documentation

- *(sphinx)* Implement and verify Web & Digital formats (`html`, `dirhtml`, `singlehtml`, `epub`) (#31) (#185)
- *(sphinx)* Implement and verify Print & Offline formats (`latexpdf`, `text`, `man`, `texinfo`) (#32) (#186)
- *(sphinx)* Implement and verify Help System formats (`htmlhelp`, `qthelp`, `devhelp`) (#33) (#187)
- *(sphinx)* Implement and verify Data & Serialization formats (`json`, `pickle`, `xml`, `pseudoxml`) (#34)
  (#188)
- *(sphinx)* Implement and verify Localization & Quality Control builders (#35) (#189)

## [0.6.0] - 2026-10-14

### Performance

- *(benchmark)* Create automated benchmark harness (`tools/benchmark.py`) tracking throughput and memory (#61)
  (#176)
- *(engine)* Optimize filesystem traversal, eliminate redundant `resolve()` calls, and single-buffer content
  reads (#62) (#182)
- *(engine)* Analyze traversal and classification performance bottlenecks and implement optimizations (#38)
  (#183)

### Dependencies

- Bump `actions/download-artifact` from 4.3.0 to 8.0.2 (#177)
- Bump `ossf/scorecard-action` from 2.4.1 to 2.5.0 (#178)
- Bump `actions/labeler` from 5.0.0 to 7.0.0 (#179)
- Bump `softprops/action-gh-release` from 2.6.2 to 3.0.3 (#180)
- Bump `github/codeql-action/upload-sarif` from 4.38.2 to 4.38.3 (#181)

## [0.5.1] - 2026-10-14

### Features

- *(format)* Implement XML and HTML document serializers with intro/outro templating (#57) (#172)
- *(cli)* Implement OSC 8 clickable terminal hyperlinks with schema and authority overrides (#58) (#173)
- *(cli)* Implement JSON document serialization shortcut flag (-J, --json) (#23) (#174)

## [0.5.0] - 2026-10-14

### Features

- *(metadata)* Implement permissions, ownership, and system identifiers (#54) (#167)
- *(metadata)* Implement file size formatting and disk usage accumulation (#55) (#168)
- *(metadata)* Implement timestamps, classification indicators, and quoting (#56) (#169)
- *(cli)* Complete extended file metadata and display options (#20) (#170)

## [0.4.1] - 2026-10-13

### Features

- *(cli)* Implement input options (`--from-file`, tab-indented parsing, symlink processing) (#24) (#164)
- *(traversal)* Add `-a`/`--all` alias and comprehensive traversal integration tests (#19) (#165)
- *(traversal)* Implement ignore engine extensions and file output redirection (#53) (#162)
- *(traversal)* Implement Unix-inspired sorting options (#21) (#163)

### Refactoring

- *(cli)* Modularize flat CLI modules into dedicated `cli` package (#159)
- *(traversal)* Modularize flat traversal modules into dedicated `traversal` package (#161)

## [0.4.0] - 2026-10-12

### Features

- *(cli)* Add interactive pager for `--help`, `--help-all`, and tall TTY diagnostic outputs (#149)
- *(cli)* Add relative path prefix option to preserve target path in listings (#145) (#154)
- *(traversal)* Expand `.gitignore` and `.git/info/exclude` discovery across ancestor hierarchy and nested
  subtrees (#146) (#155)
- *(traversal)* Implement traversal boundaries, depth limits, and pruning (#156)
- *(traversal)* Implement wildcard and glob pattern matching (-P, -I, --ignore-case, --match-dirs) (#157)

### Bug Fixes

- *(cli)* Preserve ANSI colorization when paging `--help` output (#151) (#152)

### Documentation

- *(security)* Document constrained PyPI and TestPyPI environment scoping (#148)

### Dependencies

- *(deps)* Update pre-commit hooks (#153)

## [0.3.0] - 2026-10-09

### Features

- *(format)* Implement structured data serializers (`json`, `jsonl`, `yaml`, `ipynb`) (#122)
- *(format)* Implement tabular, delimited, and markup serializers (`csv`, `tsv`, `md`, `rst`) (#123)
- *(format)* Implement Rich visual formatters (tables, border styles, tree view) (#49)
- *(cli)* Implement interactive terminal pager integration and TTY/NO_COLOR handling (#50)
- *(cli)* Implement graphics, indentation, and colorization options (-i, -A, -S, -n, -C) (#22)
- *(format)* Complete multi-format output suite with `csv-table` and `ndjson` (#142)

### Bug Fixes

- *(traversal)* Handle `re.error` when compiling invalid gitignore patterns (#138)

## [0.2.0] - 2026-10-07

### Features

- *(cli)* Map multiple CLI entry points to thin Typer context wrappers (#106)
- *(cli)* Investigate and implement miscellaneous options (toggling, usage, version, --) (#108)
- *(packaging)* Document Python 3.6-3.15 compatibility matrix and add classifiers (#115)
- *(tools)* Add file line length enforcement tool (tools/) (#118)

### Bug Fixes

- *(tools)* Enforce file line counts in line linter and modularize CLI (#125)
- *(clusterfuzzlite)* Pin dependencies by hash to resolve OpenSSF Scorecard alert #79 (#127)

### CI/CD

- *(docs)* Integrate Vale prose linter for Markdown documentation (#117)
- *(clusterfuzzlite)* Restrict fuzzing workflow to merges on main, scheduled runs, and manual dispatch (#129)
- *(vale)* Pin Vale binary version to 3.20.0 and provide GITHUB_TOKEN (#131)
- *(vale)* Scope .vale.ini with negative glob to exclude internal directories (#133)
- *(vale)* Resolve flaky Vale workflow with style caching, trigger scoping, and alert limits (#135)

### Refactor

- *(cli)* Migrate CLI parser from `argparse` to `Typer` with automated `docgen` (#105)

### Testing

- *(cli)* Normalize path separators in wrapper tests for Windows compatibility (#107)
- *(fuzz)* Integrate ClusterFuzzLite continuous fuzzing and Atheris targets (#116)

## [0.1.1] - 2026-10-07

### CI/CD

- *(testing)* Configure Codecov Test Analytics for test telemetry (#80)
- *(pre-commit)* Switch mdformat repo URL from redirected executablebooks/mdformat to canonical
  hukkin/mdformat (#90)
- *(pre-commit)* Add markdown-heading-numbering hook from jsh9/markdown-heading-numbering (#92)
- *(pre-commit)* Add pymarkdown linter hook and configuration from jackdewinter/pymarkdown (#94)
- *(coverage)* Configure Codecov individual components and comment layout (#97)
- *(deployments)* Configure GitHub Environments for deployments tracking (#99)
- *(scorecard)* Enforce least-privilege token permissions across workflows (#100)
- *(scorecard)* Pin GitHub Actions to commit SHAs and container images to digests (#101)
- *(release)* Confirm and validate automated changelog generation with git-cliff (#102)

### Documentation

- *(packaging)* Use absolute raw GitHub URLs for logo and links in README (#95)
- *(badges)* Use canonical Shields.io syntax for PyPI, Python, and Wheel badges (#96)
- *(scorecard)* Address OpenSSF Best Practices Program badge and Scorecard posture (#98)

### Dependencies

- *(deps)* Bump actions/checkout from 4 to 7 (#42)
- *(deps)* Bump docker/metadata-action from 5 to 6 (#43)
- *(deps)* Bump docker/login-action from 3 to 4 (#44)
- *(deps)* Bump github/codeql-action from 3 to 4 (#45)
- *(deps)* Bump codecov/codecov-action from 5 to 7 (#47)

## [0.1.0] - 2026-10-07

### Features

- Initial release and architecture scaffolding for findfmt
- *(community)* Expand and refine GitHub issue and PR templates (closes #8) (#72)
- *(assets)* Create asset generation tool and social preview card suite (closes #7) (#73)
- *(community)* Automate label taxonomy and PR labeler workflow (closes #13) (#74)

### Bug Fixes

- Refactor classifier and cli helpers to reduce complexity and ensure cross-python compatibility
- Support cross-platform path handling and windows executable resolution

### CI/CD

- *(pre-commit)* Consolidate .pre-commit-ci.yaml into .pre-commit-config.yaml (#65)
- *(pre-commit)* Migrate local workspace hooks to upstream repositories (#66)
- *(pre-commit)* Audit and configure comprehensive advanced pre-commit hooks (#67)
- Configure Codecov targets and GitGuardian secret scanning (#69)
- Evaluate and integrate workflows across core categories (closes #12) (#75)
- Fix pre-commit.ci pyroma environment and sphinx epub favicon warning (#76)
- *(release)* Clean attestations between TestPyPI and PyPI publishing (#78)

### Documentation

- *(a11y)* Add ACCESSIBILITY.md and document accessibility commitments (#68)
- *(readme)* Add comprehensive structured badge grids to README and docs (#70)
- Cross-link documentation site and GitHub repository (closes #6) (#71)

### Testing

- Add posix execution unit test for cross-platform coverage parity

### Security

- *(audit)* Document threat model audit and harden filesystem inspection (#77)

### Dependencies

- *(deps)* Update GitHub Actions workflow versions

<!-- generated by git-cliff -->

[0.1.0]: https://github.com/bdperkin/findfmt/releases/tag/v0.1.0
[0.1.1]: https://github.com/bdperkin/findfmt/compare/v0.1.0...v0.1.1
[0.2.0]: https://github.com/bdperkin/findfmt/compare/v0.1.1...v0.2.0
[0.3.0]: https://github.com/bdperkin/findfmt/compare/v0.2.0...v0.3.0
[0.4.0]: https://github.com/bdperkin/findfmt/compare/v0.3.0...v0.4.0
[0.4.1]: https://github.com/bdperkin/findfmt/compare/v0.4.0...v0.4.1
[0.5.0]: https://github.com/bdperkin/findfmt/compare/v0.4.1...v0.5.0
[0.5.1]: https://github.com/bdperkin/findfmt/compare/v0.5.0...v0.5.1
[0.6.0]: https://github.com/bdperkin/findfmt/compare/v0.5.1...v0.6.0
[0.7.0]: https://github.com/bdperkin/findfmt/compare/v0.6.0...v0.7.0
[0.8.0]: https://github.com/bdperkin/findfmt/compare/v0.7.0...v0.8.0
[0.9.0]: https://github.com/bdperkin/findfmt/compare/v0.8.0...v0.9.0
[1.0.0]: https://github.com/bdperkin/findfmt/compare/v0.9.0...v1.0.0
[1.0.1]: https://github.com/bdperkin/findfmt/compare/v1.0.0...v1.0.1
[1.0.2]: https://github.com/bdperkin/findfmt/compare/v1.0.1...v1.0.2
[1.1.0]: https://github.com/bdperkin/findfmt/compare/v1.0.2...v1.1.0
[1.1.1]: https://github.com/bdperkin/findfmt/compare/v1.1.0...v1.1.1
[1.1.2]: https://github.com/bdperkin/findfmt/compare/v1.1.1...v1.1.2
[1.1.3]: https://github.com/bdperkin/findfmt/compare/v1.1.2...v1.1.3
[1.1.4]: https://github.com/bdperkin/findfmt/compare/v1.1.3...v1.1.4
[1.1.5]: https://github.com/bdperkin/findfmt/compare/v1.1.4...v1.1.5
[1.2.0]: https://github.com/bdperkin/findfmt/compare/v1.1.5...v1.2.0
[1.2.1]: https://github.com/bdperkin/findfmt/compare/v1.2.0...v1.2.1
[1.2.2]: https://github.com/bdperkin/findfmt/compare/v1.2.1...v1.2.2
[1.3.0]: https://github.com/bdperkin/findfmt/compare/v1.2.2...v1.3.0
[1.3.1]: https://github.com/bdperkin/findfmt/compare/v1.3.0...v1.3.1
[1.3.2]: https://github.com/bdperkin/findfmt/compare/v1.3.1...v1.3.2
[1.3.3]: https://github.com/bdperkin/findfmt/compare/v1.3.2...v1.3.3
[1.4.0]: https://github.com/bdperkin/findfmt/compare/v1.3.3...v1.4.0
[1.4.1]: https://github.com/bdperkin/findfmt/compare/v1.4.0...v1.4.1
[1.4.2]: https://github.com/bdperkin/findfmt/compare/v1.4.1...v1.4.2
[1.4.3]: https://github.com/bdperkin/findfmt/compare/v1.4.2...v1.4.3
[1.4.4]: https://github.com/bdperkin/findfmt/compare/v1.4.3...v1.4.4
[1.5.0]: https://github.com/bdperkin/findfmt/compare/v1.4.4...v1.5.0
[1.5.1]: https://github.com/bdperkin/findfmt/compare/v1.5.0...v1.5.1
[1.5.2]: https://github.com/bdperkin/findfmt/compare/v1.5.1...v1.5.2
[1.5.3]: https://github.com/bdperkin/findfmt/compare/v1.5.2...v1.5.3
[1.5.4]: https://github.com/bdperkin/findfmt/compare/v1.5.3...v1.5.4
[1.5.5]: https://github.com/bdperkin/findfmt/compare/v1.5.4...v1.5.5
[1.5.6]: https://github.com/bdperkin/findfmt/compare/v1.5.5...v1.5.6
[1.6.0]: https://github.com/bdperkin/findfmt/compare/v1.5.6...v1.6.0
[1.6.1]: https://github.com/bdperkin/findfmt/compare/v1.6.0...v1.6.1
[1.6.2]: https://github.com/bdperkin/findfmt/compare/v1.6.1...v1.6.2
[1.7.0]: https://github.com/bdperkin/findfmt/compare/v1.6.2...v1.7.0
[unreleased]: https://github.com/bdperkin/findfmt/compare/v1.7.0...HEAD
