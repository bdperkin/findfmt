#!/bin/sh
# Build findfmt_rs cargo-fuzz harnesses and execute each binary against the seed corpus (#590, #807).
set -eu

fuzz_dir="${FINDFMT_FUZZ_DIR:-findfmt_rs/fuzz}"
cargo_bin="${CARGO_BIN:-cargo}"
target_dir="${CARGO_TARGET_DIR:-${fuzz_dir}/target}"

set -- "$fuzz_dir"/seed_corpus/*.txt
if [ ! -f "$1" ]; then
  echo "error: no seed corpus files found in '${fuzz_dir}/seed_corpus/'" >&2
  exit 1
fi

"$cargo_bin" build --manifest-path "${fuzz_dir}/Cargo.toml" --locked --bins

ran=0
for target_src in "$fuzz_dir"/fuzz_targets/*.rs; do
  [ -f "$target_src" ] || continue
  target_name="$(basename "$target_src" .rs)"
  bin_path="${target_dir}/debug/${target_name}"
  if [ ! -x "$bin_path" ] && [ -x "${bin_path}.exe" ]; then
    bin_path="${bin_path}.exe"
  fi
  "$bin_path" "$@"
  ran=$((ran + 1))
done

if [ "$ran" -eq 0 ]; then
  echo "error: no fuzz target sources found in '${fuzz_dir}/fuzz_targets/'" >&2
  exit 1
fi
