# Project Governance

This document defines the governance model, roles and responsibilities, access continuity plan, and
contribution provenance policy for `findfmt` (`bdperkin/findfmt`).

## 1. Governance Model

`findfmt` operates under a transparent **Project Lead (Benevolent Dictator)** governance model suited to a
focused open-source developer tool:

- **Open Discussion & Consensus Seeking**: Feature proposals, architectural changes, and deprecations are
  discussed publicly through [GitHub Issues](https://github.com/bdperkin/findfmt/issues) (using structured
  issue forms and `type:rfc` labels) and [Pull Requests](https://github.com/bdperkin/findfmt/pulls). Community
  feedback is solicited and weighed on technical merit, maintainability, security impact, and alignment with
  the [API Stability Policy](https://bdperkin.github.io/findfmt/api/stability.html).
- **Decision Authority & Dispute Resolution**: Final technical, release, and roadmap decisions rest with the
  Project Lead. If a disagreement cannot be resolved through pull-request or issue discussion, the Project
  Lead documents the decision rationale publicly on the issue or pull request before closing or merging. All
  community interactions are governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
- **Automated Quality & Security Guardrails**: All changes to `main`—including those authored by the Project
  Lead—must pass through pull requests enforced by a GitHub Repository Ruleset (`Protect main`, empty bypass
  list), linear squash history, 100% Python and Rust test coverage, static analysis, and security gates
  documented in [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## 2. Roles and Responsibilities

### 2.1. Project Lead & Maintainer

- **Current Holder**: Brandon Perkins (`@bdperkin`, `bdperkin@gmail.com`)
- **Responsibilities**:
  - Sets technical direction, milestone planning ([TODO.md](TODO.md)), and public API stability commitments.
  - Reviews and merges community pull requests and evaluates issues and security advisories.
  - Manages cryptographic releases, PyPI/GHCR publications, and GitHub Repository Ruleset policies.
  - Maintains compliance with the [OpenSSF Best Practices](https://www.bestpractices.dev/projects/15282)
    program, OpenSSF Scorecard controls, and dependency security audits.
  - Enforces the [Code of Conduct](CODE_OF_CONDUCT.md) and coordinates private vulnerability disclosures under
    [SECURITY.md](SECURITY.md).

### 2.2. Contributors

- Anyone who submits bug reports, feature proposals, documentation improvements, translations, or pull
  requests.
- Contributors follow the coding, testing, accessibility, and commit sign-off standards in
  [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

### 2.3. Triage & Community Reviewers

- Active community members who help reproduce issues, review pull requests, test release candidates, or
  maintain localization catalogs.
- Community reviews inform merge readiness and are recognized in release notes and pull requests.

### 2.4. Path to Co-Maintainership

`findfmt` welcomes additional maintainers as the community grows. Contributors who demonstrate sustained,
high-quality technical contributions, adherence to the project's security and 100%-coverage engineering
standards, and constructive Code of Conduct stewardship over multiple release cycles may be invited by the
Project Lead to become co-maintainers with triage or repository write privileges. Upon onboarding a second
maintainer, the project will also enable mandatory peer-approval reviews on the `main` Repository Ruleset.

## 3. Access Continuity & Succession Plan

To ensure `findfmt` can continue operating with minimal interruption—including triaging issues, reviewing and
merging pull requests, and publishing security or feature releases **within 7 days**—if the Project Lead is
incapacitated, unreachable, or steps down:

1. **Encrypted Offline Recovery Kit (7-Day Emergency Access)**: Emergency operational instructions and
   recovery credentials for GitHub repository administration, PyPI, TestPyPI, GitHub Container Registry
   (GHCR), Read the Docs, and the OpenSSF Best Practices portal (Project 15282) are maintained in an encrypted
   offline lockbox accessible to a trusted designated successor. Estate and succession instructions authorize
   the successor to restore repository access, manage issues, accept changes, publish releases, or transfer
   stewardship to a qualified community maintainer within 7 days if the Project Lead is incapacitated,
   unreachable, or unable to continue.
2. **GitHub Account Successor**: A designated GitHub Account Successor is also configured in GitHub account
   settings as a secondary, platform-native estate transfer mechanism.
3. **Keyless Automated Release Infrastructure**: Production publishing to PyPI, TestPyPI, GHCR, and GitHub
   Releases relies on ephemeral GitHub Actions OpenID Connect (OIDC) Trusted Publishing rather than personal
   API tokens stored on a single developer workstation, allowing any authorized repository maintainer to cut
   signed, attested releases directly from tagged commits.
4. **Permissive Open-Source Licensing**: All source code and documentation are published under the permissive
   [MIT License](LICENSE), ensuring uninterrupted legal rights for community continuation or stewardship
   transfer.

## 4. Bus Factor & Resilience Roadmap

`findfmt` is currently maintained by a single Project Lead (`bus factor = 1`). To minimize operational risk
while growing the contributor base toward a bus factor of `2` or more:

- **Comprehensive Engineering Documentation**: Architecture, module boundaries, hybrid Python-Rust build
  workflows, release recovery runbooks, and threat models are documented in [AGENTS.md](AGENTS.md),
  [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and the
  [Sphinx documentation](https://bdperkin.github.io/findfmt).
- **Reproducible Automation**: Local verification (`tools/verify_quality.py`), release automation
  (`.github/workflows/release.yml`), and 100% statement and branch coverage minimize undocumented tribal
  knowledge.
- **Planned Co-Maintainer Onboarding**: Growing to at least two active maintainers—and enabling mandatory peer
  PR approvals alongside `bus_factor >= 2`—is tracked on the project's long-term roadmap.

## 5. Contribution Provenance (DCO)

All code and documentation contributions to `findfmt` are accepted under the
[Developer Certificate of Origin (DCO) version 1.1](https://developercertificate.org/). Contributors affirm
their legal right to submit each change by signing off every commit with `git commit -s` (`Signed-off-by:`),
as detailed in [CONTRIBUTING.md](CONTRIBUTING.md#5-commit-guidelines).
