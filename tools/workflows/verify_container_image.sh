#!/bin/sh
# Verify a built findfmt container image's version, stripped build toolchains, and active Rust backend (#328, #593, #807).
set -eu

image="${1:-}"
raw_version="${2:-${RELEASE_TAG:-}}"
if [ -z "$image" ] || [ -z "$raw_version" ]; then
  echo "usage: $0 <image-tag> <version-or-v-tag>" >&2
  exit 2
fi

engine="${CONTAINER_ENGINE:-docker}"
expected="findfmt ${raw_version#v}"
actual="$("$engine" run --rm "$image" --version)"
printf '%s\n' "$actual"
if [ "$actual" != "$expected" ]; then
  echo "error: container reported '${actual}', expected '${expected}'" >&2
  exit 1
fi

"$engine" run --rm --entrypoint sh "$image" -c \
  "for tool in uv uvx pip pip3 cargo rustc rustup; do if command -v \"\$tool\" >/dev/null 2>&1; then echo \"leaked build tool: \$tool\" >&2; exit 1; fi; done"

"$engine" run --rm --entrypoint python3 "$image" -c \
  'import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()'
