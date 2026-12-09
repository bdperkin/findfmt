#!/bin/sh
# Generate deterministic SHA256SUMS manifests and stage signed Sigstore/in-toto bundles (#864).
set -eu

compute_and_verify_sha256_manifest() {
  manifest_file="$1"
  shift
  if [ -n "${SHA256SUM_BIN:-}" ]; then
    "$SHA256SUM_BIN" -- "$@" >"$manifest_file"
    "$SHA256SUM_BIN" -c "$manifest_file"
  elif command -v sha256sum >/dev/null 2>&1; then
    sha256sum -- "$@" >"$manifest_file"
    sha256sum -c "$manifest_file"
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 -- "$@" >"$manifest_file"
    shasum -a 256 -c "$manifest_file"
  else
    echo "error: neither sha256sum nor shasum is available to compute SHA-256 digests" >&2
    exit 1
  fi
}

generate_checksums() {
  if [ "$#" -gt 2 ]; then
    echo "usage: $0 generate-checksums [dist-dir] [output-manifest]" >&2
    exit 2
  fi
  dist_dir="${1:-dist}"
  output_manifest="${2:-release-provenance/SHA256SUMS}"
  if [ ! -d "$dist_dir" ]; then
    echo "error: distribution directory not found: ${dist_dir}" >&2
    exit 1
  fi
  manifest_dir="$(dirname "$output_manifest")"
  mkdir -p "$manifest_dir"
  abs_manifest="$(cd "$manifest_dir" && pwd)/$(basename "$output_manifest")"

  (
    LC_ALL=C
    export LC_ALL
    cd "$dist_dir"
    set -- *
    if [ "$#" -lt 2 ] || [ ! -f "$1" ]; then
      echo "error: expected at least 2 distribution files in ${dist_dir}" >&2
      exit 1
    fi
    compute_and_verify_sha256_manifest "$abs_manifest" "$@"
  )
}

stage_bundles() {
  if [ "$#" -gt 3 ]; then
    echo "usage: $0 stage-bundles [bundle-path] [output-dir] [release-tag]" >&2
    exit 2
  fi
  bundle_path="${1:-${ATTESTATION_BUNDLE_PATH:-}}"
  output_dir="${2:-release-provenance}"
  release_tag="${3:-${RELEASE_TAG:-}}"
  jq_bin="${JQ_BIN:-jq}"

  if [ -z "$bundle_path" ] || [ ! -s "$bundle_path" ]; then
    echo "error: non-empty attestation bundle required: ${bundle_path}" >&2
    exit 1
  fi
  manifest_path="${output_dir}/SHA256SUMS"
  if [ ! -s "$manifest_path" ]; then
    echo "error: non-empty SHA256SUMS manifest required at ${manifest_path}" >&2
    exit 1
  fi

  dist_count="$(wc -l <"$manifest_path" | tr -d '[:space:]')"
  expected_subjects=$((dist_count + 1))
  EXPECTED_SUBJECTS="$expected_subjects" "$jq_bin" -e '
    .dsseEnvelope.payloadType == "application/vnd.in-toto+json" and
    (.dsseEnvelope.payload | @base64d | fromjson |
      ._type == "https://in-toto.io/Statement/v1" and
      .predicateType == "https://slsa.dev/provenance/v1" and
      (.subject | length) == (env.EXPECTED_SUBJECTS | tonumber) and
      any(.subject[]; .name == "SHA256SUMS"))
  ' "$bundle_path" >/dev/null

  if ! printf '%s\n' "$release_tag" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'; then
    echo "error: invalid vMAJOR.MINOR.PATCH release tag: ${release_tag}" >&2
    exit 1
  fi
  release_version="${release_tag#v}"

  cp "$bundle_path" "${output_dir}/findfmt-${release_version}-provenance.sigstore.json"
  cp "$bundle_path" "${output_dir}/findfmt-${release_version}.intoto.jsonl"
}

mode="${1:-}"
[ "$#" -gt 0 ] && shift

case "$mode" in
  generate-checksums)
    generate_checksums "$@"
    ;;
  stage-bundles)
    stage_bundles "$@"
    ;;
  *)
    echo "usage: $0 {generate-checksums|stage-bundles} ..." >&2
    exit 2
    ;;
esac
