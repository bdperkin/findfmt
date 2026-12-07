# Multi-stage slim container build for findfmt using uv and a digest-pinned Rust toolchain (#328, #593).
#
# Supports three wheel sources in priority order (implemented in tools/container_install_wheel.sh):
#   1. Pre-built native platform wheel in dist/ (e.g. findfmt-*-abi3-*linux*.whl from release matrices).
#   2. Release sdist in dist/findfmt-*.tar.gz, compiled inside builder with exact release version metadata.
#   3. Workspace sources (pyproject.toml, src/, findfmt_rs/), compiled inside builder via uv + cargo.
FROM rust:1.100-slim-bookworm@sha256:7c7d4eb4d05b7781187a327809466cfddf29753f6defdc3d19a0e291951b7a37 AS rust_toolchain

FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim@sha256:7cf77f594be8042dab6daa9fe326f90962252268b4f120a7f5dccce4d947e6c1 AS builder

# Minimal C linker required by rustc/maturin when compiling the findfmt._rust_ext cdylib.
# hadolint ignore=DL3008
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libc6-dev && \
    rm -rf /var/lib/apt/lists/*

COPY --from=rust_toolchain /usr/local/cargo /usr/local/cargo
COPY --from=rust_toolchain /usr/local/rustup /usr/local/rustup

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON=/usr/local/bin/python3 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/findfmt \
    RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH="/usr/local/cargo/bin:${PATH}"

WORKDIR /src

# Runtime dependencies at the exact versions pinned in uv.lock (no dev groups, no project).
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --python /usr/local/bin/python3

# Cache locked Cargo crate downloads separately before copying Python/Rust source files.
COPY README.md ./
COPY findfmt_rs/Cargo.toml findfmt_rs/Cargo.lock ./findfmt_rs/
RUN mkdir -p findfmt_rs/src && \
    printf '//! Cached dependency stub.\n' > findfmt_rs/src/lib.rs && \
    cargo fetch --locked --manifest-path findfmt_rs/Cargo.toml && \
    rm -rf findfmt_rs/src

# Copy build inputs (and optional dist/ release wheels or sdist filtered by .dockerignore).
COPY . /src/

ARG FINDFMT_VERSION=""

# Install a pre-built native platform wheel from dist/ if compatible; otherwise compile a native
# abi3 wheel from dist/*.tar.gz or workspace sources, install --no-deps, and verify _rust_ext.
RUN /src/tools/container_install_wheel.sh

# Runtime Stage
FROM python:3.14-slim-bookworm@sha256:e60ad028afdcdd14772a3d46decf0eaf616720f9102aeb4397a2045ff6718c3d AS runtime

LABEL org.opencontainers.image.title="findfmt" \
      org.opencontainers.image.description="A .gitignore-aware file discovery and classification suite" \
      org.opencontainers.image.url="https://github.com/bdperkin/findfmt" \
      org.opencontainers.image.source="https://github.com/bdperkin/findfmt" \
      org.opencontainers.image.licenses="MIT"

# Apply Debian security patches and strip unused base-image package installers (#818).
RUN apt-get update && \
    apt-get upgrade -y --no-install-recommends && \
    rm -rf /var/lib/apt/lists/* \
        /usr/local/bin/pip* \
        /usr/local/lib/python*/ensurepip \
        /usr/local/lib/python*/site-packages/pip* \
        /usr/local/lib/python*/site-packages/setuptools* \
        /usr/local/lib/python*/site-packages/wheel*

# Only the virtual environment: no uv, no Rust/C build tooling. Both stages share /usr/local/bin/python3.
COPY --from=builder /opt/findfmt /opt/findfmt
ENV PATH="/opt/findfmt/bin:${PATH}"

# Security: Non-privileged user
RUN useradd -m -u 1000 appuser && \
    mkdir -p /workspace && \
    chown -R appuser:appuser /workspace

USER appuser
WORKDIR /workspace

ENTRYPOINT ["findfmt"]
CMD ["--help"]
