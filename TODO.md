<!-- vale off -->

# Project TODO & Implementation Roadmap

> **Repository:** [bdperkin/findfmt](https://github.com/bdperkin/findfmt) **Generated:** 2026-10-22
> **Tracking:** 313 Closed Issues | 99 Actionable Open Tasks | 28 Active Umbrella Epics **Last audit:**
> 2026-10-21 (full open-issue triage: closures, corrections, decomposition, epic and milestone re-balancing);
> 2026-10-22 (triaged `#468`-`#476` and added milestone v1.2.2); 2026-10-24 (renumbered milestones for the
> 1.1.0 release); 2026-10-24 (released v1.1.0 and closed its milestone); 2026-10-26 (closed `#351`, `#454`,
> `#341`, `#369`, `#347`, `#304`, `#320`); 2026-11-05 (closed `#303`, `#343`, `#384`, `#322`, `#323`, `#221`,
> `#345`, `#321`, `#337`, and `#426`; released v1.1.1 and closed its milestone); 2026-11-08 (closed `#305`,
> `#353`, `#540`, `#359`, `#545`, `#325`, `#468`, `#475`, `#358`, `#360`, `#344`, `#546`, `#306`, `#556`,
> `#427`, `#429`, `#430`, `#425`, `#307`, `#308`, `#564`, `#566`, `#349`, and epic `#385`; released v1.1.2,
> v1.1.3, and v1.1.4 and closed their milestones); 2026-11-09 (closed `#215`, `#222`, `#228`, and `#233`;
> added `#574`; released v1.1.5 and closed its milestone; added hybrid Python-Rust epics `#576`, `#581`,
> `#587`, `#592`, `#595` and issues `#577`-`#598`; triaged backlog for v1.2.0: closed `#311` and `#474` as not
> planned, moved `#366` to v1.2.0, upgraded `#329` to High/S, realigned milestones v1.4.0-v1.8.1 so hybrid
> Python-Rust lands in v1.4.0-v1.4.4, and closed `#329`, `#460`, `#366`, `#452`, `#319`, `#451`, `#453`,
> `#324`, and `#609`; 2026-11-10 released v1.2.0 and closed its milestone; 2026-11-11 closed `#372`, epic
> `#336`, `#331`, `#342`, `#365`, epic `#346`, and `#618`, and released v1.2.1 and closed its milestone;
> 2026-11-12 closed `#459`, `#461`, `#463`, `#334`, and epic `#386`; added `#623`, `#624`, GitHub Marketplace
> Apps epics `#625`-`#627`, issues `#628`-`#635`, and milestone v1.3.3; closed `#624` and `#623`; 2026-11-13
> closed `#355`, epic `#348`, and `#456`, and released v1.2.2 and closed its milestone; 2026-11-14 closed
> `#457`, `#455`, `#310`, `#458`, `#332`, `#340`, and epic `#381`; 2026-11-15 released v1.3.0 and closed its
> milestone, closed `#292`, `#302`, `#312`, `#313`, `#574`, `#309`, epic `#379`, and `#314`, and released
> v1.3.1 and closed its milestone; 2026-11-16 closed `#470`, `#472`, and `#628`; 2026-11-17 closed `#629`,
> `#630`, `#471`, epic `#380`, `#631`, and epic `#626`, and released v1.3.2 and closed its milestone;
> 2026-11-18 closed `#632`, `#633`, `#634`, `#635`, epic `#627`, and epic `#625`, and released v1.3.3 and
> closed its milestone; 2026-11-19 closed `#579` and `#577`, added and closed `#689` and `#692`; 2026-11-20
> closed `#578`, `#580`, and epic `#576`, and released v1.4.0 and closed its milestone; 2026-11-22 closed
> `#586` and `#583`; 2026-11-23 closed `#584`, `#585`, `#582`, and epic `#581`, and processed Renovate
> Dependency Dashboard `#671` Rust crate updates and Cargo grouping; 2026-11-24 released v1.4.1 and closed its
> milestone, added pre-commit pipeline evaluation epic `#715` and child issues `#716`-`#725` and `#727` under
> `#587` in v1.4.2, added CI matrix/cache and draft fast-path issues `#729`-`#731` under `#587` in v1.4.2, and
> closed `#727`, `#588`, `#729`, `#730`, `#589`, and `#591`; 2026-11-25 added config, pre-commit,
> quality-parity, and workflow issues `#741`, `#742`, and `#748`-`#751`, closed `#716`, `#717`, `#718`,
> `#719`, `#720`, `#721`, `#722`, `#723`, `#724`, `#725`, epic `#715`, `#741`, and `#748`, assigned `#671` to
> Future Features, and rebalanced v1.4.2-v1.4.4 by shifting `#742` and `#751` to v1.4.3 and `#750` to v1.4.4;
> 2026-11-26 closed `#590`; 2026-11-30 closed `#749`, added `#761`, `#762`, and `#767` under `#587` in v1.4.2,
> audited all 107 open issues across v1.4.2-v1.8.1 and Future Features, closed `#767`, added `#770`, `#771`,
> and `#773` under `#595` in v1.4.4, closed `#761`, `#762`, `#731`, and epic `#587`, released v1.4.2 and
> closed its milestone, and added pre-localization functional analysis, hardening, and polish milestone v1.5.2
> with epics `#781`, `#785`, `#788`, `#792`, `#798`, and `#801` and issues `#782`-`#784`, `#786`-`#787`,
> `#789`-`#791`, `#793`-`#797`, `#799`-`#800`, and `#802`-`#805`; 2026-12-01 closed `#593`, `#594`, epic
> `#592`, `#742`, `#751`, `#807`, and `#815`, added `#807` and `#815` in v1.4.3 and `#818`, `#820`, and `#821`
> under `#595` in v1.4.4, expanded Epic `#382` in v1.5.0 with hybrid Rust classifier backends `#810`-`#814`
> alongside updated Python counterparts `#112`-`#114`, and reconciled all 133 open issues against `TODO.md`;
> 2026-12-02 released v1.4.3 and closed its milestone, added `#828` under `#595` in v1.4.4, and closed `#597`,
> `#821`, `#596`, and `#828`; 2026-12-03 closed `#750`, `#770`, `#771`, and `#818`, and added `#833` and
> `#834` under `#792` in v1.5.2; 2026-12-04 closed `#820`, `#598`, `#773`, epic `#595`, `#841`, and `#842`,
> added `#838` in Future Features, completed surgical pre-v1.5 roadmap triage adding `#841`-`#845` and
> milestone v2.0.0, and released v1.4.4 and closed its milestone; 2026-12-05 closed `#112` and `#113` under
> `#382` in v1.5.0; 2026-12-06 closed `#114`, `#810`, and `#811` under `#382` in v1.5.0; 2026-12-07 closed
> `#813`, `#812`, `#814`, and epic `#382` in v1.5.0, reconciled OpenSSF Scorecard epics `#862`-`#863` and
> issues `#864`-`#871`, renamed pre-localization epics/gate `#781`, `#785`, `#798`, `#801`, and `#805` to
> `Pre-v1.6`, and split the 38 open issues across `v1.5.1`-`v1.5.6` into manageable 4-8-issue milestones;
> 2026-12-08 added and closed `#876` under `#862` in v1.5.1)

______________________________________________________________________

## 1. Completed Issues

Note: Ordered chronologically by completion date.

- [x] **[#30](https://github.com/bdperkin/findfmt/issues/30)** - ci(pre-commit): consolidate
  .pre-commit-ci.yaml into .pre-commit-config.yaml and add pre-commit-ci-config hook (Closed: 2026-10-07 via
  PR [#65](https://github.com/bdperkin/findfmt/pull/65))
- [x] **[#28](https://github.com/bdperkin/findfmt/issues/28)** - ci(pre-commit): migrate local workspace hooks
  to upstream repositories (ty, interrogate, deptry, vulture, xenon, sync-pre-commit-deps) (Closed: 2026-10-07
  via PR [#66](https://github.com/bdperkin/findfmt/pull/66))
- [x] **[#27](https://github.com/bdperkin/findfmt/issues/27)** - ci(pre-commit): audit and configure
  comprehensive pre-commit hooks and rule overrides (Closed: 2026-10-07 via PR
  [#67](https://github.com/bdperkin/findfmt/pull/67))
- [x] **[#29](https://github.com/bdperkin/findfmt/issues/29)** - ci(pre-commit): integrate advanced uv,
  packaging, markdown, and code hygiene hooks (Closed: 2026-10-07 via PR
  [#67](https://github.com/bdperkin/findfmt/pull/67))
- [x] **[#11](https://github.com/bdperkin/findfmt/issues/11)** - docs: configure accessibility statement
  (ACCESSIBILITY.md) (Closed: 2026-10-07 via PR [#68](https://github.com/bdperkin/findfmt/pull/68))
- [x] **[#10](https://github.com/bdperkin/findfmt/issues/10)** - ci(security): configure GitGuardian (ggshield
  CI action, pre-commit hook, and .gitguardian.yaml) (Closed: 2026-10-07 via PR
  [#69](https://github.com/bdperkin/findfmt/pull/69))
- [x] **[#9](https://github.com/bdperkin/findfmt/issues/9)** - ci: configure Codecov (codecov.yml, upload
  token, and coverage targets) (Closed: 2026-10-07 via PR [#69](https://github.com/bdperkin/findfmt/pull/69))
- [x] **[#39](https://github.com/bdperkin/findfmt/issues/39)** - docs(readme): identify and evaluate
  additional badges for README and documentation (Closed: 2026-10-07 via PR
  [#70](https://github.com/bdperkin/findfmt/pull/70))
- [x] **[#6](https://github.com/bdperkin/findfmt/issues/6)** - docs: cross-link documentation site (GitHub
  Pages) and GitHub repository/issue tracker (Closed: 2026-10-07 via PR
  [#71](https://github.com/bdperkin/findfmt/pull/71))
- [x] **[#8](https://github.com/bdperkin/findfmt/issues/8)** - feat(community): expand and refine GitHub issue
  templates to streamline contributor feedback (Closed: 2026-10-07 via PR
  [#72](https://github.com/bdperkin/findfmt/pull/72))
- [x] **[#7](https://github.com/bdperkin/findfmt/issues/7)** - feat(assets): create asset generation tool and
  generate social media preview card (Closed: 2026-10-07 via PR
  [#73](https://github.com/bdperkin/findfmt/pull/73))
- [x] **[#13](https://github.com/bdperkin/findfmt/issues/13)** - meta(labels): investigate and define extended
  repository label taxonomy for issues and PRs (Closed: 2026-10-07 via PR
  [#74](https://github.com/bdperkin/findfmt/pull/74))
- [x] **[#12](https://github.com/bdperkin/findfmt/issues/12)** - ci: evaluate and integrate new GitHub Actions
  workflows across core categories (Closed: 2026-10-07 via PR
  [#75](https://github.com/bdperkin/findfmt/pull/75))
- [x] **[#37](https://github.com/bdperkin/findfmt/issues/37)** - sec(audit): comprehensive security review and
  vulnerability assessment of codebase and workflows (Closed: 2026-10-07 via PR
  [#77](https://github.com/bdperkin/findfmt/pull/77))
- [x] **[#14](https://github.com/bdperkin/findfmt/issues/14)** - meta: audit and validate full implementation
  of original master prompt requirements (Closed: 2026-10-07 via manual audit verification)
- [x] **[#15](https://github.com/bdperkin/findfmt/issues/15)** - release: configure PyPI and TestPyPI Trusted
  Publishers (OIDC) manual setup (Closed: 2026-10-07 via OIDC workflow verification)
- [x] **[#41](https://github.com/bdperkin/findfmt/issues/41)** - release: execute initial release v0.1.0 to
  PyPI, TestPyPI, and GHCR container registry (Closed: 2026-10-07 via v0.1.0 release workflow)
- [x] **[#79](https://github.com/bdperkin/findfmt/issues/79)** - ci(testing): configure Codecov Test Analytics
  for test execution insights and flaky test detection (Closed: 2026-10-07 via PR
  [#80](https://github.com/bdperkin/findfmt/pull/80))
- [x] **[#89](https://github.com/bdperkin/findfmt/issues/89)** - ci(pre-commit): switch mdformat repo URL from
  redirected executablebooks/mdformat to canonical hukkin/mdformat (Closed: 2026-10-07 via PR
  [#90](https://github.com/bdperkin/findfmt/pull/90))
- [x] **[#91](https://github.com/bdperkin/findfmt/issues/91)** - ci(pre-commit): add
  markdown-heading-numbering hook from jsh9/markdown-heading-numbering (Closed: 2026-10-07 via PR
  [#92](https://github.com/bdperkin/findfmt/pull/92))
- [x] **[#93](https://github.com/bdperkin/findfmt/issues/93)** - ci(pre-commit): add pymarkdown linter hook
  and configuration from jackdewinter/pymarkdown (Closed: 2026-10-07 via PR
  [#94](https://github.com/bdperkin/findfmt/pull/94))
- [x] **[#84](https://github.com/bdperkin/findfmt/issues/84)** - docs(packaging): fix broken logo image URL on
  PyPI and TestPyPI by using absolute raw asset URL (Closed: 2026-10-07 via PR
  [#95](https://github.com/bdperkin/findfmt/pull/95))
- [x] **[#83](https://github.com/bdperkin/findfmt/issues/83)** - docs(badges): investigate and fix "package or
  version not found" errors on PyPI, Python, and Wheel badges (Closed: 2026-10-07 via PR
  [#96](https://github.com/bdperkin/findfmt/pull/96))
- [x] **[#81](https://github.com/bdperkin/findfmt/issues/81)** - ci(coverage): configure Codecov Components to
  organize coverage data by file paths (Closed: 2026-10-07 via PR
  [#97](https://github.com/bdperkin/findfmt/pull/97))
- [x] **[#88](https://github.com/bdperkin/findfmt/issues/88)** - sec(scorecard): address OpenSSF Scorecard
  repository posture findings (Code-Review, CII-Best-Practices, Fuzzing, Maintained) (Closed: 2026-10-07 via
  PR [#98](https://github.com/bdperkin/findfmt/pull/98))
- [x] **[#82](https://github.com/bdperkin/findfmt/issues/82)** - ci(deployments): configure GitHub repository
  environments and deployment tracking for GitHub Pages, TestPyPI, and PyPI (Closed: 2026-10-07 via PR
  [#99](https://github.com/bdperkin/findfmt/pull/99))
- [x] **[#87](https://github.com/bdperkin/findfmt/issues/87)** - sec(scorecard): enforce least-privilege token
  permissions across GitHub Actions workflows (Closed: 2026-10-07 via PR
  [#100](https://github.com/bdperkin/findfmt/pull/100))
- [x] **[#86](https://github.com/bdperkin/findfmt/issues/86)** - sec(scorecard): pin GitHub Actions workflows
  and Docker base images to immutable commit SHAs and digests (Closed: 2026-10-07 via PR
  [#101](https://github.com/bdperkin/findfmt/pull/101))
- [x] **[#85](https://github.com/bdperkin/findfmt/issues/85)** - ci(release): confirm and validate automated
  changelog generation with git-cliff (Closed: 2026-10-07 via PR
  [#102](https://github.com/bdperkin/findfmt/pull/102))
- [x] **[#16](https://github.com/bdperkin/findfmt/issues/16)** - refactor(cli): migrate CLI parser from
  argparse to Typer with automated docgen (Closed: 2026-10-07 via PR
  [#105](https://github.com/bdperkin/findfmt/pull/105))
- [x] **[#17](https://github.com/bdperkin/findfmt/issues/17)** - feat(cli): map multiple CLI entry points in
  pyproject.toml to thin Typer wrapper functions (Closed: 2026-10-07 via PR
  [#106](https://github.com/bdperkin/findfmt/pull/106))
- [x] **[#25](https://github.com/bdperkin/findfmt/issues/25)** - feat(cli): investigate and implement
  miscellaneous options (option toggling/negation, detailed usage, version, and -- option terminator) (Closed:
  2026-10-07 via PR [#108](https://github.com/bdperkin/findfmt/pull/108))
- [x] **[#26](https://github.com/bdperkin/findfmt/issues/26)** - feat(packaging): investigate minimum and
  maximum supported Python versions (3.6, 3.9 through 3.15) for requires-python and classifiers (Closed:
  2026-10-07 via PR [#115](https://github.com/bdperkin/findfmt/pull/115))
- [x] **[#104](https://github.com/bdperkin/findfmt/issues/104)** - test(fuzz): integrate ClusterFuzzLite
  continuous fuzzing (Closed: 2026-10-07 via PR [#116](https://github.com/bdperkin/findfmt/pull/116))
- [x] **[#109](https://github.com/bdperkin/findfmt/issues/109)** - ci(docs): integrate Vale prose linter for
  Markdown documentation (Closed: 2026-10-07 via PR [#117](https://github.com/bdperkin/findfmt/pull/117))
- [x] **[#110](https://github.com/bdperkin/findfmt/issues/110)** - feat(tools): add file line length
  enforcement tool (tools/) (Closed: 2026-10-07 via PR [#118](https://github.com/bdperkin/findfmt/pull/118))
- [x] **[#124](https://github.com/bdperkin/findfmt/issues/124)** - fix(tools): enforce total file line count
  limits and modularize CLI (Closed: 2026-10-08 via PR [#125](https://github.com/bdperkin/findfmt/pull/125))
- [x] **[#126](https://github.com/bdperkin/findfmt/issues/126)** - sec(clusterfuzzlite): pin dependencies by
  hash to resolve OpenSSF Scorecard alert #79 (Closed: 2026-10-08 via PR
  [#127](https://github.com/bdperkin/findfmt/pull/127))
- [x] **[#128](https://github.com/bdperkin/findfmt/issues/128)** - ci(clusterfuzzlite): restrict fuzzing
  workflow to merges on main, scheduled runs, and manual dispatch (Closed: 2026-10-08 via PR
  [#129](https://github.com/bdperkin/findfmt/pull/129))
- [x] **[#130](https://github.com/bdperkin/findfmt/issues/130)** - ci(vale): resolve flaky Vale workflow by
  pinning binary version and disabling dynamic sync (Closed: 2026-10-08 via PR
  [#131](https://github.com/bdperkin/findfmt/pull/131))
- [x] **[#132](https://github.com/bdperkin/findfmt/issues/132)** - ci(vale): scope .vale.ini with negative
  glob to exclude internal directories (Closed: 2026-10-08 via PR
  [#133](https://github.com/bdperkin/findfmt/pull/133))
- [x] **[#134](https://github.com/bdperkin/findfmt/issues/134)** - ci(vale): resolve flaky Vale workflow with
  style caching, trigger scoping, and alert limits (Closed: 2026-10-08 via PR
  [#135](https://github.com/bdperkin/findfmt/pull/135))
- [x] **[#46](https://github.com/bdperkin/findfmt/issues/46)** - feat(format): implement structured data
  serializers (json, jsonl, yaml, ipynb) (Closed: 2026-10-09 via PR
  [#119](https://github.com/bdperkin/findfmt/pull/119))
- [x] **[#48](https://github.com/bdperkin/findfmt/issues/48)** - feat(format): implement tabular, delimited,
  and markup serializers (csv, tsv, markdown, rst) (Closed: 2026-10-09 via PR
  [#120](https://github.com/bdperkin/findfmt/pull/120))
- [x] **[#137](https://github.com/bdperkin/findfmt/issues/137)** - fix(traversal): handle re.error when
  compiling invalid gitignore patterns (Closed: 2026-10-09 via PR
  [#138](https://github.com/bdperkin/findfmt/pull/138))
- [x] **[#49](https://github.com/bdperkin/findfmt/issues/49)** - feat(format): implement Rich visual
  formatters (tables, custom border styles, tree view) (Closed: 2026-10-09 via PR
  [#139](https://github.com/bdperkin/findfmt/pull/139))
- [x] **[#50](https://github.com/bdperkin/findfmt/issues/50)** - feat(cli): implement interactive terminal
  pager integration and TTY/NO_COLOR handling (Closed: 2026-10-09 via PR
  [#140](https://github.com/bdperkin/findfmt/pull/140))
- [x] **[#22](https://github.com/bdperkin/findfmt/issues/22)** - feat(cli): investigate and implement
  graphics, indentation, and colorization options (-i, -A, -S, -n, -C) (Closed: 2026-10-09 via PR
  [#141](https://github.com/bdperkin/findfmt/pull/141))
- [x] **[#18](https://github.com/bdperkin/findfmt/issues/18)** - feat(cli): comprehensive multi-format output
  suite (Rich tables, tree view, markup, data formats, and pager) (Closed: 2026-10-09 via PR
  [#142](https://github.com/bdperkin/findfmt/pull/142))
- [x] **[#147](https://github.com/bdperkin/findfmt/issues/147)** - sec(release): constrain PyPI and TestPyPI
  Trusted Publishers to dedicated GitHub environments (Closed: 2026-10-09 via PR
  [#148](https://github.com/bdperkin/findfmt/pull/148))
- [x] **[#144](https://github.com/bdperkin/findfmt/issues/144)** - feat(cli): add interactive pager for
  --help, --help-all, and tall TTY diagnostic outputs (Closed: 2026-10-10 via PR
  [#149](https://github.com/bdperkin/findfmt/pull/149))
- [x] **[#151](https://github.com/bdperkin/findfmt/issues/151)** - fix(cli): preserve ANSI colorization when
  paging --help output (Closed: 2026-10-10 via PR [#152](https://github.com/bdperkin/findfmt/pull/152))
- [x] **[#145](https://github.com/bdperkin/findfmt/issues/145)** - feat(cli): add relative path prefix option
  to preserve target path in listings (--relative / --no-relative) (Closed: 2026-10-12 via PR
  [#154](https://github.com/bdperkin/findfmt/pull/154))
- [x] **[#146](https://github.com/bdperkin/findfmt/issues/146)** - feat(traversal): expand .gitignore and
  .git/info/exclude discovery across ancestor hierarchy and nested subtrees (Closed: 2026-10-12 via PR
  [#155](https://github.com/bdperkin/findfmt/pull/155))
- [x] **[#51](https://github.com/bdperkin/findfmt/issues/51)** - feat(traversal): implement traversal
  boundaries, depth limits, and empty directory pruning (-d, -l, -x, -L, --filelimit, --prune) (Closed:
  2026-10-12 via PR [#156](https://github.com/bdperkin/findfmt/pull/156))
- [x] **[#52](https://github.com/bdperkin/findfmt/issues/52)** - feat(traversal): implement wildcard and glob
  pattern matching (-P, -I, --ignore-case, --match-dirs) (Closed: 2026-10-13 via PR
  [#157](https://github.com/bdperkin/findfmt/pull/157))
- [x] **[#150](https://github.com/bdperkin/findfmt/issues/150)** - refactor(cli): modularize flat CLI modules
  into dedicated cli package (Closed: 2026-10-13 via PR [#159](https://github.com/bdperkin/findfmt/pull/159))
- [x] **[#160](https://github.com/bdperkin/findfmt/issues/160)** - refactor(traversal): modularize flat
  traversal modules into dedicated traversal package (Closed: 2026-10-13 via PR
  [#161](https://github.com/bdperkin/findfmt/pull/161))
- [x] **[#53](https://github.com/bdperkin/findfmt/issues/53)** - feat(traversal): implement ignore engine
  extensions and file output redirection (--gitignore-file, global gitignore, -o) (Closed: 2026-10-13 via PR
  [#162](https://github.com/bdperkin/findfmt/pull/162))
- [x] **[#21](https://github.com/bdperkin/findfmt/issues/21)** - feat(traversal): investigate and implement
  comprehensive sorting options (name, time, size, version, dirs-first) (Closed: 2026-10-13 via PR
  [#163](https://github.com/bdperkin/findfmt/pull/163))
- [x] **[#24](https://github.com/bdperkin/findfmt/issues/24)** - feat(cli): investigate and implement input
  options (--from-file, tab-indented parsing, symlink processing) (Closed: 2026-10-13 via PR
  [#164](https://github.com/bdperkin/findfmt/pull/164))
- [x] **[#19](https://github.com/bdperkin/findfmt/issues/19)** - feat(traversal): investigate and implement
  advanced listing, filtering, and traversal options (Closed: 2026-10-13 via PR
  [#165](https://github.com/bdperkin/findfmt/pull/165))
- [x] **[#54](https://github.com/bdperkin/findfmt/issues/54)** - feat(metadata): implement permissions,
  ownership, and system identifiers (-p, -u, -g, --inodes, --device) (Closed: 2026-10-14 via PR
  [#167](https://github.com/bdperkin/findfmt/pull/167))
- [x] **[#55](https://github.com/bdperkin/findfmt/issues/55)** - feat(metadata): implement file size
  formatting and disk usage accumulation (--size, -h, --si, --du) (Closed: 2026-10-14 via PR
  [#168](https://github.com/bdperkin/findfmt/pull/168))
- [x] **[#56](https://github.com/bdperkin/findfmt/issues/56)** - feat(metadata): implement timestamps,
  classification indicators, and quoting (-D, --ctime, -F, -q, -N, -Q) (Closed: 2026-10-14 via PR
  [#169](https://github.com/bdperkin/findfmt/pull/169))
- [x] **[#20](https://github.com/bdperkin/findfmt/issues/20)** - feat(cli): investigate and implement extended
  file metadata and display options (Closed: 2026-10-14 via PR
  [#170](https://github.com/bdperkin/findfmt/pull/170))
- [x] **[#57](https://github.com/bdperkin/findfmt/issues/57)** - feat(format): implement XML and HTML document
  serializers with intro/outro templating (-X, -H, --intro, --outro, -T, --nolinks) (Closed: 2026-10-14 via PR
  [#172](https://github.com/bdperkin/findfmt/pull/172))
- [x] **[#58](https://github.com/bdperkin/findfmt/issues/58)** - feat(cli): implement OSC 8 clickable terminal
  hyperlinks with schema and authority overrides (--hyperlink) (Closed: 2026-10-14 via PR
  [#173](https://github.com/bdperkin/findfmt/pull/173))
- [x] **[#23](https://github.com/bdperkin/findfmt/issues/23)** - feat(format): investigate and implement XML,
  HTML, JSON, and terminal hyperlink (OSC 8) options (Closed: 2026-10-14 via PR
  [#174](https://github.com/bdperkin/findfmt/pull/174))
- [x] **[#61](https://github.com/bdperkin/findfmt/issues/61)** - perf(benchmark): create automated benchmark
  harness (tools/benchmark.py) tracking throughput and memory (Closed: 2026-10-14 via PR
  [#176](https://github.com/bdperkin/findfmt/pull/176))
- [x] **[#62](https://github.com/bdperkin/findfmt/issues/62)** - perf(engine): optimize filesystem traversal,
  eliminate redundant resolve() calls, and single-buffer content reads (Closed: 2026-10-14 via PR
  [#182](https://github.com/bdperkin/findfmt/pull/182))
- [x] **[#38](https://github.com/bdperkin/findfmt/issues/38)** - perf(engine): analyze traversal and
  classification performance bottlenecks and implement optimizations (Closed: 2026-10-14 via PR
  [#183](https://github.com/bdperkin/findfmt/pull/183))
- [x] **[#31](https://github.com/bdperkin/findfmt/issues/31)** - docs(sphinx): implement and verify Web &
  Digital formats (html, dirhtml, singlehtml, epub) (Closed: 2026-10-14 via PR
  [#185](https://github.com/bdperkin/findfmt/pull/185))
- [x] **[#32](https://github.com/bdperkin/findfmt/issues/32)** - docs(sphinx): implement and verify Print &
  Offline formats (latexpdf, text, man, texinfo) (Closed: 2026-10-14 via PR
  [#186](https://github.com/bdperkin/findfmt/pull/186))
- [x] **[#33](https://github.com/bdperkin/findfmt/issues/33)** - docs(sphinx): implement and verify Help
  System formats (htmlhelp, qthelp, devhelp) (Closed: 2026-10-14 via PR
  [#187](https://github.com/bdperkin/findfmt/pull/187))
- [x] **[#34](https://github.com/bdperkin/findfmt/issues/34)** - docs(sphinx): implement and verify Data &
  Serialization formats (json, pickle, xml, pseudoxml) (Closed: 2026-10-15 via PR
  [#188](https://github.com/bdperkin/findfmt/pull/188))
- [x] **[#35](https://github.com/bdperkin/findfmt/issues/35)** - docs(sphinx): implement and verify
  Localization & Quality Control builders (gettext, linkcheck, changes) (Closed: 2026-10-15 via PR
  [#189](https://github.com/bdperkin/findfmt/pull/189))
- [x] **[#59](https://github.com/bdperkin/findfmt/issues/59)** - feat(i18n): implement core gettext runtime
  engine, CLI message wrapping, and locale detection (Closed: 2026-10-15 via PR
  [#191](https://github.com/bdperkin/findfmt/pull/191))
- [x] **[#60](https://github.com/bdperkin/findfmt/issues/60)** - feat(i18n): implement message catalog
  extraction, Hatchling MO compilation build hook, and Sphinx-intl (Closed: 2026-10-15 via PR
  [#192](https://github.com/bdperkin/findfmt/pull/192))
- [x] **[#36](https://github.com/bdperkin/findfmt/issues/36)** - feat(i18n): implement internationalization
  (i18n) and localization (l10n) across CLI, engine, and documentation (Closed: 2026-10-15 via PR
  [#193](https://github.com/bdperkin/findfmt/pull/193))
- [x] **[#63](https://github.com/bdperkin/findfmt/issues/63)** - docs(community): update root governance,
  security, contributing, and changelog documents (Closed: 2026-10-16 via PR
  [#272](https://github.com/bdperkin/findfmt/pull/272))
- [x] **[#64](https://github.com/bdperkin/findfmt/issues/64)** - docs(sphinx): audit and expand user guides,
  CLI reference, and man page (Closed: 2026-10-16 via PR [#273](https://github.com/bdperkin/findfmt/pull/273))
- [x] **[#40](https://github.com/bdperkin/findfmt/issues/40)** - docs: comprehensively analyze and update all
  project documentation to match state and best practices (Closed: 2026-10-16 via PR
  [#274](https://github.com/bdperkin/findfmt/pull/274))
- [x] **[#281](https://github.com/bdperkin/findfmt/issues/281)** - feat(config): implement or reconcile
  FINDFMT_CONFIG configuration file support (Closed: 2026-10-16 via PR
  [#285](https://github.com/bdperkin/findfmt/pull/285))
- [x] **[#282](https://github.com/bdperkin/findfmt/issues/282)** - fix(cli): graceful Unix signal handling
  (SIGPIPE/SIGINT) and pipeline resilience (Closed: 2026-10-16 via PR
  [#286](https://github.com/bdperkin/findfmt/pull/286))
- [x] **[#283](https://github.com/bdperkin/findfmt/issues/283)** - sec(terminal): audit and enforce
  ANSI/control-character sanitization for untrusted filenames (Closed: 2026-10-19 via PR
  [#287](https://github.com/bdperkin/findfmt/pull/287))
- [x] **[#277](https://github.com/bdperkin/findfmt/issues/277)** - refactor(api): API surface stability &
  public contract verification (Closed: 2026-10-19 via PR
  [#288](https://github.com/bdperkin/findfmt/pull/288))
- [x] **[#280](https://github.com/bdperkin/findfmt/issues/280)** - test(audit): final smoke testing &
  edge-case quality audit for v1.0.0 (Closed: 2026-10-19 via PR
  [#289](https://github.com/bdperkin/findfmt/pull/289))
- [x] **[#284](https://github.com/bdperkin/findfmt/issues/284)** - perf(benchmark): establish official v1.0.0
  traversal throughput and memory baselines (Closed: 2026-10-19 via PR
  [#290](https://github.com/bdperkin/findfmt/pull/290))
- [x] **[#278](https://github.com/bdperkin/findfmt/issues/278)** - docs(sphinx): documentation &
  discoverability polish for v1.0.0 (Closed: 2026-10-19 via PR
  [#293](https://github.com/bdperkin/findfmt/pull/293))
- [x] **[#279](https://github.com/bdperkin/findfmt/issues/279)** - sec(packaging): packaging, distribution &
  supply chain security verification for v1.0.0 (Closed: 2026-10-19 via PR
  [#294](https://github.com/bdperkin/findfmt/pull/294))
- [x] **[#315](https://github.com/bdperkin/findfmt/issues/315)** - fix(format): non-UTF-8 filenames crash all
  output modes with UnicodeEncodeError (Closed: 2026-10-19 via PR
  [#387](https://github.com/bdperkin/findfmt/pull/387))
- [x] **[#316](https://github.com/bdperkin/findfmt/issues/316)** - fix(cli): -0/findfmt0 and piped text output
  silently rewrite filenames (Closed: 2026-10-20 via PR [#390](https://github.com/bdperkin/findfmt/pull/390))
- [x] **[#317](https://github.com/bdperkin/findfmt/issues/317)** - fix(i18n): wheels built in isolation ship
  .mo files without a charset, so translations silently fall back to English (Closed: 2026-10-20 via PR
  [#391](https://github.com/bdperkin/findfmt/pull/391))
- [x] **[#318](https://github.com/bdperkin/findfmt/issues/318)** - fix(traversal): symlink-follow mode crashes
  on OSError, and --prune has no cycle guard (Closed: 2026-10-20 via PR
  [#393](https://github.com/bdperkin/findfmt/pull/393))
- [x] **[#370](https://github.com/bdperkin/findfmt/issues/370)** - [Core] Prevent crash in --sort version when
  encountering Unicode superscript and non-decimal digits (Closed: 2026-10-20 via PR
  [#395](https://github.com/bdperkin/findfmt/pull/395))
- [x] **[#371](https://github.com/bdperkin/findfmt/issues/371)** - [Core] Eliminate os.scandir handle leaks on
  early termination and enable ResourceWarning in test suite (Closed: 2026-10-20 via PR
  [#396](https://github.com/bdperkin/findfmt/pull/396))
- [x] **[#231](https://github.com/bdperkin/findfmt/issues/231)** - feat(i18n): localize file sizes, numeric
  separators, and timestamps per regional locale standards (Closed: 2026-10-20 via PR
  [#397](https://github.com/bdperkin/findfmt/pull/397))
- [x] **[#232](https://github.com/bdperkin/findfmt/issues/232)** - test(i18n): create automated verification
  suite for complex multi-tier gettext pluralization rules (Closed: 2026-10-20 via PR
  [#399](https://github.com/bdperkin/findfmt/pull/399))
- [x] **[#361](https://github.com/bdperkin/findfmt/issues/361)** - [Security] Eliminate quadratic ReDoS
  vulnerability in C1-OSC terminal control-sequence regex (Closed: 2026-10-20 via PR
  [#402](https://github.com/bdperkin/findfmt/pull/402))
- [x] **[#362](https://github.com/bdperkin/findfmt/issues/362)** - [Security] Mask Unicode bidirectional
  (bidi) override characters in TTY display mode (Closed: 2026-10-20 via PR
  [#403](https://github.com/bdperkin/findfmt/pull/403))
- [x] **[#363](https://github.com/bdperkin/findfmt/issues/363)** - [Security] Prevent infinite hang during
  file classification when target is swapped for a FIFO (Closed: 2026-10-20 via PR
  [#404](https://github.com/bdperkin/findfmt/pull/404))
- [x] **[#333](https://github.com/bdperkin/findfmt/issues/333)** - fix(format): Markdown output does not
  escape raw HTML in filenames (Closed: 2026-10-20 via PR
  [#410](https://github.com/bdperkin/findfmt/pull/410))
- [x] **[#339](https://github.com/bdperkin/findfmt/issues/339)** - feat(format): add --csv-safe to neutralise
  spreadsheet formula injection (Closed: 2026-10-20 via PR
  [#411](https://github.com/bdperkin/findfmt/pull/411))
- [x] **[#368](https://github.com/bdperkin/findfmt/issues/368)** - [CLI] Ensure atomic file output for
  -o/--output flag using temporary file and atomic replace (Closed: 2026-10-20 via PR
  [#413](https://github.com/bdperkin/findfmt/pull/413))
- [x] **[#415](https://github.com/bdperkin/findfmt/issues/415)** - [CI] Configure Dependabot dependency groups
  for codeql-action and package ecosystem updates (Closed: 2026-10-21 via PR
  [#416](https://github.com/bdperkin/findfmt/pull/416))
- [x] **[#230](https://github.com/bdperkin/findfmt/issues/230)** - fix(format): audit and enforce cell-width
  alignment for CJK double-width characters across formatters (Closed: 2026-10-21 via PR
  [#420](https://github.com/bdperkin/findfmt/pull/420))
- [x] **[#214](https://github.com/bdperkin/findfmt/issues/214)** - feat(i18n): add language support for
  English (en) (~1.46 billion) (Closed: 2026-10-21 via PR
  [#421](https://github.com/bdperkin/findfmt/pull/421))
- [x] **[#338](https://github.com/bdperkin/findfmt/issues/338)** - [Epic] Security Hardening: Terminal
  Sanitization, ReDoS Prevention, and Filesystem FIFO Safety (Closed: 2026-10-21 via PR
  [#422](https://github.com/bdperkin/findfmt/pull/422))
- [x] **[#428](https://github.com/bdperkin/findfmt/issues/428)** - ci(deps): add curated dependency resolution
  smoke matrix to PR workflow (Closed: 2026-10-21 via PR [#432](https://github.com/bdperkin/findfmt/pull/432))
- [x] **[#326](https://github.com/bdperkin/findfmt/issues/326)** - test: make the suite hermetic against the
  developer's global git config (Closed: 2026-10-21 via PR
  [#433](https://github.com/bdperkin/findfmt/pull/433))
- [x] **[#356](https://github.com/bdperkin/findfmt/issues/356)** - [CI] Enforce --locked flag on all uv sync
  workflow invocations (Closed: 2026-10-21 via PR [#434](https://github.com/bdperkin/findfmt/pull/434))
- [x] **[#357](https://github.com/bdperkin/findfmt/issues/357)** - [CI] Configure full-history fetch-depth
  (fetch-depth: 0) for release and version-sensitive jobs (Closed: 2026-10-21 via PR
  [#435](https://github.com/bdperkin/findfmt/pull/435))
- [x] **[#352](https://github.com/bdperkin/findfmt/issues/352)** - [Core] Align format_size base-1024 unit
  labels to binary standards (Closed: 2026-10-21 via PR [#436](https://github.com/bdperkin/findfmt/pull/436))
- [x] **[#367](https://github.com/bdperkin/findfmt/issues/367)** - [CLI] Add --exit-status flag to return exit
  code 1 when no matching files are found (Closed: 2026-10-21 via PR
  [#437](https://github.com/bdperkin/findfmt/pull/437))
- [x] **[#373](https://github.com/bdperkin/findfmt/issues/373)** - [CLI] Align console wrapper entrypoint exit
  code mapping for SystemExit exceptions (Closed: 2026-10-21 via PR
  [#438](https://github.com/bdperkin/findfmt/pull/438))
- [x] **[#354](https://github.com/bdperkin/findfmt/issues/354)** - [Core] Preserve significant leading and
  escaped trailing whitespace in gitignore parser (Closed: 2026-10-22 via PR
  [#439](https://github.com/bdperkin/findfmt/pull/439))
- [x] **[#213](https://github.com/bdperkin/findfmt/issues/213)** - [Epic] Add Language Support: Extinct (0
  Living Speakers) (Closed: 2026-10-21 as not planned; no CLDR locale data for `got`)
- [x] **[#443](https://github.com/bdperkin/findfmt/issues/443)** - fix(packaging): correct "A.gitignore-aware"
  typo in the PyPI summary (Closed: 2026-10-22 via PR [#466](https://github.com/bdperkin/findfmt/pull/466))
- [x] **[#364](https://github.com/bdperkin/findfmt/issues/364)** - [Docs] Correct inaccurate and duplicated
  CLI option flags across documentation guides and README (Closed: 2026-10-22 via PR
  [#467](https://github.com/bdperkin/findfmt/pull/467))
- [x] **[#473](https://github.com/bdperkin/findfmt/issues/473)** - ci(pre-commit): evaluate autopep8 hook
  (conflicts with ruff-format; recommend not adopting) (Closed: 2026-10-22 as not planned; conflicts with
  `ruff-format` and is redundant with `ruff`)
- [x] **[#462](https://github.com/bdperkin/findfmt/issues/462)** - fix(parsers): ctime sorting of --from-file
  entries uses st_mtime instead of st_ctime (Closed: 2026-10-23 via PR
  [#479](https://github.com/bdperkin/findfmt/pull/479))
- [x] **[#330](https://github.com/bdperkin/findfmt/issues/330)** - fix(format): -f ipynb emits JSON literals
  (null/false) that raise NameError when run (Closed: 2026-10-23 via PR
  [#480](https://github.com/bdperkin/findfmt/pull/480))
- [x] **[#441](https://github.com/bdperkin/findfmt/issues/441)** - build: raise minimum supported Python
  version to 3.11 and remove Python 3.10 compatibility code (Closed: 2026-10-24 via PR
  [#485](https://github.com/bdperkin/findfmt/pull/485))
- [x] **[#476](https://github.com/bdperkin/findfmt/issues/476)** - docs(pre-commit): add
  --show-diff-on-failure to every pre-commit run --all-files invocation (Closed: 2026-10-24 via PR
  [#483](https://github.com/bdperkin/findfmt/pull/483))
- [x] **[#335](https://github.com/bdperkin/findfmt/issues/335)** - ci: make the Python 3.15 CI job gating and
  add a non-gating Python 3.16 job (Closed: 2026-10-24 via PR
  [#488](https://github.com/bdperkin/findfmt/pull/488))
- [x] **[#489](https://github.com/bdperkin/findfmt/issues/489)** - fix(benchmark): --keep-temp deletes the
  generated tree via the TemporaryDirectory finalizer (ResourceWarning) (Closed: 2026-10-24 via PR
  [#490](https://github.com/bdperkin/findfmt/pull/490))
- [x] **[#440](https://github.com/bdperkin/findfmt/issues/440)** - build: set Python 3.15 as maximum supported
  version (3.11–3.15) and add non-gating Python 3.16 CI testing (Closed: 2026-10-24 via PR
  [#491](https://github.com/bdperkin/findfmt/pull/491))
- [x] **[#469](https://github.com/bdperkin/findfmt/issues/469)** - docs(i18n): regenerate locale catalogs
  after symlink flag corrections in #467 (Closed: 2026-10-24 via PR
  [#500](https://github.com/bdperkin/findfmt/pull/500))
- [x] **[#442](https://github.com/bdperkin/findfmt/issues/442)** - [Epic] Python Version Support Lifecycle:
  3.11–3.15 Supported, 3.16 Preview (Closed: 2026-10-24 via PR
  [#501](https://github.com/bdperkin/findfmt/pull/501))
- [x] **[#327](https://github.com/bdperkin/findfmt/issues/327)** - ci(release): workflow_dispatch ignores the
  "tag" input and can publish a .devN build to PyPI (Closed: 2026-10-24 via PR
  [#502](https://github.com/bdperkin/findfmt/pull/502))
- [x] **[#499](https://github.com/bdperkin/findfmt/issues/499)** - docs(release): add v1.1.0 upgrade and
  migration notes (Closed: 2026-10-24 via PR [#503](https://github.com/bdperkin/findfmt/pull/503))
- [x] **[#493](https://github.com/bdperkin/findfmt/issues/493)** - refactor(api): API surface stability &
  public contract verification for v1.1.0 (Closed: 2026-10-24 via PR
  [#505](https://github.com/bdperkin/findfmt/pull/505))
- [x] **[#494](https://github.com/bdperkin/findfmt/issues/494)** - docs(sphinx): documentation &
  discoverability polish for v1.1.0 (Closed: 2026-10-24 via PR
  [#506](https://github.com/bdperkin/findfmt/pull/506))
- [x] **[#495](https://github.com/bdperkin/findfmt/issues/495)** - sec(packaging): packaging, distribution &
  supply chain security verification for v1.1.0 (Closed: 2026-10-24 via PR
  [#507](https://github.com/bdperkin/findfmt/pull/507))
- [x] **[#496](https://github.com/bdperkin/findfmt/issues/496)** - test(audit): final smoke testing &
  edge-case quality audit for v1.1.0 (Closed: 2026-10-24 via PR
  [#508](https://github.com/bdperkin/findfmt/pull/508))
- [x] **[#328](https://github.com/bdperkin/findfmt/issues/328)** - build(docker): image reports 1.0.0.dev0,
  ignores uv.lock, ships uv, and lacks provenance (Closed: 2026-10-24 via PR
  [#509](https://github.com/bdperkin/findfmt/pull/509))
- [x] **[#497](https://github.com/bdperkin/findfmt/issues/497)** - chore(repo): re-upload the GitHub social
  preview card for Python 3.11+ (Closed: 2026-10-24; repository setting, verified without a PR)
- [x] **[#498](https://github.com/bdperkin/findfmt/issues/498)** - chore(release): prepare and publish v1.1.0
  (Closed: 2026-10-24 via PRs [#510](https://github.com/bdperkin/findfmt/pull/510) and
  [#511](https://github.com/bdperkin/findfmt/pull/511); published to PyPI, GHCR, and GitHub Releases)
- [x] **[#492](https://github.com/bdperkin/findfmt/issues/492)** - [Epic] v1.1.0 Release Readiness (Closed:
  2026-10-24 via PR [#511](https://github.com/bdperkin/findfmt/pull/511))
- [x] **[#351](https://github.com/bdperkin/findfmt/issues/351)** - [Core] Remove test-only traversal aliases
  and unused \_load_active_specs; review findfmt.traversal public \_\_all\_\_ (Closed: 2026-10-26 via PRs
  [#514](https://github.com/bdperkin/findfmt/pull/514) and
  [#515](https://github.com/bdperkin/findfmt/pull/515); the public names stay in \_\_all\_\_)
- [x] **[#454](https://github.com/bdperkin/findfmt/issues/454)** - fix(config): wrapper entry-point defaults
  override values from the config file (Closed: 2026-10-26 via PR
  [#516](https://github.com/bdperkin/findfmt/pull/516))
- [x] **[#341](https://github.com/bdperkin/findfmt/issues/341)** - fix(format): consistent broken-pipe exit
  codes and respect --sort/--reverse in tree/HTML/XML (Closed: 2026-10-26 via PR
  [#517](https://github.com/bdperkin/findfmt/pull/517))
- [x] **[#369](https://github.com/bdperkin/findfmt/issues/369)** - [Docs] Document formal CLI exit-code
  contract with exhaustive test matrix (Closed: 2026-10-26 via PR
  [#518](https://github.com/bdperkin/findfmt/pull/518))
- [x] **[#347](https://github.com/bdperkin/findfmt/issues/347)** - [Epic] CLI Exit Code Contract, Status Code
  Flags, and Atomic Output Writing (Closed: 2026-10-26 via PR
  [#518](https://github.com/bdperkin/findfmt/pull/518))
- [x] **[#304](https://github.com/bdperkin/findfmt/issues/304)** - feat(i18n): design and implement Python
  format placeholder & variable protection validation for AI translation (Closed: 2026-10-26 via PR
  [#519](https://github.com/bdperkin/findfmt/pull/519))
- [x] **[#320](https://github.com/bdperkin/findfmt/issues/320)** - fix(traversal): missing or unreadable paths
  are silently skipped with exit 0 (Closed: 2026-10-26 via PR
  [#520](https://github.com/bdperkin/findfmt/pull/520))
- [x] **[#303](https://github.com/bdperkin/findfmt/issues/303)** - feat(i18n): benchmark and evaluate
  open-source Python gettext AI translators (gettext-translator, pytlai, auto-gettext-translator) (Closed:
  2026-11-05 via PR [#527](https://github.com/bdperkin/findfmt/pull/527))
- [x] **[#343](https://github.com/bdperkin/findfmt/issues/343)** - fix(format): --cp437 writes Latin-1 code
  points, which show as mojibake (Closed: 2026-11-05 via PR
  [#528](https://github.com/bdperkin/findfmt/pull/528))
- [x] **[#384](https://github.com/bdperkin/findfmt/issues/384)** - [Epic] Formatter Integrity: Encoding
  Robustness, Stream Sanitization & Format Parity (Closed: 2026-11-05 via PR
  [#529](https://github.com/bdperkin/findfmt/pull/529))
- [x] **[#322](https://github.com/bdperkin/findfmt/issues/322)** - fix(traversal): traverse_directory()
  ignores .gitignore when given a relative root (Closed: 2026-11-05 via PR
  [#531](https://github.com/bdperkin/findfmt/pull/531))
- [x] **[#323](https://github.com/bdperkin/findfmt/issues/323)** - fix(traversal): align global gitignore
  discovery with git (drop ~/.gitignore, use repo cwd, stop at repo root) (Closed: 2026-11-05 via PR
  [#532](https://github.com/bdperkin/findfmt/pull/532))
- [x] **[#221](https://github.com/bdperkin/findfmt/issues/221)** - feat(i18n): add language support for
  Spanish (es) (~559 million) (Closed: 2026-11-05 via PR [#533](https://github.com/bdperkin/findfmt/pull/533))
- [x] **[#345](https://github.com/bdperkin/findfmt/issues/345)** - test(perf): replace wall-clock assertions
  with deterministic counters and re-baseline memory (Closed: 2026-11-05 via PR
  [#534](https://github.com/bdperkin/findfmt/pull/534))
- [x] **[#321](https://github.com/bdperkin/findfmt/issues/321)** - fix(traversal): symlinks are omitted by
  default and misclassified/mis-pathed with -l (Closed: 2026-11-05 via PR
  [#535](https://github.com/bdperkin/findfmt/pull/535))
- [x] **[#337](https://github.com/bdperkin/findfmt/issues/337)** - perf(traversal): eliminate redundant
  per-file syscalls and double classification under --prune (Closed: 2026-11-05 via PR
  [#536](https://github.com/bdperkin/findfmt/pull/536))
- [x] **[#426](https://github.com/bdperkin/findfmt/issues/426)** - ci(deps): evaluate matrix tooling
  orchestration and define pruned resolution parameter matrix (Closed: 2026-11-05 via PR
  [#537](https://github.com/bdperkin/findfmt/pull/537))
- [x] **[#305](https://github.com/bdperkin/findfmt/issues/305)** - feat(i18n): formulate domain context prompt
  engineering and ngettext pluralization rules for AI translation (Closed: 2026-11-06 via PR
  [#538](https://github.com/bdperkin/findfmt/pull/538))
- [x] **[#353](https://github.com/bdperkin/findfmt/issues/353)** - [Tests] Eliminate all coverage pragmas and
  dead code across src, tests, and tools (Closed: 2026-11-06 via PR
  [#539](https://github.com/bdperkin/findfmt/pull/539))
- [x] **[#540](https://github.com/bdperkin/findfmt/issues/540)** - ci(lint): implement inline linter and
  type-checker suppression auditor (tools/suppression_auditor.py) (Closed: 2026-11-06 via PR
  [#542](https://github.com/bdperkin/findfmt/pull/542))
- [x] **[#359](https://github.com/bdperkin/findfmt/issues/359)** - [Tests] Complete pyproject.toml test
  dependency group and isolate catalog compilation fixture (Closed: 2026-11-06 via PR
  [#543](https://github.com/bdperkin/findfmt/pull/543))
- [x] **[#545](https://github.com/bdperkin/findfmt/issues/545)** - docs(release): document milestone closure
  and roadmap tracking in release checklist (CONTRIBUTING.md, TODO.md) (Closed: 2026-11-06 via PR
  [#547](https://github.com/bdperkin/findfmt/pull/547))
- [x] **[#325](https://github.com/bdperkin/findfmt/issues/325)** - build(deps): verify dependency floors on
  the minimum supported interpreter (Closed: 2026-11-06 via PR
  [#548](https://github.com/bdperkin/findfmt/pull/548))
- [x] **[#468](https://github.com/bdperkin/findfmt/issues/468)** - ci(security): add zizmor static analysis
  for GitHub Actions, Dependabot, and pre-commit configs (Closed: 2026-11-07 via PR
  [#549](https://github.com/bdperkin/findfmt/pull/549))
- [x] **[#475](https://github.com/bdperkin/findfmt/issues/475)** - ci(packaging): verify built sdist/wheel
  with twine check and check-wheel-contents on every PR (Closed: 2026-11-07 via PR
  [#550](https://github.com/bdperkin/findfmt/pull/550))
- [x] **[#358](https://github.com/bdperkin/findfmt/issues/358)** - [Packaging] Expand packaging smoke matrix
  to build and verify sdist installations (Closed: 2026-11-07 via PR
  [#551](https://github.com/bdperkin/findfmt/pull/551))
- [x] **[#360](https://github.com/bdperkin/findfmt/issues/360)** - [CI] Align tool versions across pre-commit
  and uv.lock, and schedule docs linkcheck (Closed: 2026-11-08 via PR
  [#552](https://github.com/bdperkin/findfmt/pull/552))
- [x] **[#344](https://github.com/bdperkin/findfmt/issues/344)** - [Epic] CI Pipeline Determinism, Packaging
  Smoke Tests, and Tooling Alignment (Closed: 2026-11-08 via PR
  [#552](https://github.com/bdperkin/findfmt/pull/552))
- [x] **[#546](https://github.com/bdperkin/findfmt/issues/546)** - ci(release): automatically close matching
  GitHub milestone on release publication (.github/workflows/release.yml) (Closed: 2026-11-08 via PR
  [#554](https://github.com/bdperkin/findfmt/pull/554))
- [x] **[#306](https://github.com/bdperkin/findfmt/issues/306)** - feat(i18n): integrate AI translation
  command into developer tooling (tools/i18n.py translate) (Closed: 2026-11-08 via PR
  [#555](https://github.com/bdperkin/findfmt/pull/555))
- [x] **[#556](https://github.com/bdperkin/findfmt/issues/556)** - docs(agents): analyze codebase and generate
  authoritative AGENTS.md developer and AI agent guide (Closed: 2026-11-08 via PR
  [#557](https://github.com/bdperkin/findfmt/pull/557))
- [x] **[#427](https://github.com/bdperkin/findfmt/issues/427)** - tools(deps): implement local dependency
  resolution matrix runner with failure diagnostics (Closed: 2026-11-08 via PR
  [#558](https://github.com/bdperkin/findfmt/pull/558))
- [x] **[#429](https://github.com/bdperkin/findfmt/issues/429)** - ci(deps): create exhaustive scheduled and
  dispatch dependency resolution matrix workflow (Closed: 2026-11-08 via PR
  [#559](https://github.com/bdperkin/findfmt/pull/559))
- [x] **[#430](https://github.com/bdperkin/findfmt/issues/430)** - docs(deps): document dependency matrix
  testing and bound troubleshooting in contributing guide (Closed: 2026-11-08 via PR
  [#562](https://github.com/bdperkin/findfmt/pull/562))
- [x] **[#425](https://github.com/bdperkin/findfmt/issues/425)** - [Epic] Exhaustive Dependency Resolution
  Matrix Testing via uv in CI and Tooling (Closed: 2026-11-08 via PR
  [#562](https://github.com/bdperkin/findfmt/pull/562))
- [x] **[#307](https://github.com/bdperkin/findfmt/issues/307)** - feat(i18n): evaluate managed localization
  platforms with native AI (POEditor, Crowdin, Localazy) vs local CI automation (Closed: 2026-11-08 via PR
  [#563](https://github.com/bdperkin/findfmt/pull/563))
- [x] **[#308](https://github.com/bdperkin/findfmt/issues/308)** - [Epic] Investigate Open-Source Python AI
  Translators & Automation for GNU gettext .po Files (Closed: 2026-11-08 via PR
  [#563](https://github.com/bdperkin/findfmt/pull/563))
- [x] **[#564](https://github.com/bdperkin/findfmt/issues/564)** - docs(i18n): document end-to-end AI
  translation runbook and locale onboarding steps (Closed: 2026-11-08 via PR
  [#565](https://github.com/bdperkin/findfmt/pull/565))
- [x] **[#566](https://github.com/bdperkin/findfmt/issues/566)** - feat(i18n): add catalog drift/completeness
  pre-commit check and auto-AI translation sync command (Closed: 2026-11-08 via PR
  [#567](https://github.com/bdperkin/findfmt/pull/567))
- [x] **[#349](https://github.com/bdperkin/findfmt/issues/349)** - chore: add a multi-Python local runner
  (evaluate nox, tox, Hatch, uv) (Closed: 2026-11-08 via PR
  [#568](https://github.com/bdperkin/findfmt/pull/568))
- [x] **[#385](https://github.com/bdperkin/findfmt/issues/385)** - [Epic] Packaging Integrity, Release
  Automation & Dependency Verification (Closed: 2026-11-08 via PR
  [#568](https://github.com/bdperkin/findfmt/pull/568))
- [x] **[#215](https://github.com/bdperkin/findfmt/issues/215)** - feat(i18n): add language support for German
  (de) (~133 million) (Closed: 2026-11-09 via PR [#570](https://github.com/bdperkin/findfmt/pull/570))
- [x] **[#222](https://github.com/bdperkin/findfmt/issues/222)** - feat(i18n): add language support for French
  (fr) (~310 million) (Closed: 2026-11-09 via PR [#571](https://github.com/bdperkin/findfmt/pull/571))
- [x] **[#228](https://github.com/bdperkin/findfmt/issues/228)** - feat(i18n): add language support for
  Japanese (ja) (~123 million) (Closed: 2026-11-09 via PR
  [#572](https://github.com/bdperkin/findfmt/pull/572))
- [x] **[#233](https://github.com/bdperkin/findfmt/issues/233)** - ci(docs): configure automated multilingual
  Sphinx documentation builds in CI pipeline (Closed: 2026-11-09 via PR
  [#573](https://github.com/bdperkin/findfmt/pull/573))
- [x] **[#311](https://github.com/bdperkin/findfmt/issues/311)** - refactor(config): investigate consolidating
  standalone repository configuration files into pyproject.toml (Closed: 2026-11-09 as not planned; standalone
  tool configs do not support pyproject.toml)
- [x] **[#474](https://github.com/bdperkin/findfmt/issues/474)** - ci(pre-commit): add gitlint commit-msg hook
  for title/body length and message structure (Closed: 2026-11-09 as not planned; upstream unmaintained,
  local-only, high false-positive rate)
- [x] **[#329](https://github.com/bdperkin/findfmt/issues/329)** - fix(cli): invalid --table-style and other
  domain errors print full tracebacks (Closed: 2026-11-09 via PR
  [#602](https://github.com/bdperkin/findfmt/pull/602))
- [x] **[#460](https://github.com/bdperkin/findfmt/issues/460)** - fix(parsers): read --from-file stdin and
  files as bytes with os.fsdecode (no crash on non-UTF-8 names) (Closed: 2026-11-09 via PR
  [#603](https://github.com/bdperkin/findfmt/pull/603))
- [x] **[#366](https://github.com/bdperkin/findfmt/issues/366)** - [CLI] Validate numeric CLI parameters
  (min=0) and clarify misleading option help descriptions (Closed: 2026-11-09 via PR
  [#604](https://github.com/bdperkin/findfmt/pull/604))
- [x] **[#452](https://github.com/bdperkin/findfmt/issues/452)** - refactor(api): lazy-load main, main\_\* and
  \_ from the package root via module \_\_getattr\_\_ (Closed: 2026-11-09 via PR
  [#605](https://github.com/bdperkin/findfmt/pull/605))
- [x] **[#319](https://github.com/bdperkin/findfmt/issues/319)** - fix(cli): wrapper entry points misparse
  value options; findfilefmt -o x tag truncates a file named "tag" (Closed: 2026-11-09 via PR
  [#606](https://github.com/bdperkin/findfmt/pull/606))
- [x] **[#451](https://github.com/bdperkin/findfmt/issues/451)** - fix(i18n): defer locale initialisation so
  "import findfmt" does not change process locale (Closed: 2026-11-10 via PR
  [#607](https://github.com/bdperkin/findfmt/pull/607))
- [x] **[#453](https://github.com/bdperkin/findfmt/issues/453)** - refactor(cli): move CLI-only modules
  (diagnostics, entrypoints, summary, terminal) under findfmt.cli with compatibility shims (Closed: 2026-11-10
  via PR [#608](https://github.com/bdperkin/findfmt/pull/608))
- [x] **[#324](https://github.com/bdperkin/findfmt/issues/324)** - refactor(api): make "import findfmt"
  side-effect free and decouple the core from the CLI (Closed: 2026-11-10 via #451, #452, and #453)
- [x] **[#609](https://github.com/bdperkin/findfmt/issues/609)** - build(release): automate and validate
  fallback version synchronization across codebase and build tooling (Closed: 2026-11-10 via PR
  [#610](https://github.com/bdperkin/findfmt/pull/610))
- [x] **[#372](https://github.com/bdperkin/findfmt/issues/372)** - [Core] Replace recursive directory
  traversal and size calculation with iterative depth-safe implementations (Closed: 2026-11-10 via PR
  [#612](https://github.com/bdperkin/findfmt/pull/612))
- [x] **[#336](https://github.com/bdperkin/findfmt/issues/336)** - [Epic] Traversal Engine Stability: Unicode
  Sorting, Scandir Leak Prevention, and Deep Tree Recursion Safety (Closed: 2026-11-10 via PR
  [#612](https://github.com/bdperkin/findfmt/pull/612))
- [x] **[#331](https://github.com/bdperkin/findfmt/issues/331)** - perf(cli): TTY output is fully buffered for
  the pager, so nothing streams (Closed: 2026-11-10 via PR
  [#613](https://github.com/bdperkin/findfmt/pull/613))
- [x] **[#342](https://github.com/bdperkin/findfmt/issues/342)** - refactor(cli): pass click.Context
  explicitly instead of walking stack frames; validate TraversalConfig (Closed: 2026-11-11 via PR
  [#615](https://github.com/bdperkin/findfmt/pull/615))
- [x] **[#365](https://github.com/bdperkin/findfmt/issues/365)** - [CLI] Dynamically generate --help-all
  output directly from Click command introspection (Closed: 2026-11-11 via PR
  [#616](https://github.com/bdperkin/findfmt/pull/616))
- [x] **[#346](https://github.com/bdperkin/findfmt/issues/346)** - [Epic] CLI Documentation Accuracy, Dynamic
  --help-all Generation, and Option Validation (Closed: 2026-11-11 via PR
  [#616](https://github.com/bdperkin/findfmt/pull/616))
- [x] **[#618](https://github.com/bdperkin/findfmt/issues/618)** - docs(readme): modernize, deduplicate, and
  categorize README badges in pure Markdown (Closed: 2026-11-11 via PR
  [#619](https://github.com/bdperkin/findfmt/pull/619))
- [x] **[#459](https://github.com/bdperkin/findfmt/issues/459)** - fix(parsers): strip ASCII tree branches and
  the summary trailer in --from-file tree input (Closed: 2026-11-12 via PR
  [#620](https://github.com/bdperkin/findfmt/pull/620))
- [x] **[#461](https://github.com/bdperkin/findfmt/issues/461)** - feat(parsers): add NUL-delimited
  --from-file input mode (-0 / find -print0 compatibility) (Closed: 2026-11-12 via PR
  [#621](https://github.com/bdperkin/findfmt/pull/621))
- [x] **[#463](https://github.com/bdperkin/findfmt/issues/463)** - fix(parsers): confine --from-file paths to
  the traversal root unless explicitly allowed (Closed: 2026-11-12 via PR
  [#622](https://github.com/bdperkin/findfmt/pull/622))
- [x] **[#334](https://github.com/bdperkin/findfmt/issues/334)** - fix(parsers): --from-file mis-parses ASCII
  tree output, crashes on non-UTF-8 stdin, and lacks NUL input (Closed: 2026-11-12 via #459, #460, #461, #462,
  and #463)
- [x] **[#386](https://github.com/bdperkin/findfmt/issues/386)** - [Epic] CLI Architecture, Terminal
  Interactivity & Execution Ergonomics (Closed: 2026-11-12 via PR
  [#622](https://github.com/bdperkin/findfmt/pull/622))
- [x] **[#624](https://github.com/bdperkin/findfmt/issues/624)** - Feature Request: Implement Automatic Job
  Re-Runs via workflow_run (Runner/VM Timeouts) (Closed: 2026-11-12 via PR
  [#637](https://github.com/bdperkin/findfmt/pull/637))
- [x] **[#623](https://github.com/bdperkin/findfmt/issues/623)** - [Task] Investigate and Enforce
  Source-of-Truth (SoT) Synchronization for CLI Help, Configuration Docs, and README (Closed: 2026-11-12 via
  PR [#638](https://github.com/bdperkin/findfmt/pull/638))
- [x] **[#355](https://github.com/bdperkin/findfmt/issues/355)** - [Core] Fix symlink parser handling of
  filenames containing arrow ('->') delimiters (Closed: 2026-11-13 via PR
  [#639](https://github.com/bdperkin/findfmt/pull/639))
- [x] **[#348](https://github.com/bdperkin/findfmt/issues/348)** - [Epic] Core Refactoring & API Hygiene
  Cleanup (Closed: 2026-11-13 via PR [#639](https://github.com/bdperkin/findfmt/pull/639))
- [x] **[#456](https://github.com/bdperkin/findfmt/issues/456)** - feat(config): add a FINDFMT\_\*
  environment-variable configuration layer (Closed: 2026-11-13 via PR
  [#641](https://github.com/bdperkin/findfmt/pull/641))
- [x] **[#457](https://github.com/bdperkin/findfmt/issues/457)** - feat(config): deprecate tree/json/xml
  boolean config keys in favour of format = (Closed: 2026-11-14 via PR
  [#642](https://github.com/bdperkin/findfmt/pull/642))
- [x] **[#455](https://github.com/bdperkin/findfmt/issues/455)** - feat(config): merge user and project config
  layers and discover pyproject.toml up to the VCS root (Closed: 2026-11-14 via PR
  [#643](https://github.com/bdperkin/findfmt/pull/643))
- [x] **[#310](https://github.com/bdperkin/findfmt/issues/310)** - feat(config): provide sample config.toml,
  annotated reference configuration, and --generate-config CLI option (Closed: 2026-11-14 via PR
  [#644](https://github.com/bdperkin/findfmt/pull/644))
- [x] **[#458](https://github.com/bdperkin/findfmt/issues/458)** - feat(config): show value provenance
  (default/config/env/CLI) in --show-config (Closed: 2026-11-14 via PR
  [#645](https://github.com/bdperkin/findfmt/pull/645))
- [x] **[#332](https://github.com/bdperkin/findfmt/issues/332)** - feat(cli): layered config precedence (user
  < project < env < CLI) and remove format booleans from config (Closed: 2026-11-14 via PR
  [#645](https://github.com/bdperkin/findfmt/pull/645))
- [x] **[#340](https://github.com/bdperkin/findfmt/issues/340)** - feat(cli): improve config validation
  diagnostics (all errors, did-you-mean, reprs, alias collisions) (Closed: 2026-11-14 via PR
  [#646](https://github.com/bdperkin/findfmt/pull/646))
- [x] **[#381](https://github.com/bdperkin/findfmt/issues/381)** - [Epic] Configuration Architecture: Layered
  Precedence, Schemas & Validation Diagnostics (Closed: 2026-11-14 via PR
  [#646](https://github.com/bdperkin/findfmt/pull/646))
- [x] **[#292](https://github.com/bdperkin/findfmt/issues/292)** - refactor(types): resolve Ty
  truthiness-test-of-none-union diagnostics to upgrade past v0.0.84 (Closed: 2026-11-15 via PR
  [#513](https://github.com/bdperkin/findfmt/pull/513) and PR
  [#649](https://github.com/bdperkin/findfmt/pull/649))
- [x] **[#302](https://github.com/bdperkin/findfmt/issues/302)** - feat(docs): replace top-left Sphinx sidebar
  logo with high-resolution square icon (Closed: 2026-11-15 via PR
  [#650](https://github.com/bdperkin/findfmt/pull/650) and PR
  [#651](https://github.com/bdperkin/findfmt/pull/651))
- [x] **[#312](https://github.com/bdperkin/findfmt/issues/312)** - docs(readme): audit and expand high-value
  status, security, and metadata badges in README and documentation header (Closed: 2026-11-15 via PR
  [#652](https://github.com/bdperkin/findfmt/pull/652))
- [x] **[#313](https://github.com/bdperkin/findfmt/issues/313)** - chore(pre-commit): configure yamlfix
  formatting rules in pyproject.toml (Closed: 2026-11-15 via PR
  [#653](https://github.com/bdperkin/findfmt/pull/653))
- [x] **[#574](https://github.com/bdperkin/findfmt/issues/574)** - feat(docs): display representative country
  flag icons in the multilingual documentation language switcher (Closed: 2026-11-15 via PR
  [#657](https://github.com/bdperkin/findfmt/pull/657))
- [x] **[#309](https://github.com/bdperkin/findfmt/issues/309)** - feat(docs): investigate expandable
  hierarchical heading navigation in Sphinx left sidebar (Closed: 2026-11-15 via PR
  [#658](https://github.com/bdperkin/findfmt/pull/658))
- [x] **[#379](https://github.com/bdperkin/findfmt/issues/379)** - [Epic] Documentation Architecture, Sphinx
  Navigation & Project Branding (Closed: 2026-11-15 via PR
  [#658](https://github.com/bdperkin/findfmt/pull/658))
- [x] **[#314](https://github.com/bdperkin/findfmt/issues/314)** - refactor(lint): standardize line length
  limit to 110 columns across all linters, checkers, and formatters (Closed: 2026-11-15 via PR
  [#659](https://github.com/bdperkin/findfmt/pull/659))
- [x] **[#470](https://github.com/bdperkin/findfmt/issues/470)** - ci(pre-commit): add check-jsonschema hooks
  to validate workflows, Dependabot, issue forms, and Codecov config (Closed: 2026-11-16 via PR
  [#662](https://github.com/bdperkin/findfmt/pull/662))
- [x] **[#472](https://github.com/bdperkin/findfmt/issues/472)** - ci(markdown): run mdformat with
  frontmatter, gfm (incl. tables), and ruff plugins everywhere it is invoked (Closed: 2026-11-16 via PR
  [#664](https://github.com/bdperkin/findfmt/pull/664))
- [x] **[#628](https://github.com/bdperkin/findfmt/issues/628)** - Evaluate and Integrate CodeRabbit AI
  Reviewer (Closed: 2026-11-16 via PR [#666](https://github.com/bdperkin/findfmt/pull/666))
- [x] **[#629](https://github.com/bdperkin/findfmt/issues/629)** - Configure Renovate for Python and Action
  Dependency Management (Closed: 2026-11-17)
- [x] **[#630](https://github.com/bdperkin/findfmt/issues/630)** - Set Up Mergify for Automated PR Queue &
  Merge Triggers (Closed: 2026-11-17 via PR [#677](https://github.com/bdperkin/findfmt/pull/677))
- [x] **[#471](https://github.com/bdperkin/findfmt/issues/471)** - ci(pre-commit): enable check-hooks-apply
  and manual-stage identity meta hooks (Closed: 2026-11-17 via PR
  [#678](https://github.com/bdperkin/findfmt/pull/678))
- [x] **[#380](https://github.com/bdperkin/findfmt/issues/380)** - [Epic] Developer Tooling, Static Analysis &
  Linting Standardization (Closed: 2026-11-17 via PR [#678](https://github.com/bdperkin/findfmt/pull/678))
- [x] **[#631](https://github.com/bdperkin/findfmt/issues/631)** - Implement PR Size Labeler (Closed:
  2026-11-17 via PR [#681](https://github.com/bdperkin/findfmt/pull/681))
- [x] **[#626](https://github.com/bdperkin/findfmt/issues/626)** - [Epic] Tier-1 Workflow & Quality Automation
  Apps (Closed: 2026-11-17 via PR [#681](https://github.com/bdperkin/findfmt/pull/681))
- [x] **[#632](https://github.com/bdperkin/findfmt/issues/632)** - Implement Release Drafter & Conventional
  Commits (Closed: 2026-11-18 via PR [#683](https://github.com/bdperkin/findfmt/pull/683))
- [x] **[#633](https://github.com/bdperkin/findfmt/issues/633)** - Set Up ReadTheDocs / Documentation Preview
  Deployments (Closed: 2026-11-18 via PR [#684](https://github.com/bdperkin/findfmt/pull/684))
- [x] **[#634](https://github.com/bdperkin/findfmt/issues/634)** - Configure Stale Issue and PR Lifecycle
  Management (Closed: 2026-11-18 via PR [#685](https://github.com/bdperkin/findfmt/pull/685))
- [x] **[#635](https://github.com/bdperkin/findfmt/issues/635)** - Automate Contributor Onboarding with
  Welcome App (Closed: 2026-11-18 via PR [#686](https://github.com/bdperkin/findfmt/pull/686))
- [x] **[#627](https://github.com/bdperkin/findfmt/issues/627)** - [Epic] Tier-2 Community, Release &
  Documentation Automation Apps (Closed: 2026-11-18 via PR
  [#686](https://github.com/bdperkin/findfmt/pull/686))
- [x] **[#625](https://github.com/bdperkin/findfmt/issues/625)** - [Epic] GitHub Marketplace Apps Evaluation &
  Integration (Closed: 2026-11-18 via PR [#686](https://github.com/bdperkin/findfmt/pull/686))
- [x] **[#579](https://github.com/bdperkin/findfmt/issues/579)** - docs(license): audit MIT license
  compatibility and configure cargo-deny / cargo-about for Rust crate dependencies (Closed: 2026-11-19 via PR
  [#688](https://github.com/bdperkin/findfmt/pull/688))
- [x] **[#689](https://github.com/bdperkin/findfmt/issues/689)** - ci(workflows): enable fail-fast on OS
  matrices and guard auto-retry against deterministic failures (Closed: 2026-11-19 via PR
  [#690](https://github.com/bdperkin/findfmt/pull/690))
- [x] **[#692](https://github.com/bdperkin/findfmt/issues/692)** - ci(workflows): skip PR Title Lint on
  temporary Mergify merge-queue draft PRs (Closed: 2026-11-19 via PR
  [#693](https://github.com/bdperkin/findfmt/pull/693))
- [x] **[#577](https://github.com/bdperkin/findfmt/issues/577)** - build(rust): initialize findfmt_rs PyO3
  crate and configure hatch-maturin-build in pyproject.toml (Closed: 2026-11-19 via PR
  [#697](https://github.com/bdperkin/findfmt/pull/697))
- [x] **[#578](https://github.com/bdperkin/findfmt/issues/578)** - feat(core): implement src/findfmt/core.py
  and \_fallback.py runtime dispatch gateway for findfmt.\_rust_ext (Closed: 2026-11-20 via PR
  [#698](https://github.com/bdperkin/findfmt/pull/698))
- [x] **[#580](https://github.com/bdperkin/findfmt/issues/580)** - docs(contributing): update CONTRIBUTING.md,
  AGENTS.md, README.md, and Sphinx docs with hybrid Python-Rust developer setup and architecture FAQ (Closed:
  2026-11-20 via PR [#699](https://github.com/bdperkin/findfmt/pull/699))
- [x] **[#576](https://github.com/bdperkin/findfmt/issues/576)** - [Epic] Hybrid Python-Rust Foundation:
  findfmt_rs Crate, hatch-maturin-build & Fallback Architecture (Closed: 2026-11-20 via PR
  [#699](https://github.com/bdperkin/findfmt/pull/699))
- [x] **[#586](https://github.com/bdperkin/findfmt/issues/586)** - perf(benchmark): extend tools/benchmark.py
  to compare Rust (\_rust_ext) vs. pure-Python (\_fallback) throughput and memory (Closed: 2026-11-22 via PR
  [#702](https://github.com/bdperkin/findfmt/pull/702))
- [x] **[#583](https://github.com/bdperkin/findfmt/issues/583)** - perf(rust): port magic-byte sniffing,
  shebang extraction, and FIFO-safe file classification to findfmt_rs (Closed: 2026-11-22 via PR
  [#704](https://github.com/bdperkin/findfmt/pull/704))
- [x] **[#584](https://github.com/bdperkin/findfmt/issues/584)** - test(parity): create parameterized pytest
  parity suite (tests/test_parity.py) comparing findfmt.\_rust_ext and \_fallback (Closed: 2026-11-23 via PR
  [#705](https://github.com/bdperkin/findfmt/pull/705))
- [x] **[#585](https://github.com/bdperkin/findfmt/issues/585)** - test(fuzz): extend ClusterFuzzLite and add
  cargo-fuzz / proptest targets for findfmt_rs traversal and classification (Closed: 2026-11-23 via PR
  [#706](https://github.com/bdperkin/findfmt/pull/706))
- [x] **[#582](https://github.com/bdperkin/findfmt/issues/582)** - perf(rust): implement gitignore-aware
  directory walker in findfmt_rs mirroring src/findfmt/traversal/ (Closed: 2026-11-23 via PR
  [#707](https://github.com/bdperkin/findfmt/pull/707))
- [x] **[#581](https://github.com/bdperkin/findfmt/issues/581)** - [Epic] Rust Core Engine (findfmt_rs):
  Directory Traversal, Classification, Parity Verification & Fuzzing (Closed: 2026-11-23 via PR
  [#709](https://github.com/bdperkin/findfmt/pull/709))
- [x] **[#727](https://github.com/bdperkin/findfmt/issues/727)** - Evaluate & Integrate Pre-commit Stage 9
  Candidate: Official Vale Prose Linter Hook (vale-cli/vale) (Closed: 2026-11-24 via PR
  [#728](https://github.com/bdperkin/findfmt/pull/728))
- [x] **[#588](https://github.com/bdperkin/findfmt/issues/588)** - chore(lint): integrate cargo fmt, cargo
  clippy, and cargo check into tools/verify_quality.py alongside ruff and ty (Closed: 2026-11-24 via PR
  [#732](https://github.com/bdperkin/findfmt/pull/732))
- [x] **[#729](https://github.com/bdperkin/findfmt/issues/729)** - ci(matrix): trim macOS/Windows test-matrix
  to Python 3.11/3.15 and add Swatinem/rust-cache (Closed: 2026-11-24 via PR
  [#733](https://github.com/bdperkin/findfmt/pull/733))
- [x] **[#730](https://github.com/bdperkin/findfmt/issues/730)** - ci(workflows): add Linux-only Draft PR fast
  path and enable CodeRabbit reviews on drafts (Closed: 2026-11-24 via PR
  [#734](https://github.com/bdperkin/findfmt/pull/734))
- [x] **[#589](https://github.com/bdperkin/findfmt/issues/589)** - feat(a11y): verify terminal output
  readability, NO_COLOR/TERM=dumb compliance, and localized diagnostics across Rust/Python boundaries (Closed:
  2026-11-24 via PR [#735](https://github.com/bdperkin/findfmt/pull/735))
- [x] **[#591](https://github.com/bdperkin/findfmt/issues/591)** - ci(pre-commit): add cargo-fmt,
  cargo-clippy, and cargo-check hooks to .pre-commit-config.yaml (Closed: 2026-11-24 via PR
  [#736](https://github.com/bdperkin/findfmt/pull/736))
- [x] **[#716](https://github.com/bdperkin/findfmt/issues/716)** - Evaluate Pre-commit Stage 1: Pre-commit
  Meta & Core Repository Hygiene (Closed: 2026-11-25 via PR
  [#737](https://github.com/bdperkin/findfmt/pull/737))
- [x] **[#717](https://github.com/bdperkin/findfmt/issues/717)** - Evaluate Pre-commit Stage 2: Python
  Packaging, Lockfiles & Project Config (Closed: 2026-11-25 via PR
  [#738](https://github.com/bdperkin/findfmt/pull/738))
- [x] **[#718](https://github.com/bdperkin/findfmt/issues/718)** - Evaluate Pre-commit Stage 3: Python
  Auto-Formatters & Code Modifiers (Closed: 2026-11-25 via PR
  [#739](https://github.com/bdperkin/findfmt/pull/739))
- [x] **[#719](https://github.com/bdperkin/findfmt/issues/719)** - Evaluate Pre-commit Stage 4: Python Type
  Checking, Dependencies & Static Quality Analysis (Closed: 2026-11-25 via PR
  [#740](https://github.com/bdperkin/findfmt/pull/740))
- [x] **[#720](https://github.com/bdperkin/findfmt/issues/720)** - Evaluate Pre-commit Stage 5: YAML, JSON
  Schemas & HTML Templates (Closed: 2026-11-25 via PR [#743](https://github.com/bdperkin/findfmt/pull/743))
- [x] **[#721](https://github.com/bdperkin/findfmt/issues/721)** - Evaluate Pre-commit Stage 6: Documentation
  (Markdown & reStructuredText) (Closed: 2026-11-25 via PR
  [#744](https://github.com/bdperkin/findfmt/pull/744))
- [x] **[#722](https://github.com/bdperkin/findfmt/issues/722)** - Evaluate Pre-commit Stage 7: Shell Scripts,
  Docker & CI/CD Workflows (Closed: 2026-11-25 via PR [#745](https://github.com/bdperkin/findfmt/pull/745))
- [x] **[#723](https://github.com/bdperkin/findfmt/issues/723)** - Evaluate Pre-commit Stage 8: Security,
  Secrets & Multi-Language Static Analysis (Closed: 2026-11-25 via PR
  [#746](https://github.com/bdperkin/findfmt/pull/746))
- [x] **[#724](https://github.com/bdperkin/findfmt/issues/724)** - Evaluate Pre-commit Stage 9: Spelling,
  Inclusive Language, EditorConfig & Commit Messages (Closed: 2026-11-25 via PR
  [#747](https://github.com/bdperkin/findfmt/pull/747))
- [x] **[#725](https://github.com/bdperkin/findfmt/issues/725)** - Evaluate Pre-commit Stage 4 Candidate:
  Local Pylint Duplicate Code Checker (R0801) (Closed: 2026-11-25 via PR
  [#753](https://github.com/bdperkin/findfmt/pull/753))
- [x] **[#715](https://github.com/bdperkin/findfmt/issues/715)** - Epic: Evaluate Pre-Commit Hook Pipeline
  Candidates (Closed: 2026-11-25 via PR [#753](https://github.com/bdperkin/findfmt/pull/753))
- [x] **[#741](https://github.com/bdperkin/findfmt/issues/741)** - ci(pre-commit): standardize and enforce
  sequence sorting and mapping key order in .pre-commit-config.yaml (Closed: 2026-11-25 via PR
  [#754](https://github.com/bdperkin/findfmt/pull/754))
- [x] **[#748](https://github.com/bdperkin/findfmt/issues/748)** - ci(pre-commit): enforce descriptive hook
  `name:` fields, repo header comments, and inline rationales in `.pre-commit-config.yaml` (Closed: 2026-11-25
  via PR [#755](https://github.com/bdperkin/findfmt/pull/755))
- [x] **[#590](https://github.com/bdperkin/findfmt/issues/590)** - test(coverage): configure dual Python
  (pytest-cov) and Rust (cargo-llvm-cov / cargo-tarpaulin) coverage reporting for Codecov (Closed: 2026-11-26
  via PR [#756](https://github.com/bdperkin/findfmt/pull/756))
- [x] **[#749](https://github.com/bdperkin/findfmt/issues/749)** - ci(quality): enforce parity between
  `.pre-commit-config.yaml` hooks and `tools/quality_steps.py` with mapping and allow/skip tests (Closed:
  2026-11-30 via PR [#766](https://github.com/bdperkin/findfmt/pull/766))
- [x] **[#767](https://github.com/bdperkin/findfmt/issues/767)** - ci(codecov): fix incomplete Codecov
  reporting for Flags, Components, and Test Analytics (Closed: 2026-11-30 via PR
  [#769](https://github.com/bdperkin/findfmt/pull/769))
- [x] **[#761](https://github.com/bdperkin/findfmt/issues/761)** - chore(rust): evaluate and adopt Rust-native
  code quality, formatting, linting, and dependency hygiene tooling (Closed: 2026-11-30 via PR
  [#774](https://github.com/bdperkin/findfmt/pull/774))
- [x] **[#762](https://github.com/bdperkin/findfmt/issues/762)** - chore(lint): expand vulture, xenon, and
  interrogate static analysis scope to include tools/ (Closed: 2026-11-30 via PR
  [#775](https://github.com/bdperkin/findfmt/pull/775))
- [x] **[#731](https://github.com/bdperkin/findfmt/issues/731)** - ci(mergify): evaluate single ci-gate fan-in
  status check and two-tier merge queue (Closed: 2026-11-30 via PR
  [#776](https://github.com/bdperkin/findfmt/pull/776))
- [x] **[#587](https://github.com/bdperkin/findfmt/issues/587)** - [Epic] Hybrid Quality Assurance: Unified
  Python/Rust Static Analysis, Dual Code Coverage & Pre-Commit Automation (Closed: 2026-11-30 via PR
  [#776](https://github.com/bdperkin/findfmt/pull/776))
- [x] **[#593](https://github.com/bdperkin/findfmt/issues/593)** - build(docker): update multi-stage
  Dockerfile and container smoke tests for hybrid uv + rustup wheel builds (Closed: 2026-12-01 via PR
  [#808](https://github.com/bdperkin/findfmt/pull/808))
- [x] **[#594](https://github.com/bdperkin/findfmt/issues/594)** - chore(tools): extend
  suppression_auditor.py, line_linter.py, and smoke_wheel.py for Rust (.rs) source files and native wheels
  (Closed: 2026-12-01 via PR [#809](https://github.com/bdperkin/findfmt/pull/809))
- [x] **[#592](https://github.com/bdperkin/findfmt/issues/592)** - [Epic] Hybrid Containerization & Maintainer
  Tooling: Multi-Stage uv+Rust Dockerfile & Cross-Language Audit Scripts (Closed: 2026-12-01 via PR
  [#809](https://github.com/bdperkin/findfmt/pull/809))
- [x] **[#742](https://github.com/bdperkin/findfmt/issues/742)** - chore(config): evaluate schema-aware
  auto-sorting fixers and unit-test enforcement across repository configs (Closed: 2026-12-01 via PR
  [#817](https://github.com/bdperkin/findfmt/pull/817))
- [x] **[#751](https://github.com/bdperkin/findfmt/issues/751)** - chore(config): evaluate consolidating
  standalone tool configs into `pyproject.toml` and `Cargo.toml` (Closed: 2026-12-01 via PR
  [#819](https://github.com/bdperkin/findfmt/pull/819))
- [x] **[#807](https://github.com/bdperkin/findfmt/issues/807)** - refactor(ci): evaluate extracting embedded
  shell commands into standalone scripts under tools/ (Closed: 2026-12-01 via PR
  [#822](https://github.com/bdperkin/findfmt/pull/822))
- [x] **[#815](https://github.com/bdperkin/findfmt/issues/815)** - sec(packaging): enforce offline
  --require-hashes installation in container_install_wheel.sh and ci_packaging_smoke.sh (`#87`-`#91`) (Closed:
  2026-12-01 via PR [#823](https://github.com/bdperkin/findfmt/pull/823))
- [x] **[#597](https://github.com/bdperkin/findfmt/issues/597)** - sec(ci): integrate cargo-audit, cargo-deny,
  pip-audit, and Dependabot Cargo ecosystem updates into CI workflows (Closed: 2026-12-02 via PR
  [#826](https://github.com/bdperkin/findfmt/pull/826))
- [x] **[#821](https://github.com/bdperkin/findfmt/issues/821)** - ci(release-drafter): migrate
  .github/release-drafter.yml from deprecated v7 labels fields to when and semver-increment (Closed:
  2026-12-02 via PR [#827](https://github.com/bdperkin/findfmt/pull/827))
- [x] **[#596](https://github.com/bdperkin/findfmt/issues/596)** - ci(matrix): update .github/workflows/ci.yml
  to test both compiled Rust extension and pure-Python fallback (HATCH_MATURIN_DISABLE=1) across OS matrix
  (Closed: 2026-12-02 via PR [#829](https://github.com/bdperkin/findfmt/pull/829))
- [x] **[#828](https://github.com/bdperkin/findfmt/issues/828)** - ci(workflows): migrate docs-preview.yml and
  welcome.yml off pull_request_target (Closed: 2026-12-02 via PR
  [#830](https://github.com/bdperkin/findfmt/pull/830))
- [x] **[#750](https://github.com/bdperkin/findfmt/issues/750)** - Evaluate dedicated GitHub Actions
  counterparts for implemented pre-commit hooks (Closed: 2026-12-03 via PR
  [#831](https://github.com/bdperkin/findfmt/pull/831))
- [x] **[#770](https://github.com/bdperkin/findfmt/issues/770)** - docs(rust): generate Sphinx API docs for
  PyO3 findfmt.\_rust_ext on GitHub Pages and Read the Docs (Closed: 2026-12-03 via PR
  [#832](https://github.com/bdperkin/findfmt/pull/832))
- [x] **[#771](https://github.com/bdperkin/findfmt/issues/771)** - ci(workflows): decompose monolithic GitHub
  workflows and extract embedded Python scripts (Closed: 2026-12-03 via PR
  [#835](https://github.com/bdperkin/findfmt/pull/835))
- [x] **[#818](https://github.com/bdperkin/findfmt/issues/818)** - sec(ci): integrate Trivy security scanner
  for vulnerability, IaC, container, and SBOM scanning (Closed: 2026-12-03 via PR
  [#836](https://github.com/bdperkin/findfmt/pull/836))
- [x] **[#820](https://github.com/bdperkin/findfmt/issues/820)** - ci(workflows): harden GITHUB_TOKEN API
  rate-limit resilience and expand auto-retry.yml coverage (Closed: 2026-12-04 via PR
  [#837](https://github.com/bdperkin/findfmt/pull/837))
- [x] **[#598](https://github.com/bdperkin/findfmt/issues/598)** - ci(release): configure PyO3/maturin-action
  cross-platform wheel matrix and pure-Python sdist/fallback publishing in .github/workflows/release.yml
  (Closed: 2026-12-04 via PR [#839](https://github.com/bdperkin/findfmt/pull/839))
- [x] **[#773](https://github.com/bdperkin/findfmt/issues/773)** - chore(rust): remove unused ignore crate
  dependency and regenerate THIRD_PARTY_LICENSES.md (Closed: 2026-12-04 via PR
  [#840](https://github.com/bdperkin/findfmt/pull/840))
- [x] **[#595](https://github.com/bdperkin/findfmt/issues/595)** - [Epic] Hybrid CI/CD & Release Pipeline:
  Dual Backend Matrix, Rust Supply-Chain Security & Multi-Platform Maturin Wheels (Closed: 2026-12-04 via PR
  [#840](https://github.com/bdperkin/findfmt/pull/840))
- [x] **[#841](https://github.com/bdperkin/findfmt/issues/841)** - fix(release): sync
  findfmt_rs/fuzz/Cargo.lock in verify_release_version.py, harden auto_retry.py rerun 5xx backoff, and align
  cliff.toml parsers (Closed: 2026-12-04 via PR [#847](https://github.com/bdperkin/findfmt/pull/847))
- [x] **[#842](https://github.com/bdperkin/findfmt/issues/842)** - docs(packaging): align README and
  installation/architecture guides with v1.4.4 pure-Python fallback wheels and self-building Dockerfile
  (Closed: 2026-12-04 via PR [#848](https://github.com/bdperkin/findfmt/pull/848))
- [x] **[#112](https://github.com/bdperkin/findfmt/issues/112)** - feat(classifier): support optional
  mimetypes backend for fast extension-based classification (Closed: 2026-12-05 via PR
  [#852](https://github.com/bdperkin/findfmt/pull/852))
- [x] **[#113](https://github.com/bdperkin/findfmt/issues/113)** - feat(classifier): support optional filetype
  backend for fast magic number signature inspection (Closed: 2026-12-05 via PR
  [#853](https://github.com/bdperkin/findfmt/pull/853))
- [x] **[#114](https://github.com/bdperkin/findfmt/issues/114)** - feat(classifier): support optional
  puremagic backend for deep magic signature analysis (Closed: 2026-12-06 via PR
  [#854](https://github.com/bdperkin/findfmt/pull/854))
- [x] **[#810](https://github.com/bdperkin/findfmt/issues/810)** - feat(classifier): support optional
  mime_guess Rust backend for zero-dependency fast extension lookup (Closed: 2026-12-06 via PR
  [#855](https://github.com/bdperkin/findfmt/pull/855))
- [x] **[#811](https://github.com/bdperkin/findfmt/issues/811)** - feat(classifier): support optional infer
  Rust backend for rapid magic-number inspection (Closed: 2026-12-06 via PR
  [#857](https://github.com/bdperkin/findfmt/pull/857))
- [x] **[#813](https://github.com/bdperkin/findfmt/issues/813)** - feat(classifier): support optional
  tree_magic_mini Rust backend for subclass-aware MIME hierarchy detection (Closed: 2026-12-07 via PR
  [#861](https://github.com/bdperkin/findfmt/pull/861))
- [x] **[#812](https://github.com/bdperkin/findfmt/issues/812)** - feat(classifier): support optional
  file-format and/or mimetype-detector Rust backend for comprehensive magic analysis (Closed: 2026-12-07 via
  PR [#872](https://github.com/bdperkin/findfmt/pull/872))
- [x] **[#814](https://github.com/bdperkin/findfmt/issues/814)** - feat(classifier): support optional magika
  Rust backend for AI-powered text and code content detection (Closed: 2026-12-07 via PR
  [#875](https://github.com/bdperkin/findfmt/pull/875))
- [x] **[#382](https://github.com/bdperkin/findfmt/issues/382)** - [Epic] Pluggable Content Classification
  Engines & MIME Inspection Backends (Closed: 2026-12-07 via PR
  [#875](https://github.com/bdperkin/findfmt/pull/875))
- [x] **[#876](https://github.com/bdperkin/findfmt/issues/876)** - sec(scorecard): scope time-bounded
  osv-scanner.toml ignore for transitive macOS paste advisory (RUSTSEC-2024-0436) (Closed: 2026-12-08 via PR
  [#877](https://github.com/bdperkin/findfmt/pull/877))

______________________________________________________________________

## 2. Prioritized Open Implementation Roadmap

Note: Sorted strictly by Value:Effort ratio (highest ROI first), independent of milestone or epic ordering.
Value weights High=5, Medium=3, Low=1; effort weights S=1, M=2, L=4, XL=8. Buckets are ROI bands: Quick Wins
\>= 2.5, Core Deliverables 0.75-2.5, Backlog < 0.75. Ties break by milestone, then issue number. Decomposed
tracking issues are listed in Section 3 and are delivered through their sub-issues. Respect `Blocked by` links
when picking up work.

### 2.1. High Priority / Quick Wins

- [ ] **[#805](https://github.com/bdperkin/findfmt/issues/805)** - chore(release): execute pre-v1.6
  pre-localization Go/No-Go verification pass across quality, parity, packaging, docs, and i18n *(Epic:
  [[Epic] Pre-v1.6 Contract Stability, i18n Pipeline Audit, Packaging & Release Readiness](https://github.com/bdperkin/findfmt/issues/801)
  | Milestone: v1.5.6)* - **Value:** High | **Effort:** S - **Rationale:** Serves as the final pre-v1.6
  (`v1.5.6`) milestone gate after all sibling analysis, hardening, modularity, fuzzing, and doc/i18n issues
  close, certifying readiness for `v1.5.6` release and v1.6.x localizations. Blocked by
  [#781](https://github.com/bdperkin/findfmt/issues/781),
  [#785](https://github.com/bdperkin/findfmt/issues/785),
  [#788](https://github.com/bdperkin/findfmt/issues/788),
  [#792](https://github.com/bdperkin/findfmt/issues/792),
  [#798](https://github.com/bdperkin/findfmt/issues/798),
  [#802](https://github.com/bdperkin/findfmt/issues/802),
  [#803](https://github.com/bdperkin/findfmt/issues/803),
  [#804](https://github.com/bdperkin/findfmt/issues/804),
  [#862](https://github.com/bdperkin/findfmt/issues/862).

- [ ] **[#833](https://github.com/bdperkin/findfmt/issues/833)** - test(tools): organize tools/ maintainer
  script unit tests into tests/unit/test_tools/ *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.2)* - **Value:** Medium | **Effort:** S - **Rationale:** Mechanical `git mv` of
  `tools/*.py` maintainer script unit tests into `tests/unit/test_tools/`, unblocking
  [#834](https://github.com/bdperkin/findfmt/issues/834) and clean in-place test splits in
  [#796](https://github.com/bdperkin/findfmt/issues/796) and
  [#797](https://github.com/bdperkin/findfmt/issues/797).

- [ ] **[#865](https://github.com/bdperkin/findfmt/issues/865)** - sec(scorecard): migrate main classic branch
  protection to GitHub Repository Rulesets (Branch-Protection) *(Epic:
  [[Epic] OpenSSF Scorecard Hardening: Signed Releases, Repository Rulesets & Best Practices Silver](https://github.com/bdperkin/findfmt/issues/862)
  | Milestone: v1.5.5)* - **Value:** Medium | **Effort:** S - **Rationale:** Migrates `main` from classic
  branch protection to GitHub Repository Rulesets so OpenSSF Scorecard's default `GITHUB_TOKEN` can evaluate
  `Branch-Protection` without `-1` internal errors.

- [ ] **[#448](https://github.com/bdperkin/findfmt/issues/448)** - docs(i18n): decide the terminal BiDi
  rendering strategy (implicit terminal vs python-bidi vs none) *(Epic:
  [[Epic] i18n Platform Infrastructure: RTL/BiDi Rendering & Multilingual Documentation Builds](https://github.com/bdperkin/findfmt/issues/276)
  | Parent: [#229](https://github.com/bdperkin/findfmt/issues/229) | Milestone: v1.6.0)* - **Value:** Medium |
  **Effort:** S - **Rationale:** Cheap decision that de-risks all RTL work before Urdu/Arabic catalogs.

- [ ] **[#450](https://github.com/bdperkin/findfmt/issues/450)** - test(i18n): add RTL rendering fixtures and
  snapshot tests for ar, he, and fa *(Epic:
  [[Epic] i18n Platform Infrastructure: RTL/BiDi Rendering & Multilingual Documentation Builds](https://github.com/bdperkin/findfmt/issues/276)
  | Parent: [#229](https://github.com/bdperkin/findfmt/issues/229) | Milestone: v1.6.1)* - **Value:** Medium |
  **Effort:** S - **Rationale:** Locks in RTL behaviour cheaply; guards the Urdu/Arabic releases. Blocked by
  [#448](https://github.com/bdperkin/findfmt/issues/448),
  [#449](https://github.com/bdperkin/findfmt/issues/449).

- [ ] **[#864](https://github.com/bdperkin/findfmt/issues/864)** - sec(scorecard): enable immutable releases,
  artifact attestations, and SLSA provenance for GitHub Releases (Signed-Releases) *(Epic:
  [[Epic] OpenSSF Scorecard Hardening: Signed Releases, Repository Rulesets & Best Practices Silver](https://github.com/bdperkin/findfmt/issues/862)
  | Milestone: v1.5.1)* - **Value:** High | **Effort:** M - **Rationale:** Enables GitHub Immutable Releases,
  `actions/attest` provenance, and SLSA/checksum assets on wheel/sdist uploads in `v1.5.1` so OpenSSF
  Scorecard's 5-release `Signed-Releases` window reaches `10/10` across `v1.5.1`-`v1.5.5` ahead of `v1.6.0`.

- [ ] **[#782](https://github.com/bdperkin/findfmt/issues/782)** - chore(audit): execute comprehensive hybrid
  Python/Rust architectural, quality, UX, and backlog audit *(Epic:
  [[Epic] Core Architecture, Backend Parity & Performance Optimization Audit (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/781)
  | Milestone: v1.5.3)* - **Value:** High | **Effort:** M - **Rationale:** Establishes an evidence-based
  architectural, reliability, security, performance, UX, and maintainability audit across the full hybrid
  codebase ahead of v1.6.x localizations.

- [ ] **[#783](https://github.com/bdperkin/findfmt/issues/783)** - test(parity): audit behavioral, edge-case,
  and fallback parity between findfmt_rs and \_fallback.py *(Epic:
  [[Epic] Core Architecture, Backend Parity & Performance Optimization Audit (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/781)
  | Milestone: v1.5.3)* - **Value:** High | **Effort:** M - **Rationale:** Eliminates subtle behavioral or
  error-handling drift between the compiled PyO3 Rust engine and pure-Python fallback before freezing
  functional behavior.

- [ ] **[#786](https://github.com/bdperkin/findfmt/issues/786)** - sec(audit): perform comprehensive
  application, FFI, parser, formatter, and supply-chain security audit *(Epic:
  [[Epic] Security Hardening & 100% Python/Rust Coverage Assurance (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/785)
  | Milestone: v1.5.4)* - **Value:** High | **Effort:** M - **Rationale:** Audits every untrusted filesystem,
  FFI, parser, formatter, config, and maintainer-tooling boundary before freezing functional code for v1.6.x
  localizations.

- [ ] **[#789](https://github.com/bdperkin/findfmt/issues/789)** - test(fuzz): harden Rust cargo-fuzz targets
  and differential Python-Rust proptest suites in findfmt_rs *(Epic:
  [[Epic] Adversarial Fuzzing & Property-Based Testing Hardening (Rust & Python)](https://github.com/bdperkin/findfmt/issues/788)
  | Milestone: v1.5.4)* - **Value:** High | **Effort:** M - **Rationale:** Hardens native Rust byte
  classification, shebang parsing, gitignore matching, and differential Python-Rust parity invariants against
  panics and hangs.

- [ ] **[#802](https://github.com/bdperkin/findfmt/issues/802)** - refactor(api): conduct pre-localization
  public Python API, CLI flag, config schema, and exit-code contract review *(Epic:
  [[Epic] Pre-v1.6 Contract Stability, i18n Pipeline Audit, Packaging & Release Readiness](https://github.com/bdperkin/findfmt/issues/801)
  | Milestone: v1.5.5)* - **Value:** High | **Effort:** M - **Rationale:** Stabilizes public API signatures,
  CLI flags, config keys, and output schemas in `v1.5.5` before translating CLI help/diagnostics in v1.6.x and
  routes v2.0 breaking items to Epic #350.

- [ ] **[#803](https://github.com/bdperkin/findfmt/issues/803)** - feat(i18n): audit gettext string wrapping,
  placeholder/pluralization safety, catalog integrity, and CLI help prose *(Epic:
  [[Epic] Pre-v1.6 Contract Stability, i18n Pipeline Audit, Packaging & Release Readiness](https://github.com/bdperkin/findfmt/issues/801)
  | Milestone: v1.5.6)* - **Value:** High | **Effort:** M - **Rationale:** Directly gates the v1.6.x-v1.7.0
  localization milestones by ensuring every user-facing CLI/diagnostic string is safely wrapped, pluralized,
  and extracted first. Blocked by [#793](https://github.com/bdperkin/findfmt/issues/793),
  [#794](https://github.com/bdperkin/findfmt/issues/794),
  [#802](https://github.com/bdperkin/findfmt/issues/802).

### 2.2. Medium Priority / Core Deliverables

- [ ] **[#795](https://github.com/bdperkin/findfmt/issues/795)** - refactor(tools): decompose tools/
  maintainer scripts exceeding the 350-line operational ceiling *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.2)* - **Value:** Medium | **Effort:** M - **Rationale:** Splits the 8 oversized maintainer
  scripts in tools/ (including i18n.py, i18n_benchmark.py, and suppression_auditor.py ahead of v1.6.x
  translation runs) below 350 lines and adds `# ty: ignore` auditing.

- [ ] **[#834](https://github.com/bdperkin/findfmt/issues/834)** - test(unit): organize remaining top-level
  tests/unit/ suites into domain packages *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.2)* - **Value:** Medium | **Effort:** M - **Rationale:** Organizes remaining loose
  `tests/unit/test_*.py` suites into `test_{configs,core,docs,i18n,rust}/` and existing domain packages with a
  structural guard forbidding root-level unit test files. Blocked by
  [#833](https://github.com/bdperkin/findfmt/issues/833).

- [ ] **[#784](https://github.com/bdperkin/findfmt/issues/784)** - perf(engine): audit and optimize CLI
  startup latency, PyO3 FFI boundary, traversal syscalls, and streaming memory *(Epic:
  [[Epic] Core Architecture, Backend Parity & Performance Optimization Audit (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/781)
  | Milestone: v1.5.3)* - **Value:** Medium | **Effort:** M - **Rationale:** Profiles and optimizes cold-start
  CLI latency, FFI/GIL efficiency, syscall overhead, and peak memory footprint across both backends prior to
  localization.

- [ ] **[#787](https://github.com/bdperkin/findfmt/issues/787)** - test(coverage): audit and close Python/Rust
  statement, branch, and dead-code coverage gaps *(Epic:
  [[Epic] Security Hardening & 100% Python/Rust Coverage Assurance (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/785)
  | Milestone: v1.5.4)* - **Value:** Medium | **Effort:** M - **Rationale:** Verifies both native and
  pure-Python fallback runs plus Rust llvm-cov achieve genuine 100% statement/branch coverage without dead
  branches or contrived tests.

- [ ] **[#790](https://github.com/bdperkin/findfmt/issues/790)** - test(fuzz): add Python adversarial fuzz
  suites for --from-file/stdin parsers and layered config/glob patterns *(Epic:
  [[Epic] Adversarial Fuzzing & Property-Based Testing Hardening (Rust & Python)](https://github.com/bdperkin/findfmt/issues/788)
  | Milestone: v1.5.4)* - **Value:** Medium | **Effort:** M - **Rationale:** Covers currently unguarded Python
  untrusted-input boundaries in --from-file/stdin path parsers, TOML/env config loading, and glob/shebang
  matchers.

- [ ] **[#791](https://github.com/bdperkin/findfmt/issues/791)** - test(fuzz): add Python adversarial fuzz
  harnesses for output formatters on hostile filenames *(Epic:
  [[Epic] Adversarial Fuzzing & Property-Based Testing Hardening (Rust & Python)](https://github.com/bdperkin/findfmt/issues/788)
  | Milestone: v1.5.4)* - **Value:** Medium | **Effort:** M - **Rationale:** Guarantees every structured,
  delimited, and markup serializer emits valid, parseable, injection-safe documents even on hostile filenames
  and tags.

- [ ] **[#799](https://github.com/bdperkin/findfmt/issues/799)** - docs(guides): audit and synchronize README,
  contributor guides, synced CLI reference, and Sphinx docs *(Epic:
  [[Epic] Comprehensive External & Internal Documentation Synchronization (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/798)
  | Milestone: v1.5.5)* - **Value:** Medium | **Effort:** M - **Rationale:** Eliminates external guide and CLI
  reference drift right before Sphinx documentation and CLI catalogs enter v1.6.x multilingual translation.
  Blocked by [#793](https://github.com/bdperkin/findfmt/issues/793),
  [#794](https://github.com/bdperkin/findfmt/issues/794),
  [#795](https://github.com/bdperkin/findfmt/issues/795),
  [#802](https://github.com/bdperkin/findfmt/issues/802).

- [ ] **[#800](https://github.com/bdperkin/findfmt/issues/800)** - docs(api): audit and align Python
  docstrings, findfmt_rs rustdoc comments, and \_rust_ext.pyi type stubs *(Epic:
  [[Epic] Comprehensive External & Internal Documentation Synchronization (Pre-v1.6)](https://github.com/bdperkin/findfmt/issues/798)
  | Milestone: v1.5.5)* - **Value:** Medium | **Effort:** M - **Rationale:** Aligns Python PEP 257/Google
  docstrings, Rust /// doc comments, and \_rust_ext.pyi stubs with actual runtime contracts and Sphinx
  autodoc. Blocked by [#793](https://github.com/bdperkin/findfmt/issues/793),
  [#794](https://github.com/bdperkin/findfmt/issues/794),
  [#795](https://github.com/bdperkin/findfmt/issues/795),
  [#802](https://github.com/bdperkin/findfmt/issues/802).

- [ ] **[#866](https://github.com/bdperkin/findfmt/issues/866)** - sec(scorecard): achieve OpenSSF Best
  Practices Silver badge for Project 15282 (CII-Best-Practices) *(Epic:
  [[Epic] OpenSSF Scorecard Hardening: Signed Releases, Repository Rulesets & Best Practices Silver](https://github.com/bdperkin/findfmt/issues/862)
  | Milestone: v1.5.5)* - **Value:** Medium | **Effort:** M - **Rationale:** Completes remaining
  solo-maintainer-achievable Silver criteria on OpenSSF Best Practices Project 15282 (`5/10` Passing to `7/10`
  Silver) once attested releases and pre-v1.6 documentation sync land. Blocked by
  [#864](https://github.com/bdperkin/findfmt/issues/864).

- [ ] **[#804](https://github.com/bdperkin/findfmt/issues/804)** - build(packaging): audit native abi3 wheel,
  pure-Python fallback wheel, sdist, Cargo crate, and supply-chain compliance *(Epic:
  [[Epic] Pre-v1.6 Contract Stability, i18n Pipeline Audit, Packaging & Release Readiness](https://github.com/bdperkin/findfmt/issues/801)
  | Milestone: v1.5.6)* - **Value:** Medium | **Effort:** M - **Rationale:** Audits dual native/pure-Python
  wheel builds, sdist/Cargo packaging hygiene, `fuzz/Cargo.lock` advisory coverage, `maturin` version-pin
  parity, `smoke_wheel.py` assertions, and license/supply-chain metadata after v1.4.x-v1.5.1 changes.

- [ ] **[#216](https://github.com/bdperkin/findfmt/issues/216)** - feat(i18n): add language support for
  Chinese - China / Mandarin (zh_CN) (~1.14 billion) *(Epic:
  [[Epic] Add Language Support: Sino-Tibetan (~1.42 Billion)](https://github.com/bdperkin/findfmt/issues/198)
  | Milestone: v1.6.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog
  for Chinese - China / Mandarin (`zh_CN`, ~1.14 billion); extends reach of the CLI to a large speaker base.

- [ ] **[#217](https://github.com/bdperkin/findfmt/issues/217)** - feat(i18n): add language support for Hindi
  (hi) (~610 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: v1.6.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Hindi (`hi`, ~610 million); extends reach of the CLI to a large speaker base.

- [ ] **[#218](https://github.com/bdperkin/findfmt/issues/218)** - feat(i18n): add language support for
  Bengali (bn) (~273 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: v1.6.1)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Bengali (`bn`, ~273 million); extends reach of the CLI to a large speaker base.

- [ ] **[#219](https://github.com/bdperkin/findfmt/issues/219)** - feat(i18n): add language support for Urdu
  (ur) (~232 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: v1.6.1)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Urdu (`ur`, ~232 million); extends reach of the CLI to a large speaker base. Blocked by
  [#449](https://github.com/bdperkin/findfmt/issues/449).

- [ ] **[#223](https://github.com/bdperkin/findfmt/issues/223)** - feat(i18n): add language support for
  Portuguese (pt) (~264 million) *(Epic:
  [[Epic] Add Language Support: Romance (~1.25 Billion)](https://github.com/bdperkin/findfmt/issues/200) |
  Milestone: v1.6.1)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Portuguese (`pt`, ~264 million); extends reach of the CLI to a large speaker base.

- [ ] **[#449](https://github.com/bdperkin/findfmt/issues/449)** - fix(format): correct Rich table and tree
  width and alignment for mixed RTL/LTR cell content *(Epic:
  [[Epic] i18n Platform Infrastructure: RTL/BiDi Rendering & Multilingual Documentation Builds](https://github.com/bdperkin/findfmt/issues/276)
  | Parent: [#229](https://github.com/bdperkin/findfmt/issues/229) | Milestone: v1.6.1)* - **Value:** Medium |
  **Effort:** M - **Rationale:** Required before RTL catalogs (ur, ar) ship. Blocked by
  [#448](https://github.com/bdperkin/findfmt/issues/448).

- [ ] **[#225](https://github.com/bdperkin/findfmt/issues/225)** - feat(i18n): add language support for Arabic
  (ar) (~370 million) *(Epic:
  [[Epic] Add Language Support: Afroasiatic (~480 Million)](https://github.com/bdperkin/findfmt/issues/201) |
  Milestone: v1.6.2)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Arabic (`ar`, ~370 million); extends reach of the CLI to a large speaker base. Blocked by
  [#449](https://github.com/bdperkin/findfmt/issues/449).

- [ ] **[#226](https://github.com/bdperkin/findfmt/issues/226)** - feat(i18n): add language support for
  Russian (ru) (~255 million) *(Epic:
  [[Epic] Add Language Support: Slavic (~415 Million)](https://github.com/bdperkin/findfmt/issues/202) |
  Milestone: v1.6.2)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Russian (`ru`, ~255 million); extends reach of the CLI to a large speaker base.

- [ ] **[#227](https://github.com/bdperkin/findfmt/issues/227)** - feat(i18n): add language support for
  Indonesian (id) (~199 million) *(Epic:
  [[Epic] Add Language Support: Austronesian (~295 Million)](https://github.com/bdperkin/findfmt/issues/203) |
  Milestone: v1.6.2)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Indonesian (`id`, ~199 million); extends reach of the CLI to a large speaker base.

- [ ] **[#220](https://github.com/bdperkin/findfmt/issues/220)** - feat(i18n): add language support for
  Punjabi (pa) (~125 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Punjabi (`pa`, ~125 million); extends reach of the CLI to a large speaker base.

- [ ] **[#224](https://github.com/bdperkin/findfmt/issues/224)** - feat(i18n): add language support for
  Portuguese - Brazil (pt_BR) (~208 million (subset of total Portuguese)) *(Epic:
  [[Epic] Add Language Support: Romance (~1.25 Billion)](https://github.com/bdperkin/findfmt/issues/200) |
  Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Portuguese - Brazil (`pt_BR`, ~208 million (subset of total Portuguese); extends reach of the CLI to a large
  speaker base.

- [ ] **[#246](https://github.com/bdperkin/findfmt/issues/246)** - feat(i18n): add language support for
  Italian (it) (~68 million) *(Epic:
  [[Epic] Add Language Support: Romance (~1.25 Billion)](https://github.com/bdperkin/findfmt/issues/200) |
  Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Italian (`it`, ~68 million); extends reach of the CLI to a large speaker base.

- [ ] **[#258](https://github.com/bdperkin/findfmt/issues/258)** - feat(i18n): add language support for Korean
  (ko) (~82 million) *(Epic:
  [[Epic] Add Language Support: Japonic & Koreanic (~205 Million)](https://github.com/bdperkin/findfmt/issues/205)
  | Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog
  for Korean (`ko`, ~82 million); extends reach of the CLI to a large speaker base.

- [ ] **[#261](https://github.com/bdperkin/findfmt/issues/261)** - feat(i18n): add language support for
  Turkish (tr) (~90 million) *(Epic:
  [[Epic] Add Language Support: Turkic (~165 Million)](https://github.com/bdperkin/findfmt/issues/207) |
  Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Turkish (`tr`, ~90 million); extends reach of the CLI to a large speaker base.

- [ ] **[#267](https://github.com/bdperkin/findfmt/issues/267)** - feat(i18n): add language support for
  Vietnamese (vi) (~86 million) *(Epic:
  [[Epic] Add Language Support: All Other (~200 Million)](https://github.com/bdperkin/findfmt/issues/211) |
  Milestone: v1.7.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Scheduled localization catalog for
  Vietnamese (`vi`, ~86 million); extends reach of the CLI to a large speaker base.

- [ ] **[#296](https://github.com/bdperkin/findfmt/issues/296)** - feat(packaging): investigate Briefcase
  configuration and feasibility for findfmt console application *(Epic:
  [[Epic] Investigate BeeWare Briefcase for Native Standalone Binary & Console Application Distribution](https://github.com/bdperkin/findfmt/issues/301)
  | Milestone: v1.8.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Prerequisite feasibility study
  for the Briefcase chain.

- [ ] **[#300](https://github.com/bdperkin/findfmt/issues/300)** - docs(packaging): document standalone binary
  installation options and Briefcase evaluation trade-offs *(Epic:
  [[Epic] Investigate BeeWare Briefcase for Native Standalone Binary & Console Application Distribution](https://github.com/bdperkin/findfmt/issues/301)
  | Milestone: v1.8.0)* - **Value:** Medium | **Effort:** M - **Rationale:** Decision gate for the whole
  Briefcase chain (comparing Briefcase, PyInstaller/Nuitka, standalone Rust binaries, `uv tool install`, and
  GHCR). Blocked by [#296](https://github.com/bdperkin/findfmt/issues/296).

- [ ] **[#445](https://github.com/bdperkin/findfmt/issues/445)** - feat(cli): add --ignore-file /
  --ignore-type options and matching config keys *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Parent: [#111](https://github.com/bdperkin/findfmt/issues/111) | Milestone: v1.5.1)* - **Value:** Low |
  **Effort:** S - **Rationale:** Small wiring task once the abstraction exists. Blocked by
  [#444](https://github.com/bdperkin/findfmt/issues/444).

- [ ] **[#447](https://github.com/bdperkin/findfmt/issues/447)** - feat(traversal): add gitignore-dialect
  presets for .eslintignore, .prettierignore, .npmignore, and .stylelintignore *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Parent: [#111](https://github.com/bdperkin/findfmt/issues/111) | Milestone: v1.5.1)* - **Value:** Low |
  **Effort:** S - **Rationale:** Cheap once the abstraction exists; reuses the gitignore dialect. Blocked by
  [#444](https://github.com/bdperkin/findfmt/issues/444).

- [ ] **[#374](https://github.com/bdperkin/findfmt/issues/374)** - feat(cli): deprecate -h for
  --human-readable in 1.x ahead of v2.0 --help reservation *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v1.8.1)* - **Value:** Low | **Effort:** S - **Rationale:** Non-breaking 1.x stderr deprecation
  warning and `pager.py` `-h` fix ahead of `v2.0.0` (`#844`).

- [ ] **[#375](https://github.com/bdperkin/findfmt/issues/375)** - feat(cli): add --links/--no-links and links
  config alias and deprecate --nolinks in 1.x *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v1.8.1)* - **Value:** Low | **Effort:** S - **Rationale:** Non-breaking 1.x `--links` / `links`
  addition and `--nolinks` deprecation ahead of `v2.0.0` (`#844`).

- [ ] **[#376](https://github.com/bdperkin/findfmt/issues/376)** - feat(cli): deprecate -v as --version alias
  in 1.x ahead of v2.0 --verbose disambiguation *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v1.8.1)* - **Value:** Low | **Effort:** S - **Rationale:** Non-breaking 1.x stderr deprecation
  warning when `-v` is used as `--version` ahead of `v2.0.0` (`#844`).

- [ ] **[#504](https://github.com/bdperkin/findfmt/issues/504)** - refactor(api): emit 1.x DeprecationWarning
  on positional TraversalConfig construction *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v1.8.1)* - **Value:** Low | **Effort:** S - **Rationale:** Non-breaking 1.x positional-argument
  `DeprecationWarning` ahead of `kw_only=True` enforcement in `v2.0.0` (`#845`).

- [ ] **[#377](https://github.com/bdperkin/findfmt/issues/377)** - [Core] v2.0: Remove deprecated top-level
  main\_\* entry points and _ helper exports from findfmt package root *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v2.0.0)* - **Value:** Low | **Effort:** S - **Rationale:** v2.0.0 breaking removal of legacy
  package-root shims deprecated in [#452](https://github.com/bdperkin/findfmt/issues/452).

- [ ] **[#844](https://github.com/bdperkin/findfmt/issues/844)** - refactor(cli)!: finalize v2.0 CLI flag and
  boolean config-key removals (-h, --nolinks, -v, tree/json/xml) *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v2.0.0)* - **Value:** Low | **Effort:** S - **Rationale:** Completes v2.0.0 breaking CLI flag
  remappings and removes deprecated `tree`/`json`/`xml` boolean config keys from
  [#457](https://github.com/bdperkin/findfmt/issues/457). Blocked by
  [#374](https://github.com/bdperkin/findfmt/issues/374),
  [#375](https://github.com/bdperkin/findfmt/issues/375),
  [#376](https://github.com/bdperkin/findfmt/issues/376).

- [ ] **[#845](https://github.com/bdperkin/findfmt/issues/845)** - refactor(api)!: enforce kw_only=True on
  TraversalConfig and CLI command callbacks in v2.0 *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v2.0.0)* - **Value:** Low | **Effort:** S - **Rationale:** Enforces keyword-only signatures in
  v2.0.0 following 1.x deprecation warnings in `#504`. Blocked by
  [#504](https://github.com/bdperkin/findfmt/issues/504).

- [ ] **[#867](https://github.com/bdperkin/findfmt/issues/867)** - sec(scorecard): verify Maintained check
  reaches 10/10 after 90-day repository maturity threshold *(Epic:
  [[Epic] OpenSSF Scorecard 10.0 Maturity & Community Governance](https://github.com/bdperkin/findfmt/issues/863)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** S - **Rationale:** Verifies OpenSSF
  Scorecard's `Maintained` check transitions from `0/10` to `10/10` once the repository passes its 90-day
  creation maturity threshold.

- [ ] **[#868](https://github.com/bdperkin/findfmt/issues/868)** - sec(scorecard): enable multi-reviewer
  approval, CODEOWNERS, and strict admin enforcement in main Ruleset (Branch-Protection) *(Epic:
  [[Epic] OpenSSF Scorecard 10.0 Maturity & Community Governance](https://github.com/bdperkin/findfmt/issues/863)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** S - **Rationale:** Advances
  `Branch-Protection` from Tier 1 (`3/10`) to Tiers 2-5 (`10/10`) once co-maintainers join to satisfy
  non-author review gates. Blocked by [#865](https://github.com/bdperkin/findfmt/issues/865),
  [#870](https://github.com/bdperkin/findfmt/issues/870).

- [ ] **[#869](https://github.com/bdperkin/findfmt/issues/869)** - sec(scorecard): achieve 10/10 human code
  review coverage across merged changesets (Code-Review) *(Epic:
  [[Epic] OpenSSF Scorecard 10.0 Maturity & Community Governance](https://github.com/bdperkin/findfmt/issues/863)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** S - **Rationale:** Tracks reaching `10/10`
  non-author human PR approval coverage across the 30-changeset Scorecard window after external
  reviewers/co-maintainers are onboarded. Blocked by [#868](https://github.com/bdperkin/findfmt/issues/868),
  [#870](https://github.com/bdperkin/findfmt/issues/870).

- [ ] **[#870](https://github.com/bdperkin/findfmt/issues/870)** - sec(scorecard): grow multi-organization
  contributor base to 3+ organizations (Contributors) *(Epic:
  [[Epic] OpenSSF Scorecard 10.0 Maturity & Community Governance](https://github.com/bdperkin/findfmt/issues/863)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** S - **Rationale:** Organic community-growth
  goal expanding contributor affiliations from 1 organization (`3/10`) to 3+ organizations (`10/10`).

- [ ] **[#793](https://github.com/bdperkin/findfmt/issues/793)** - refactor(cli): decompose src/findfmt/cli/
  modules exceeding the 350-line operational ceiling *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.2)* - **Value:** Medium | **Effort:** L - **Rationale:** Brings all 7 oversized CLI,
  config, help, pager, and entrypoint modules under the 350-line operational ceiling before v1.6.x
  localization edits.

- [ ] **[#794](https://github.com/bdperkin/findfmt/issues/794)** - refactor(core): decompose classifier,
  traversal, formatters, and i18n modules >350 lines and audit suppressions *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.2)* - **Value:** Medium | **Effort:** L - **Rationale:** Decomposes oversized runtime
  engine modules (classifier, traversal, formatters, i18n) below 350 lines and audits suppressions across src/
  and findfmt_rs/.

### 2.3. Future / Low-Priority / Backlog

- [ ] **[#444](https://github.com/bdperkin/findfmt/issues/444)** - refactor(traversal): introduce a pluggable
  IgnoreSource abstraction for non-gitignore ignore files *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Parent: [#111](https://github.com/bdperkin/findfmt/issues/111) | Milestone: v1.5.1)* - **Value:** Low |
  **Effort:** M - **Rationale:** Enabler for every extra ignore format; no user-visible change on its own.
- [ ] **[#446](https://github.com/bdperkin/findfmt/issues/446)** - feat(traversal): support .dockerignore
  semantics (root-only, Go filepath.Match patterns) *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Parent: [#111](https://github.com/bdperkin/findfmt/issues/111) | Milestone: v1.5.1)* - **Value:** Low |
  **Effort:** M - **Rationale:** Most-requested extra ignore format; distinct semantics need care. Blocked by
  [#444](https://github.com/bdperkin/findfmt/issues/444).
- [ ] **[#843](https://github.com/bdperkin/findfmt/issues/843)** - feat(rust): implement IgnoreSource presets
  and .dockerignore evaluation in findfmt_rs *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Parent: [#111](https://github.com/bdperkin/findfmt/issues/111) | Milestone: v1.5.1)* - **Value:** Low |
  **Effort:** M - **Rationale:** Preserves 100% GIL-released Rust/Python traversal parity for `.dockerignore`
  and gitignore-dialect presets (`#446`, `#447`). Blocked by
  [#444](https://github.com/bdperkin/findfmt/issues/444).
- [ ] **[#796](https://github.com/bdperkin/findfmt/issues/796)** - test(refactor): split CLI, config, signals,
  and i18n unit test suites exceeding 350 lines *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.3)* - **Value:** Low | **Effort:** M - **Rationale:** Breaks down 11 near-500-line CLI,
  workflow, and i18n unit test files into focused modules ≤350 lines after domain-package relocation. Blocked
  by [#833](https://github.com/bdperkin/findfmt/issues/833),
  [#834](https://github.com/bdperkin/findfmt/issues/834).
- [ ] **[#797](https://github.com/bdperkin/findfmt/issues/797)** - test(refactor): split traversal,
  classifier, parser, formatter, security, and benchmark test suites >350 lines *(Epic:
  [[Epic] Codebase Modularity: Decompose >350-Line Modules & Eliminate Unjustified Suppressions](https://github.com/bdperkin/findfmt/issues/792)
  | Milestone: v1.5.3)* - **Value:** Low | **Effort:** M - **Rationale:** Completes the 350-line operational
  ceiling cleanup across the remaining 13 core engine, formatter, security, and benchmark unit test files.
  Blocked by [#833](https://github.com/bdperkin/findfmt/issues/833),
  [#834](https://github.com/bdperkin/findfmt/issues/834).
- [ ] **[#234](https://github.com/bdperkin/findfmt/issues/234)** - feat(i18n): add language support for
  English - United Kingdom (en_GB) (~60 million) *(Epic:
  [[Epic] Add Language Support: Germanic (~1.83 Billion)](https://github.com/bdperkin/findfmt/issues/197) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for English - United Kingdom (`en_GB`, ~60 million); schedule once Tier 1-3 catalogs and AI tooling land.
  Flip `en` flag from 🇬🇧 to 🇺🇸 and assign 🇬🇧 to `en_GB` in Sphinx language switcher
  ([#574](https://github.com/bdperkin/findfmt/issues/574)).
- [ ] **[#235](https://github.com/bdperkin/findfmt/issues/235)** - feat(i18n): add language support for Dutch
  (nl) (~24 million) *(Epic:
  [[Epic] Add Language Support: Germanic (~1.83 Billion)](https://github.com/bdperkin/findfmt/issues/197) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Dutch (`nl`, ~24 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#236](https://github.com/bdperkin/findfmt/issues/236)** - feat(i18n): add language support for
  Swedish (sv) (~10 million) *(Epic:
  [[Epic] Add Language Support: Germanic (~1.83 Billion)](https://github.com/bdperkin/findfmt/issues/197) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Swedish (`sv`, ~10 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#237](https://github.com/bdperkin/findfmt/issues/237)** - feat(i18n): add language support for
  Burmese (my) (~33 million) *(Epic:
  [[Epic] Add Language Support: Sino-Tibetan (~1.42 Billion)](https://github.com/bdperkin/findfmt/issues/198)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization
  catalog for Burmese (`my`, ~33 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#238](https://github.com/bdperkin/findfmt/issues/238)** - feat(i18n): add language support for
  Chinese - Taiwan / Mandarin (zh_TW) (~23 million) *(Epic:
  [[Epic] Add Language Support: Sino-Tibetan (~1.42 Billion)](https://github.com/bdperkin/findfmt/issues/198)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization
  catalog for Chinese - Taiwan / Mandarin (`zh_TW`, ~23 million); schedule once Tier 1-3 catalogs and AI
  tooling land.
- [ ] **[#239](https://github.com/bdperkin/findfmt/issues/239)** - feat(i18n): add language support for
  Marathi (mr) (~99 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Marathi (`mr`, ~99 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#240](https://github.com/bdperkin/findfmt/issues/240)** - feat(i18n): add language support for
  Gujarati (gu) (~62 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Gujarati (`gu`, ~62 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#241](https://github.com/bdperkin/findfmt/issues/241)** - feat(i18n): add language support for Odia
  (or) (~35 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Odia (`or`, ~35 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#242](https://github.com/bdperkin/findfmt/issues/242)** - feat(i18n): add language support for
  Maithili (mai) (~34 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Maithili (`mai`, ~34 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#243](https://github.com/bdperkin/findfmt/issues/243)** - feat(i18n): add language support for
  Assamese (as) (~15 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Assamese (`as`, ~15 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#244](https://github.com/bdperkin/findfmt/issues/244)** - feat(i18n): add language support for
  Sinhala (si) (~17 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Sinhala (`si`, ~17 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#245](https://github.com/bdperkin/findfmt/issues/245)** - feat(i18n): add language support for Nepali
  (ne) (~16 million) *(Epic:
  [[Epic] Add Language Support: Indo-Aryan (~1.39 Billion)](https://github.com/bdperkin/findfmt/issues/199) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Nepali (`ne`, ~16 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#247](https://github.com/bdperkin/findfmt/issues/247)** - feat(i18n): add language support for
  Romanian (ro) (~24 million) *(Epic:
  [[Epic] Add Language Support: Romance (~1.25 Billion)](https://github.com/bdperkin/findfmt/issues/200) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Romanian (`ro`, ~24 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#248](https://github.com/bdperkin/findfmt/issues/248)** - feat(i18n): add language support for
  Catalan (ca) (~10 million) *(Epic:
  [[Epic] Add Language Support: Romance (~1.25 Billion)](https://github.com/bdperkin/findfmt/issues/200) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Catalan (`ca`, ~10 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#249](https://github.com/bdperkin/findfmt/issues/249)** - feat(i18n): add language support for
  Amharic (am) (~58 million) *(Epic:
  [[Epic] Add Language Support: Afroasiatic (~480 Million)](https://github.com/bdperkin/findfmt/issues/201) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Amharic (`am`, ~58 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#250](https://github.com/bdperkin/findfmt/issues/250)** - feat(i18n): add language support for Polish
  (pl) (~40 million) *(Epic:
  [[Epic] Add Language Support: Slavic (~415 Million)](https://github.com/bdperkin/findfmt/issues/202) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Polish (`pl`, ~40 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#251](https://github.com/bdperkin/findfmt/issues/251)** - feat(i18n): add language support for
  Ukrainian (uk) (~40 million) *(Epic:
  [[Epic] Add Language Support: Slavic (~415 Million)](https://github.com/bdperkin/findfmt/issues/202) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Ukrainian (`uk`, ~40 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#252](https://github.com/bdperkin/findfmt/issues/252)** - feat(i18n): add language support for Czech
  (cs) (~10.7 million) *(Epic:
  [[Epic] Add Language Support: Slavic (~415 Million)](https://github.com/bdperkin/findfmt/issues/202) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Czech (`cs`, ~10.7 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#253](https://github.com/bdperkin/findfmt/issues/253)** - feat(i18n): add language support for Malay
  (ms) (~30 million) *(Epic:
  [[Epic] Add Language Support: Austronesian (~295 Million)](https://github.com/bdperkin/findfmt/issues/203) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Malay (`ms`, ~30 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#254](https://github.com/bdperkin/findfmt/issues/254)** - feat(i18n): add language support for Telugu
  (te) (~96 million) *(Epic:
  [[Epic] Add Language Support: Dravidian (~270 Million)](https://github.com/bdperkin/findfmt/issues/204) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Telugu (`te`, ~96 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#255](https://github.com/bdperkin/findfmt/issues/255)** - feat(i18n): add language support for Tamil
  (ta) (~87 million) *(Epic:
  [[Epic] Add Language Support: Dravidian (~270 Million)](https://github.com/bdperkin/findfmt/issues/204) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Tamil (`ta`, ~87 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#256](https://github.com/bdperkin/findfmt/issues/256)** - feat(i18n): add language support for
  Kannada (kn) (~59 million) *(Epic:
  [[Epic] Add Language Support: Dravidian (~270 Million)](https://github.com/bdperkin/findfmt/issues/204) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Kannada (`kn`, ~59 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#257](https://github.com/bdperkin/findfmt/issues/257)** - feat(i18n): add language support for
  Malayalam (ml) (~38 million) *(Epic:
  [[Epic] Add Language Support: Dravidian (~270 Million)](https://github.com/bdperkin/findfmt/issues/204) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Malayalam (`ml`, ~38 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#259](https://github.com/bdperkin/findfmt/issues/259)** - feat(i18n): add language support for N'Ko /
  Manding (nqo) (~40 million) *(Epic:
  [[Epic] Add Language Support: Niger–Congo (~210 Million)](https://github.com/bdperkin/findfmt/issues/206) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for N'Ko / Manding (`nqo`, ~40 million); schedule once Tier 1-3 catalogs and AI tooling land. Blocked by
  [#449](https://github.com/bdperkin/findfmt/issues/449).
- [ ] **[#260](https://github.com/bdperkin/findfmt/issues/260)** - feat(i18n): add language support for Zulu
  (zu) (~14 million) *(Epic:
  [[Epic] Add Language Support: Niger–Congo (~210 Million)](https://github.com/bdperkin/findfmt/issues/206) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Zulu (`zu`, ~14 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#262](https://github.com/bdperkin/findfmt/issues/262)** - feat(i18n): add language support for Kazakh
  (kk) (~15 million) *(Epic:
  [[Epic] Add Language Support: Turkic (~165 Million)](https://github.com/bdperkin/findfmt/issues/207) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Kazakh (`kk`, ~15 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#263](https://github.com/bdperkin/findfmt/issues/263)** - feat(i18n): add language support for
  Persian (fa) (~79 million) *(Epic:
  [[Epic] Add Language Support: Other Indo-European (~124 Million)](https://github.com/bdperkin/findfmt/issues/208)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization
  catalog for Persian (`fa`, ~79 million); schedule once Tier 1-3 catalogs and AI tooling land. Blocked by
  [#449](https://github.com/bdperkin/findfmt/issues/449).
- [ ] **[#264](https://github.com/bdperkin/findfmt/issues/264)** - feat(i18n): add language support for
  Kurdish (ku) (~30 million) *(Epic:
  [[Epic] Add Language Support: Other Indo-European (~124 Million)](https://github.com/bdperkin/findfmt/issues/208)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization
  catalog for Kurdish (`ku`, ~30 million); schedule once Tier 1-3 catalogs and AI tooling land. Blocked by
  [#449](https://github.com/bdperkin/findfmt/issues/449).
- [ ] **[#265](https://github.com/bdperkin/findfmt/issues/265)** - feat(i18n): add language support for
  Hungarian (hu) (~13 million) *(Epic:
  [[Epic] Add Language Support: Uralic (~18 Million)](https://github.com/bdperkin/findfmt/issues/209) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Hungarian (`hu`, ~13 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#266](https://github.com/bdperkin/findfmt/issues/266)** - feat(i18n): add language support for Greek
  (el) (~13 million) *(Epic:
  [[Epic] Add Language Support: Hellenic (~13 Million)](https://github.com/bdperkin/findfmt/issues/210) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Greek (`el`, ~13 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#268](https://github.com/bdperkin/findfmt/issues/268)** - feat(i18n): add language support for Thai
  (th) (~61 million) *(Epic:
  [[Epic] Add Language Support: All Other (~200 Million)](https://github.com/bdperkin/findfmt/issues/211) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Thai (`th`, ~61 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#269](https://github.com/bdperkin/findfmt/issues/269)** - feat(i18n): add language support for Lao
  (lo) (~30 million) *(Epic:
  [[Epic] Add Language Support: All Other (~200 Million)](https://github.com/bdperkin/findfmt/issues/211) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Lao (`lo`, ~30 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#270](https://github.com/bdperkin/findfmt/issues/270)** - feat(i18n): add language support for Khmer
  (km) (~16 million) *(Epic:
  [[Epic] Add Language Support: All Other (~200 Million)](https://github.com/bdperkin/findfmt/issues/211) |
  Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Backlog localization catalog
  for Khmer (`km`, ~16 million); schedule once Tier 1-3 catalogs and AI tooling land.
- [ ] **[#299](https://github.com/bdperkin/findfmt/issues/299)** - feat(web): evaluate Web / PyScript
  client-side distribution for interactive browser demonstration *(Epic:
  [[Epic] Investigate BeeWare Briefcase for Native Standalone Binary & Console Application Distribution](https://github.com/bdperkin/findfmt/issues/301)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Time-boxed evaluation using
  the pure-Python wheel under Pyodide; deferred out of `v1.8.0` standalone CLI binary track. Blocked by
  [#296](https://github.com/bdperkin/findfmt/issues/296).
- [ ] **[#838](https://github.com/bdperkin/findfmt/issues/838)** - ci(release): add Linux cross-compiled abi3
  wheels (ppc64le, s390x, armv7l) with QEMU smoke testing *(Milestone: Future Features)* - **Value:** Low |
  **Effort:** M - **Rationale:** Follow-up to [#598](https://github.com/bdperkin/findfmt/issues/598) adding
  Tier 2 cross-compiled `cp311-abi3` Linux wheels (`ppc64le`, `s390x`, `armv7l`) built on `x86_64` without
  QEMU and smoke-tested under `docker/setup-qemu-action` for Fedora/RHEL/embedded ecosystems.
- [ ] **[#871](https://github.com/bdperkin/findfmt/issues/871)** - sec(scorecard): achieve OpenSSF Best
  Practices Gold badge for Project 15282 (CII-Best-Practices) *(Epic:
  [[Epic] OpenSSF Scorecard 10.0 Maturity & Community Governance](https://github.com/bdperkin/findfmt/issues/863)
  | Milestone: Future Features)* - **Value:** Low | **Effort:** M - **Rationale:** Upgrades OpenSSF Best
  Practices Project 15282 from Silver (`7/10`) to Gold (`10/10`) once bus-factor >=2 and two-person review
  `MUST` criteria are satisfied. Blocked by [#866](https://github.com/bdperkin/findfmt/issues/866),
  [#870](https://github.com/bdperkin/findfmt/issues/870).
- [ ] **[#297](https://github.com/bdperkin/findfmt/issues/297)** - feat(packaging): evaluate Briefcase desktop
  & system packaging formats (macOS, Windows, Linux) *(Epic:
  [[Epic] Investigate BeeWare Briefcase for Native Standalone Binary & Console Application Distribution](https://github.com/bdperkin/findfmt/issues/301)
  | Milestone: v1.8.0)* - **Value:** Low | **Effort:** L - **Rationale:** Gated on the
  [#300](https://github.com/bdperkin/findfmt/issues/300) adopt/skip decision. Blocked by
  [#300](https://github.com/bdperkin/findfmt/issues/300),
  [#296](https://github.com/bdperkin/findfmt/issues/296).
- [ ] **[#298](https://github.com/bdperkin/findfmt/issues/298)** - ci(packaging): design and prototype
  automated Briefcase multi-platform CI build pipeline with GitHub Actions *(Epic:
  [[Epic] Investigate BeeWare Briefcase for Native Standalone Binary & Console Application Distribution](https://github.com/bdperkin/findfmt/issues/301)
  | Milestone: v1.8.0)* - **Value:** Low | **Effort:** L - **Rationale:** CI pipeline only worth building
  after an adopt decision. Blocked by [#300](https://github.com/bdperkin/findfmt/issues/300),
  [#297](https://github.com/bdperkin/findfmt/issues/297),
  [#296](https://github.com/bdperkin/findfmt/issues/296).
- [ ] **[#378](https://github.com/bdperkin/findfmt/issues/378)** - [CLI] v2.0: Replace argv-rewriting console
  script wrappers with dedicated Click command entry points *(Epic:
  [[Epic] v2.0 Breaking CLI Cleanups (-h, --nolinks, -v/-V, top-level re-exports, wrapper parsing)](https://github.com/bdperkin/findfmt/issues/350)
  | Milestone: v2.0.0)* - **Value:** Low | **Effort:** L - **Rationale:** v2.0.0 redesign of wrapper entry
  points.
- [ ] **[#671](https://github.com/bdperkin/findfmt/issues/671)** - Dependency Dashboard *(Milestone: Future
  Features)* - **Value:** Low | **Effort:** XL - **Rationale:** Standing Renovate dependency dashboard
  tracking scheduled and rate-limited updates across GitHub Actions, Python (`uv`), and Rust (`Cargo`);
  remains open continuously.

______________________________________________________________________

## 3. Decomposed Tracking Issues

Note: Oversized issues split into sub-issues during the 2026-10-21 audit; each closes when all of its
sub-issues close.

- [ ] **[#111](https://github.com/bdperkin/findfmt/issues/111)** - feat(traversal): support additional common
  ignore file types (.dockerignore, .eslintignore, .prettierignore, .npmignore) *(Epic:
  [[Epic] Directory Traversal Robustness, Symlink Safety & Ignore Rule Parity](https://github.com/bdperkin/findfmt/issues/383)
  | Milestone: v1.5.1)* - **Sub-issues:** [#444](https://github.com/bdperkin/findfmt/issues/444),
  [#445](https://github.com/bdperkin/findfmt/issues/445),
  [#446](https://github.com/bdperkin/findfmt/issues/446),
  [#447](https://github.com/bdperkin/findfmt/issues/447),
  [#843](https://github.com/bdperkin/findfmt/issues/843)
- [ ] **[#229](https://github.com/bdperkin/findfmt/issues/229)** - feat(i18n): implement right-to-left (RTL)
  and bidirectional (BiDi) terminal formatting support *(Epic:
  [[Epic] i18n Platform Infrastructure: RTL/BiDi Rendering & Multilingual Documentation Builds](https://github.com/bdperkin/findfmt/issues/276)
  | Milestone: v1.6.1)* - **Sub-issues:** [#448](https://github.com/bdperkin/findfmt/issues/448),
  [#449](https://github.com/bdperkin/findfmt/issues/449),
  [#450](https://github.com/bdperkin/findfmt/issues/450)

______________________________________________________________________

## 4. Active Umbrella Epics

Note: Each epic's milestone equals the latest milestone among its open sub-issues. Sub-issues are linked
natively on GitHub.

- [ ] **[#383](https://github.com/bdperkin/findfmt/issues/383)** - [Epic] Directory Traversal Robustness,
  Symlink Safety & Ignore Rule Parity *(Milestone: v1.5.1 | Open sub-issues: 1)* -
  [#111](https://github.com/bdperkin/findfmt/issues/111)
- [ ] **[#781](https://github.com/bdperkin/findfmt/issues/781)** - [Epic] Core Architecture, Backend Parity &
  Performance Optimization Audit (Pre-v1.6) *(Milestone: v1.5.3 | Open sub-issues: 3)* -
  [#782](https://github.com/bdperkin/findfmt/issues/782),
  [#783](https://github.com/bdperkin/findfmt/issues/783),
  [#784](https://github.com/bdperkin/findfmt/issues/784)
- [ ] **[#792](https://github.com/bdperkin/findfmt/issues/792)** - [Epic] Codebase Modularity: Decompose
  \>350-Line Modules & Eliminate Unjustified Suppressions *(Milestone: v1.5.3 | Open sub-issues: 7)* -
  [#793](https://github.com/bdperkin/findfmt/issues/793),
  [#794](https://github.com/bdperkin/findfmt/issues/794),
  [#795](https://github.com/bdperkin/findfmt/issues/795),
  [#796](https://github.com/bdperkin/findfmt/issues/796),
  [#797](https://github.com/bdperkin/findfmt/issues/797),
  [#833](https://github.com/bdperkin/findfmt/issues/833),
  [#834](https://github.com/bdperkin/findfmt/issues/834)
- [ ] **[#785](https://github.com/bdperkin/findfmt/issues/785)** - [Epic] Security Hardening & 100%
  Python/Rust Coverage Assurance (Pre-v1.6) *(Milestone: v1.5.4 | Open sub-issues: 2)* -
  [#786](https://github.com/bdperkin/findfmt/issues/786),
  [#787](https://github.com/bdperkin/findfmt/issues/787)
- [ ] **[#788](https://github.com/bdperkin/findfmt/issues/788)** - [Epic] Adversarial Fuzzing & Property-Based
  Testing Hardening (Rust & Python) *(Milestone: v1.5.4 | Open sub-issues: 3)* -
  [#789](https://github.com/bdperkin/findfmt/issues/789),
  [#790](https://github.com/bdperkin/findfmt/issues/790),
  [#791](https://github.com/bdperkin/findfmt/issues/791)
- [ ] **[#798](https://github.com/bdperkin/findfmt/issues/798)** - [Epic] Comprehensive External & Internal
  Documentation Synchronization (Pre-v1.6) *(Milestone: v1.5.5 | Open sub-issues: 2)* -
  [#799](https://github.com/bdperkin/findfmt/issues/799),
  [#800](https://github.com/bdperkin/findfmt/issues/800)
- [ ] **[#862](https://github.com/bdperkin/findfmt/issues/862)** - [Epic] OpenSSF Scorecard Hardening: Signed
  Releases, Repository Rulesets & Best Practices Silver *(Milestone: v1.5.5 | Open sub-issues: 3)* -
  [#864](https://github.com/bdperkin/findfmt/issues/864),
  [#865](https://github.com/bdperkin/findfmt/issues/865),
  [#866](https://github.com/bdperkin/findfmt/issues/866)
- [ ] **[#801](https://github.com/bdperkin/findfmt/issues/801)** - [Epic] Pre-v1.6 Contract Stability, i18n
  Pipeline Audit, Packaging & Release Readiness *(Milestone: v1.5.6 | Open sub-issues: 4)* -
  [#802](https://github.com/bdperkin/findfmt/issues/802),
  [#803](https://github.com/bdperkin/findfmt/issues/803),
  [#804](https://github.com/bdperkin/findfmt/issues/804),
  [#805](https://github.com/bdperkin/findfmt/issues/805)
- [ ] **[#276](https://github.com/bdperkin/findfmt/issues/276)** - [Epic] i18n Platform Infrastructure:
  RTL/BiDi Rendering & Multilingual Documentation Builds *(Milestone: v1.6.1 | Open sub-issues: 1)* -
  [#229](https://github.com/bdperkin/findfmt/issues/229)
- [ ] **[#205](https://github.com/bdperkin/findfmt/issues/205)** - [Epic] Add Language Support: Japonic &
  Koreanic (~205 Million) *(Milestone: v1.7.0 | Open sub-issues: 1)* -
  [#258](https://github.com/bdperkin/findfmt/issues/258)
- [ ] **[#350](https://github.com/bdperkin/findfmt/issues/350)** - [Epic] v2.0 Breaking CLI Cleanups (-h,
  --nolinks, -v/-V, top-level re-exports, wrapper parsing) *(Milestone: v2.0.0 | Open sub-issues: 8)* -
  [#374](https://github.com/bdperkin/findfmt/issues/374),
  [#375](https://github.com/bdperkin/findfmt/issues/375),
  [#376](https://github.com/bdperkin/findfmt/issues/376),
  [#377](https://github.com/bdperkin/findfmt/issues/377),
  [#378](https://github.com/bdperkin/findfmt/issues/378),
  [#504](https://github.com/bdperkin/findfmt/issues/504),
  [#844](https://github.com/bdperkin/findfmt/issues/844),
  [#845](https://github.com/bdperkin/findfmt/issues/845)
- [ ] **[#197](https://github.com/bdperkin/findfmt/issues/197)** - [Epic] Add Language Support: Germanic
  (~1.83 Billion) *(Milestone: Future Features | Open sub-issues: 3)* -
  [#234](https://github.com/bdperkin/findfmt/issues/234),
  [#235](https://github.com/bdperkin/findfmt/issues/235),
  [#236](https://github.com/bdperkin/findfmt/issues/236)
- [ ] **[#198](https://github.com/bdperkin/findfmt/issues/198)** - [Epic] Add Language Support: Sino-Tibetan
  (~1.42 Billion) *(Milestone: Future Features | Open sub-issues: 3)* -
  [#216](https://github.com/bdperkin/findfmt/issues/216),
  [#237](https://github.com/bdperkin/findfmt/issues/237),
  [#238](https://github.com/bdperkin/findfmt/issues/238)
- [ ] **[#199](https://github.com/bdperkin/findfmt/issues/199)** - [Epic] Add Language Support: Indo-Aryan
  (~1.39 Billion) *(Milestone: Future Features | Open sub-issues: 11)* -
  [#217](https://github.com/bdperkin/findfmt/issues/217),
  [#218](https://github.com/bdperkin/findfmt/issues/218),
  [#219](https://github.com/bdperkin/findfmt/issues/219),
  [#220](https://github.com/bdperkin/findfmt/issues/220),
  [#239](https://github.com/bdperkin/findfmt/issues/239),
  [#240](https://github.com/bdperkin/findfmt/issues/240),
  [#241](https://github.com/bdperkin/findfmt/issues/241),
  [#242](https://github.com/bdperkin/findfmt/issues/242),
  [#243](https://github.com/bdperkin/findfmt/issues/243),
  [#244](https://github.com/bdperkin/findfmt/issues/244),
  [#245](https://github.com/bdperkin/findfmt/issues/245)
- [ ] **[#200](https://github.com/bdperkin/findfmt/issues/200)** - [Epic] Add Language Support: Romance (~1.25
  Billion) *(Milestone: Future Features | Open sub-issues: 5)* -
  [#223](https://github.com/bdperkin/findfmt/issues/223),
  [#224](https://github.com/bdperkin/findfmt/issues/224),
  [#246](https://github.com/bdperkin/findfmt/issues/246),
  [#247](https://github.com/bdperkin/findfmt/issues/247),
  [#248](https://github.com/bdperkin/findfmt/issues/248)
- [ ] **[#201](https://github.com/bdperkin/findfmt/issues/201)** - [Epic] Add Language Support: Afroasiatic
  (~480 Million) *(Milestone: Future Features | Open sub-issues: 2)* -
  [#225](https://github.com/bdperkin/findfmt/issues/225),
  [#249](https://github.com/bdperkin/findfmt/issues/249)
- [ ] **[#202](https://github.com/bdperkin/findfmt/issues/202)** - [Epic] Add Language Support: Slavic (~415
  Million) *(Milestone: Future Features | Open sub-issues: 4)* -
  [#226](https://github.com/bdperkin/findfmt/issues/226),
  [#250](https://github.com/bdperkin/findfmt/issues/250),
  [#251](https://github.com/bdperkin/findfmt/issues/251),
  [#252](https://github.com/bdperkin/findfmt/issues/252)
- [ ] **[#203](https://github.com/bdperkin/findfmt/issues/203)** - [Epic] Add Language Support: Austronesian
  (~295 Million) *(Milestone: Future Features | Open sub-issues: 2)* -
  [#227](https://github.com/bdperkin/findfmt/issues/227),
  [#253](https://github.com/bdperkin/findfmt/issues/253)
- [ ] **[#204](https://github.com/bdperkin/findfmt/issues/204)** - [Epic] Add Language Support: Dravidian
  (~270 Million) *(Milestone: Future Features | Open sub-issues: 4)* -
  [#254](https://github.com/bdperkin/findfmt/issues/254),
  [#255](https://github.com/bdperkin/findfmt/issues/255),
  [#256](https://github.com/bdperkin/findfmt/issues/256),
  [#257](https://github.com/bdperkin/findfmt/issues/257)
- [ ] **[#206](https://github.com/bdperkin/findfmt/issues/206)** - [Epic] Add Language Support: Niger–Congo
  (~210 Million) *(Milestone: Future Features | Open sub-issues: 2)* -
  [#259](https://github.com/bdperkin/findfmt/issues/259),
  [#260](https://github.com/bdperkin/findfmt/issues/260)
- [ ] **[#207](https://github.com/bdperkin/findfmt/issues/207)** - [Epic] Add Language Support: Turkic (~165
  Million) *(Milestone: Future Features | Open sub-issues: 2)* -
  [#261](https://github.com/bdperkin/findfmt/issues/261),
  [#262](https://github.com/bdperkin/findfmt/issues/262)
- [ ] **[#208](https://github.com/bdperkin/findfmt/issues/208)** - [Epic] Add Language Support: Other
  Indo-European (~124 Million) *(Milestone: Future Features | Open sub-issues: 2)* -
  [#263](https://github.com/bdperkin/findfmt/issues/263),
  [#264](https://github.com/bdperkin/findfmt/issues/264)
- [ ] **[#209](https://github.com/bdperkin/findfmt/issues/209)** - [Epic] Add Language Support: Uralic (~18
  Million) *(Milestone: Future Features | Open sub-issues: 1)* -
  [#265](https://github.com/bdperkin/findfmt/issues/265)
- [ ] **[#210](https://github.com/bdperkin/findfmt/issues/210)** - [Epic] Add Language Support: Hellenic (~13
  Million) *(Milestone: Future Features | Open sub-issues: 1)* -
  [#266](https://github.com/bdperkin/findfmt/issues/266)
- [ ] **[#211](https://github.com/bdperkin/findfmt/issues/211)** - [Epic] Add Language Support: All Other
  (~200 Million) *(Milestone: Future Features | Open sub-issues: 4)* -
  [#267](https://github.com/bdperkin/findfmt/issues/267),
  [#268](https://github.com/bdperkin/findfmt/issues/268),
  [#269](https://github.com/bdperkin/findfmt/issues/269),
  [#270](https://github.com/bdperkin/findfmt/issues/270)
- [ ] **[#212](https://github.com/bdperkin/findfmt/issues/212)** - [Epic] Add Language Support: Constructive &
  Artificial (~2 Million) *(Milestone: Future Features | Open sub-issues: 0)* - none yet
- [ ] **[#301](https://github.com/bdperkin/findfmt/issues/301)** - [Epic] Investigate BeeWare Briefcase for
  Native Standalone Binary & Console Application Distribution *(Milestone: Future Features | Open sub-issues:
  5)* - [#296](https://github.com/bdperkin/findfmt/issues/296),
  [#297](https://github.com/bdperkin/findfmt/issues/297),
  [#298](https://github.com/bdperkin/findfmt/issues/298),
  [#299](https://github.com/bdperkin/findfmt/issues/299),
  [#300](https://github.com/bdperkin/findfmt/issues/300)
- [ ] **[#863](https://github.com/bdperkin/findfmt/issues/863)** - [Epic] OpenSSF Scorecard 10.0 Maturity &
  Community Governance *(Milestone: Future Features | Open sub-issues: 5)* -
  [#867](https://github.com/bdperkin/findfmt/issues/867),
  [#868](https://github.com/bdperkin/findfmt/issues/868),
  [#869](https://github.com/bdperkin/findfmt/issues/869),
  [#870](https://github.com/bdperkin/findfmt/issues/870),
  [#871](https://github.com/bdperkin/findfmt/issues/871)

______________________________________________________________________

## 5. Milestone Plan

Note: Re-balanced on 2026-10-21 to roughly 3-8 open issues per release. Added v1.0.7, v1.0.8, v1.1.2 and
v1.3.1. Added v1.2.2 on 2026-10-22 for pre-commit and CI config hardening (#470-#474, #476), so v1.2.1 is not
overloaded. Counts include epics and tracking issues.

Renumbered on 2026-10-24 for the 1.1.0 release: #441 (Python 3.11 baseline) is a breaking change, so the next
release from `main` is 1.1.0. Every milestone moved up one minor version in order (v1.0.3-v1.0.8 became
v1.1.0-v1.1.5, v1.1.x became v1.2.x, and so on up to v1.6.x becoming v1.7.x), keeping its issues and theme.
Earlier notes use the old numbers.

Re-planned on 2026-10-24 for the 1.1.0 release: v1.1.0 now holds the release work (epic
[#492](https://github.com/bdperkin/findfmt/issues/492) and its sub-issues, plus #327, #328, #442, and #469).
Its remaining traversal and localization issues moved by theme: #320 → v1.1.1, #323 → v1.1.2, #322 → v1.2.0,
issue #321 → v1.2.1, #355 → v1.2.2, and #215 → v1.1.5.

v1.1.0 was released on 2026-10-24, v1.1.1 on 2026-11-05, v1.1.2 on 2026-11-06, v1.1.3 and v1.1.4 on
2026-11-08, v1.1.5 on 2026-11-09, v1.2.0 on 2026-11-10, v1.2.1 on 2026-11-11, v1.2.2 on 2026-11-13, v1.3.0 and
v1.3.1 on 2026-11-15, v1.3.2 on 2026-11-17, v1.3.3 on 2026-11-18, v1.4.0 on 2026-11-20, v1.4.1 on 2026-11-24,
v1.4.2 on 2026-11-30, v1.4.3 on 2026-12-02, and v1.4.4 on 2026-12-04 (PyPI, GHCR, and GitHub Releases), and
their milestones are closed.

Realigned on 2026-11-09 ahead of v1.2.0: pulled #366 into v1.2.0, closed #311 and #474 as not planned,
promoted the Hybrid Python-Rust engine track (#576-#598) from v1.8.0-v1.8.4 to v1.4.0-v1.4.4 so native Rust
traversal/classification lands before pure-Python extension/ignore pluggability, and shifted subsequent
feature, localization, packaging, and v2.0-prep milestones by one minor version (v1.4.x → v1.5.x, v1.5.x →
v1.6.x, v1.6.0 → v1.7.0, v1.7.0 → v1.8.0, v1.7.1 → v1.8.1).

Re-audited on 2026-11-25 across all 110 open issues: assigned standing Renovate Dependency Dashboard #671 to
Future Features so zero open issues lack a milestone, added follow-up QA/config/CI issues #748-#751, and
rebalanced v1.4.2-v1.4.4 within the 3-8 issues-per-release band by shifting repository-wide config
consolidation and sorting (#742, #751) to v1.4.3 and dedicated GitHub Actions evaluation (#750) to v1.4.4.

Re-audited on 2026-11-30 across all 107 open issues following closure of #590 and #749: verified zero open
issues lack a milestone (49 standing/backlog issues in Future Features and 58 scheduled across v1.4.2-v1.8.1),
added #761, #762, and #767 under Epic #587 in v1.4.2, and confirmed no milestone shifts are needed—keeping
v1.4.2 (5), v1.4.3 (5), and v1.4.4 (5) evenly balanced with #761/#762/#767/#731 landing before v1.4.3 Rust
suppression auditing and config consolidation (#594, #742, #751) and v1.4.4 CI matrix expansion (#596, #750).

Added milestone v1.5.2 on 2026-11-30 ahead of the v1.6.0-v1.7.0 localization track to perform a comprehensive
functional analysis, Rust/Python parity verification, security & fuzz hardening, \<=350-line file
decomposition, documentation synchronization, i18n catalog audit, packaging audit, and Go/No-Go release
readiness check (#781-#805).

Reconciled on 2026-12-01 across all 133 open issues following closure of `#593`, `#594`, Epic `#592`, `#742`,
`#751`, `#807`, and `#815`: added and closed CI shell-extraction evaluation (`#807`) and offline
`--require-hashes` packaging/container hardening (`#815`) in v1.4.3 (0 open), added Trivy scanner integration
(`#818`), `GITHUB_TOKEN` rate-limit resilience & `auto-retry` expansion (`#820`), and Release Drafter `v7`
schema migration (`#821`) under Epic `#595` in v1.4.4 (11 open: Epic `#595` + 9 sub-issues + `#750`), and
expanded Epic `#382` in v1.5.0 with hybrid Rust classifier backends (`#810`-`#814`) alongside updated Python
counterparts (`#112`-`#114`, 9 open), confirming zero open issues lack a milestone (84 scheduled across
v1.4.3-v1.8.1 and 49 in Future Features).

Surgical pre-v1.5 triage on 2026-12-04 following completion of Epic `#595` (`#840`): added pre-tag `v1.4.4`
release-tooling and packaging/Docker documentation fixes (`#841`, `#842`), added native Rust `IgnoreSource`
parity subtask `#843` under `#111` in `v1.5.1`, linked `#833` and `#834` as native sub-issues of Epic `#792`
and promoted `#833` to Quick Wins in `v1.5.2`, deferred Web/PyScript demo `#299` (and Epic `#301`) to Future
Features, created milestone `v2.0.0` separating SemVer-breaking cleanups (`#377`, `#378`, `#844`, `#845`, and
Epic `#350`) from `v1.8.1` `1.x` deprecation prep (`#374`, `#375`, `#376`, `#504`), and wired missing
`Blocked by` edges across `130` open issues (`0` unassigned).

Re-balanced pre-v1.6 milestones on 2026-12-07 following completion of `#813` and `#812` in `v1.5.0` and
addition of OpenSSF Scorecard hardening epics `#862`-`#863` and sub-issues `#864`-`#871`: renamed
pre-localization epics/gate (`#781`, `#785`, `#798`, `#801`, `#805`) from `v1.5.2` to `Pre-v1.6`, created
milestones `v1.5.3`, `v1.5.4`, `v1.5.5`, and `v1.5.6`, and divided the 38 open issues across `v1.5.1` (8),
`v1.5.2` (5), `v1.5.3` (7), `v1.5.4` (7), `v1.5.5` (7), and `v1.5.6` (4) so every release stays within 4-8
issues while aligning cross-milestone epics (`#792` in `v1.5.3`, `#862` in `v1.5.5`, `#801` in `v1.5.6`) with
their final child issues (`131` open issues total; `0` unassigned).

| Milestone       | Theme                                                                                                           | Open Issues |
| --------------- | --------------------------------------------------------------------------------------------------------------- | ----------- |
| v1.5.0          | Pluggable Content Classification Backends (mimetypes, filetype, puremagic)                                      | 0           |
| v1.5.1          | Extended Ignore File Formats (.dockerignore, eslint/prettier/npm/stylelint presets) & Signed Release Provenance | 8           |
| v1.5.2          | Pre-v1.6 Modularity: Source & Tooling \<=350-Line Decomposition & Unit Test Package Layout                      | 5           |
| v1.5.3          | Pre-v1.6 Quality: Unit Test Suite Decomposition & Hybrid Architecture, Parity & Performance Audit               | 7           |
| v1.5.4          | Pre-v1.6 Hardening: Application Security Audit, 100% Coverage Assurance & Adversarial Fuzzing                   | 7           |
| v1.5.5          | Pre-v1.6 Freeze: OpenSSF Scorecard Governance, API Contract Freeze & Documentation Synchronization              | 7           |
| v1.5.6          | Pre-v1.6 Readiness: i18n Pipeline Audit, Packaging Compliance & Go/No-Go Release Verification                   | 4           |
| v1.6.0          | Tier 1 Localizations (zh_CN, hi) & BiDi Rendering Strategy                                                      | 3           |
| v1.6.1          | Tier 2 Localizations (bn, ur, pt) & RTL Table/Tree Rendering                                                    | 7           |
| v1.6.2          | Tier 2 Localizations (ar, ru, id)                                                                               | 3           |
| v1.7.0          | Tier 3 Localizations (pa, pt_BR, it, ko, tr, vi)                                                                | 7           |
| v1.8.0          | Native Standalone Binary Distribution Evaluation (BeeWare Briefcase) — gated on #300 decision                   | 4           |
| v1.8.1          | v2.0 Transition Prep: 1.x Deprecation Warnings & Option Aliases                                                 | 4           |
| v2.0.0          | Major Release: Breaking CLI Flag, Entry-Point, Config-Key & Keyword-Only API Cleanups                           | 5           |
| Future Features | Future feature enhancements and unplanned capabilities deferred beyond the scheduled roadmap.                   | 58          |
