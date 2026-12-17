#!/bin/sh
# Audit Python (uv.lock) and Rust (findfmt_rs/Cargo.lock, findfmt_rs/fuzz/Cargo.lock) advisories (#597, #804).
set -eu

if [ "$#" -ne 0 ]; then
  echo "usage: $0" >&2
  exit 2
fi

cargo_bin="${CARGO_BIN:-cargo}"
uv_bin="${UV_BIN:-uv}"
cargo_manifest="${FINDFMT_CARGO_MANIFEST:-findfmt_rs/Cargo.toml}"
cargo_lock="${FINDFMT_CARGO_LOCK:-findfmt_rs/Cargo.lock}"
fuzz_cargo_lock="${FINDFMT_FUZZ_CARGO_LOCK:-findfmt_rs/fuzz/Cargo.lock}"

if [ ! -f "$cargo_manifest" ]; then
  echo "error: Cargo manifest not found at '${cargo_manifest}'" >&2
  exit 1
fi
if [ ! -f "$cargo_lock" ]; then
  echo "error: Cargo lockfile not found at '${cargo_lock}'" >&2
  exit 1
fi
if [ ! -f "$fuzz_cargo_lock" ]; then
  echo "error: Fuzz Cargo lockfile not found at '${fuzz_cargo_lock}'" >&2
  exit 1
fi

work_tmp="$(mktemp -d "${TMPDIR:-/tmp}/findfmt-security-audit.XXXXXX")"
cleanup() {
  rm -rf "$work_tmp"
}
trap cleanup EXIT

# RUSTSEC-2024-0436 (`paste` 1.0.15 unmaintained informational notice) is recorded in
# `Cargo.lock` only via non-default `classifier-magika`'s macOS target edge (`magika-tract-runtime
# -> tract-metal -> metal`); it is absent from default builds and unused at runtime (`findfmt_rs`
# pins `Backend::Cpu`) (#814).
"$cargo_bin" audit --file "$cargo_lock" --deny warnings --ignore RUSTSEC-2024-0436
"$cargo_bin" audit --file "$fuzz_cargo_lock" --deny warnings
"$cargo_bin" deny --manifest-path "$cargo_manifest" check

# Verify SHA-256 distribution digests against uv.lock before offline pip-audit collection.
"$uv_bin" sync --locked --all-groups

audit_req="${work_tmp}/locked-audit-requirements.txt"
"$uv_bin" export \
  --quiet \
  --frozen \
  --all-groups \
  --no-emit-project \
  --format=requirements-txt \
  --hashes \
  --output-file "$audit_req"

"$uv_bin" run --no-sync pip-audit \
  --strict \
  --require-hashes \
  --disable-pip \
  --progress-spinner off \
  -r "$audit_req"
