#!/bin/sh
# Build or select a native findfmt wheel inside the Dockerfile builder stage (#593).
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
WORK_DIR="${FINDFMT_CONTAINER_WORK_DIR:-/tmp/findfmt-wheel-work}"

NATIVE_WHEELS_DIR="${WORK_DIR}/native-wheels"
BUILT_WHEEL_DIR="${WORK_DIR}/built-wheel"

cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

mkdir -p "$NATIVE_WHEELS_DIR" "$BUILT_WHEEL_DIR"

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

  "$UV_BIN" pip install \
    --python "$VENV_DIR" \
    --no-deps \
    --no-index \
    --find-links "$NATIVE_WHEELS_DIR" \
    --only-binary findfmt \
    findfmt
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

  "$UV_BIN" pip install --python "$VENV_DIR" --no-deps "$1"
}

if ! try_install_prebuilt_native_wheel; then
  build_and_install_native_wheel
fi

"$UV_BIN" pip check --python "$VENV_DIR"
"$VENV_DIR/bin/python3" -c "import findfmt, findfmt._rust_ext; assert findfmt.is_rust_backend_active()"
