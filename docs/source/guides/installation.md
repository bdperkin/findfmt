# Installation

`findfmt` supports multiple installation methods across Linux, macOS, Windows, and containerized environments.
It requires Python 3.11 or newer and is tested on Python 3.11 through 3.15. On Python 3.10, pin the 1.0 series
with `findfmt<1.1`; see [Upgrading to findfmt 1.1](upgrading.md).

## 1. Installation Methods

### 1.1. Standalone Execution with `uvx` (Recommended)

Run `findfmt` immediately without an explicit installation step using `uvx`:

```bash
uvx findfmt --help
uvx findfmt -t python
```

### 1.2. Isolated User Installation with `uv`

Install `findfmt` into an isolated user tool environment managed by `uv`:

```bash
uv tool install findfmt
```

Upgrade to the latest release at any time:

```bash
uv tool upgrade findfmt
```

### 1.3. Isolated User Installation with `pipx`

Install `findfmt` as an isolated application using `pipx`:

```bash
pipx install findfmt
pipx upgrade findfmt
```

### 1.4. Project Dependency with `uv` or `pip`

Add `findfmt` as a project dependency in a managed virtual environment:

```bash
# Using uv
uv add findfmt

# Using pip
pip install findfmt

# Optional pure-Python magic-number signature extra (--classifier filetype)
pip install 'findfmt[filetype]'

# Optional pure-Python deep magic & container extra (--classifier puremagic; Python >=3.12)
pip install 'findfmt[puremagic]'
```

### 1.5. Container Image via GitHub Container Registry

Pre-built minimal container images are published to the GitHub Container Registry (`ghcr.io`):

```bash
docker pull ghcr.io/bdperkin/findfmt:latest
```

Each release image installs the same native wheel as the PyPI release, reports that version, and carries
signed build provenance and `CycloneDX` `SBOM` attestations (`actions/attest`). After authenticating Docker to
`ghcr.io` (`gh auth token | docker login ghcr.io -u <github-username> --password-stdin`, required by `gh` when
inspecting `oci://` URIs), verify an image before running it (pass the `@sha256:<digest>` printed by
`docker pull` to both `gh attestation verify` and `docker run` to pin the exact pulled image):

```bash
gh attestation verify oci://ghcr.io/bdperkin/findfmt:latest --owner bdperkin
```

To build the image locally from a repository checkout, run `docker build` directly—the multi-stage
`Dockerfile` compiles a native `cp311-abi3` wheel inside its digest-pinned Rust builder stage when `dist/` is
empty (while preferring a prebuilt native Linux wheel in `dist/` when present) and copies only the
`/opt/findfmt` virtual environment into the runtime image:

```bash
docker build -t findfmt .
```

### 1.6. Source Installation

For local development or building from a Git checkout (requires a stable Rust `>=1.93` toolchain by default;
set `HATCH_MATURIN_DISABLE=1` on hosts with a prebuilt `maturin` PEP 517 wheel to skip `findfmt_rs` Cargo
compilation, such as `HATCH_MATURIN_DISABLE=1 uv build --wheel`, whereas platforms without a `maturin` wheel
such as FreeBSD can install the published `py3-none-any.whl` directly via `pip install findfmt`):

```bash
git clone https://github.com/bdperkin/findfmt.git
cd findfmt
uv sync --all-groups
uv run findfmt --help
```

## 2. Platform Notes

### 2.1. Linux

`findfmt` runs on modern Linux distributions across Tier 1 (`x86_64`, `aarch64`) and Tier 2 (`armv7l` and
other architectures tracked in [#838](https://github.com/bdperkin/findfmt/issues/838)) targets:

- **Prebuilt Native & Pure-Python Wheels**: On `CPython` `3.11+`, `x86_64` and `aarch64` install prebuilt
  `cp311-abi3` native Rust wheels on both `glibc`-based distributions (`manylinux_2_17`: Ubuntu, Debian,
  Fedora, openSUSE, Arch) and `musl`-based distributions (`musllinux_1_2`: Alpine Linux). Non-`abi3`
  interpreters (such as `PyPy`) and Tier 2 architectures such as `armv7l` automatically install the universal
  pure-Python `py3-none-any.whl` wheel without requiring Cargo unless compiled from source.

- **User Binary PATH**: When installing via `uv tool install` or `pipx`, ensure `~/.local/bin` is present in
  your shell `PATH`:

  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```

- **Paging Support**: Terminal paging automatically leverages your system `PAGER` or `LESS` environment
  settings when output exceeds the terminal window height.

### 2.2. macOS

`findfmt` supports macOS 12 (Monterey) and later across both Apple Silicon (`arm64`) and Intel (`x86_64`)
hardware:

- **Terminal Emulators**: Native macOS Terminal.app and third-party emulators such as iTerm2 support ANSI
  color styling and clickable OSC 8 terminal hyperlinks (`--hyperlink`).

- **File System Case-Sensitivity**: macOS defaults to APFS case-preserving but case-insensitive semantics.
  Pattern searches (`-P`, `-I`) evaluate patterns strictly unless `--ignore-case` is specified.

- **Homebrew Python**: Ensure that `uv` or `pipx` references your preferred Python installation:

  ```bash
  brew install uv
  uv tool install findfmt
  ```

### 2.3. Windows & Windows Subsystem for Linux (WSL)

`findfmt` executes natively on Windows 10/11 and within Windows Subsystem for Linux (WSL/WSL2):

- **Native Windows Execution**: Run `findfmt` within PowerShell, Command Prompt, or Windows Terminal:

  ```powershell
  uv tool install findfmt
  findfmt -t python
  ```

- **Path Separators**: Both forward slashes (`/`) and backslashes (`\`) are recognized in path arguments.
  Output listings adhere to POSIX style for cross-platform script consistency.

- **Symbolic Link Permissions**: Following directory symlinks (`-l` or `--follow-links`) on native Windows
  requires either Windows Developer Mode enabled or an elevated Administrator prompt due to underlying Windows
  security policies.

- **Windows Subsystem for Linux (WSL2)**: For workflows tightly coupled with Unix pipes and shell scripts,
  running `findfmt` inside WSL2 provides native Linux filesystem performance and POSIX semantics.

### 2.4. Docker & Container Environments

When executing `findfmt` within containerized pipelines, mount your project directory into the container
workspace:

```bash
# Docker invocation
docker run --rm \
  -v "$(pwd):/workspace:ro" \
  -w /workspace \
  ghcr.io/bdperkin/findfmt:latest -t python

# Podman invocation with rootless user namespace
podman run --rm \
  -v "$(pwd):/workspace:ro,Z" \
  -w /workspace \
  ghcr.io/bdperkin/findfmt:latest -t shell -0
```

```{tip}
Mount project source directories with the read-only flag (`:ro` or `:ro,Z` for container volume
labels) to guarantee that discovery operations cannot mutate repository files.
```

## 3. Verification & Diagnostics

Verify that your installation is functioning and display runtime diagnostic information:

```bash
# Display version and release tag
findfmt --version

# Display comprehensive runtime diagnostics
findfmt --diagnostics

# List all supported format and content tags
findfmt --known-tags
```
