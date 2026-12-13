#!/bin/sh
# Build or select a native findfmt wheel inside the Dockerfile builder stage (#593, #815).
#
# Wheel resolution order:
#   1. Pre-built native platform wheel in ${SRC_DIR}/dist/ (skipping *-none-any.whl).
#   2. Release sdist in ${SRC_DIR}/dist/findfmt-*.tar.gz compiled via uv + cargo.
#   3. Workspace source tree (${SRC_DIR}) compiled via uv + cargo (honoring FINDFMT_VERSION).
set -eu

SRC_DIR="${FINDFMT_CONTAINER_SRC_DIR:-/src}"
VENV_DIR="${UV_PROJECT_ENVIRONMENT:-/opt/findfmt}"
BUILD_PYTHON="${UV_PYTHON:-/usr/local/bin/python3}"
UV_BIN="${FINDFMT_CONTAINER_UV_BIN:-uv}"
if [ -n "${FINDFMT_CONTAINER_WORK_DIR:-}" ]; then
  WORK_DIR="$FINDFMT_CONTAINER_WORK_DIR"
else
  WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/findfmt-wheel-work.XXXXXX")"
fi

NATIVE_WHEELS_DIR="${WORK_DIR}/native-wheels"
BUILT_WHEEL_DIR="${WORK_DIR}/built-wheel"
WHEEL_REQ_FILE="${WORK_DIR}/wheel-requirements.txt"

cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

mkdir -p "$NATIVE_WHEELS_DIR" "$BUILT_WHEEL_DIR"

compute_sha256() {
  target_file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    hash_out="$(sha256sum "$target_file")"
  elif command -v shasum >/dev/null 2>&1; then
    hash_out="$(shasum -a 256 "$target_file")"
  else
    echo "error: neither sha256sum nor shasum is available to compute SHA-256 digests" >&2
    exit 1
  fi
  printf '%s\n' "${hash_out%% *}"
}

wheel_version_from_path() {
  whl_name="${1##*/}"
  whl_rest="${whl_name#findfmt-}"
  whl_ver="${whl_rest%%-*}"
  if [ -z "$whl_ver" ] || [ "$whl_ver" = "$whl_name" ] || [ "$whl_ver" = "$whl_rest" ]; then
    echo "error: invalid findfmt wheel filename '${whl_name}'" >&2
    exit 1
  fi
  printf '%s\n' "$whl_ver"
}

install_hashed_wheels_from_dir() {
  wheels_dir="$1"
  expected_ver=""
  hash_args=""
  for whl in "$wheels_dir"/findfmt-*.whl; do
    [ -f "$whl" ] || continue
    whl_ver="$(wheel_version_from_path "$whl")" || exit 1
    if [ -z "$expected_ver" ]; then
      expected_ver="$whl_ver"
    elif [ "$whl_ver" != "$expected_ver" ]; then
      echo "error: mismatched findfmt wheel versions in ${wheels_dir} (${expected_ver} vs ${whl_ver})" >&2
      exit 1
    fi
    whl_sha="$(compute_sha256 "$whl")" || exit 1
    hash_args="${hash_args} --hash=sha256:${whl_sha}"
  done

  if [ -z "$expected_ver" ]; then
    return 1
  fi

  printf 'findfmt==%s%s\n' "$expected_ver" "$hash_args" >"$WHEEL_REQ_FILE"

  "$UV_BIN" pip install \
    --no-config \
    --python "$VENV_DIR" \
    --no-deps \
    --no-index \
    --offline \
    --find-links "$wheels_dir" \
    --only-binary findfmt \
    --require-hashes \
    -r "$WHEEL_REQ_FILE"
}

try_install_prebuilt_native_wheel() {
  native_count=0
  for whl in "$SRC_DIR"/dist/findfmt-*.whl; do
    [ -f "$whl" ] || continue
    case "$whl" in
      *-none-any.whl)
        continue
        ;;
    esac
    cp "$whl" "$NATIVE_WHEELS_DIR"/
    native_count=$((native_count + 1))
  done

  if [ "$native_count" -eq 0 ]; then
    return 1
  fi

  install_hashed_wheels_from_dir "$NATIVE_WHEELS_DIR"
}

build_and_install_native_wheel() {
  set -- "$SRC_DIR"/dist/findfmt-*.tar.gz
  if [ "$#" -eq 1 ] && [ -f "$1" ]; then
    "$UV_BIN" build --wheel --python "$BUILD_PYTHON" --out-dir "$BUILT_WHEEL_DIR" "$1"
  elif [ "$#" -gt 1 ]; then
    echo "expected at most one findfmt sdist in dist/" >&2
    exit 1
  elif [ -n "${FINDFMT_VERSION:-}" ]; then
    export SETUPTOOLS_SCM_PRETEND_VERSION_FOR_FINDFMT="$FINDFMT_VERSION"
    export SETUPTOOLS_SCM_PRETEND_VERSION="$FINDFMT_VERSION"
    "$UV_BIN" build --wheel --python "$BUILD_PYTHON" --out-dir "$BUILT_WHEEL_DIR" "$SRC_DIR"
  else
    "$UV_BIN" build --wheel --python "$BUILD_PYTHON" --out-dir "$BUILT_WHEEL_DIR" "$SRC_DIR"
  fi

  set -- "$BUILT_WHEEL_DIR"/findfmt-*.whl
  if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
    echo "expected exactly one compiled native findfmt wheel in $BUILT_WHEEL_DIR" >&2
    exit 1
  fi

  install_hashed_wheels_from_dir "$BUILT_WHEEL_DIR"
}

if ! try_install_prebuilt_native_wheel; then
  build_and_install_native_wheel
fi

"$UV_BIN" pip check --python "$VENV_DIR"
"$VENV_DIR/bin/python3" -c "import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()"
