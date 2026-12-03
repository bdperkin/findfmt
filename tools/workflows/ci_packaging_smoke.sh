#!/bin/sh
# Cross-platform packaging smoke-test helpers for _ci-packaging.yml (#358, #475, #496, #594, #771, #807, #815).
set -eu

uv_bin="${UV_BIN:-uv}"
smoke_script="${FINDFMT_SMOKE_WHEEL_SCRIPT:-tools/smoke_wheel.py}"
work_tmp="$(mktemp -d "${TMPDIR:-/tmp}/findfmt-packaging-smoke.XXXXXX")"

cleanup() {
  rm -rf "$work_tmp"
}
trap cleanup EXIT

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

archive_version() {
  kind="$1"
  archive_name="${2##*/}"
  if [ "$kind" = "sdist" ]; then
    rest="${archive_name#findfmt-}"
    ver="${rest%.tar.gz}"
    if [ -z "$ver" ] || [ "$ver" = "$archive_name" ] || [ "$ver" = "$rest" ]; then
      echo "error: invalid findfmt sdist filename '${archive_name}'" >&2
      exit 1
    fi
  else
    rest="${archive_name#findfmt-}"
    ver="${rest%%-*}"
    if [ -z "$ver" ] || [ "$ver" = "$archive_name" ] || [ "$ver" = "$rest" ]; then
      echo "error: invalid findfmt wheel filename '${archive_name}'" >&2
      exit 1
    fi
  fi
  printf '%s\n' "$ver"
}

install_locked_deps() {
  target_env="$1"
  include_build="$2"
  deps_req="${work_tmp}/locked-deps.txt"
  if [ "$include_build" = "1" ]; then
    "$uv_bin" export \
      --frozen \
      --no-dev \
      --group build \
      --no-emit-project \
      --format=requirements-txt \
      --hashes \
      --output-file "$deps_req"
  else
    "$uv_bin" export \
      --frozen \
      --no-dev \
      --no-emit-project \
      --format=requirements-txt \
      --hashes \
      --output-file "$deps_req"
  fi
  "$uv_bin" pip install \
    --no-config \
    --python "$target_env" \
    --no-deps \
    --require-hashes \
    -r "$deps_req"
}

install_local_archive() {
  kind="$1"
  target_env="$2"
  archive_path="$3"
  links_dir="${work_tmp}/archive-links"
  archive_req="${work_tmp}/archive-req.txt"
  rm -rf "$links_dir"
  mkdir -p "$links_dir"
  cp "$archive_path" "$links_dir"/

  pkg_ver="$(archive_version "$kind" "$archive_path")"
  pkg_sha="$(compute_sha256 "$archive_path")"
  printf 'findfmt==%s --hash=sha256:%s\n' "$pkg_ver" "$pkg_sha" >"$archive_req"

  if [ "$kind" = "sdist" ]; then
    "$uv_bin" pip install \
      --no-config \
      --python "$target_env" \
      --no-build-isolation \
      --no-deps \
      --no-index \
      --offline \
      --find-links "$links_dir" \
      --no-binary findfmt \
      --require-hashes \
      -r "$archive_req"
  else
    "$uv_bin" pip install \
      --no-config \
      --python "$target_env" \
      --no-deps \
      --no-index \
      --offline \
      --find-links "$links_dir" \
      --only-binary findfmt \
      --require-hashes \
      -r "$archive_req"
  fi
}

resolve_venv_python() {
  venv_path="$1"
  if [ -x "${venv_path}/bin/python" ]; then
    printf '%s\n' "${venv_path}/bin/python"
  elif [ -x "${venv_path}/Scripts/python.exe" ]; then
    printf '%s\n' "${venv_path}/Scripts/python.exe"
  else
    echo "error: no python interpreter found in virtualenv '${venv_path}'" >&2
    exit 1
  fi
}

parse_env_and_archive() {
  subcmd="$1"
  shift
  OPT_PYTHON=""
  OPT_ENV=""
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --python)
        [ "$#" -ge 2 ] || {
          echo "error: --python requires an argument" >&2
          exit 2
        }
        OPT_PYTHON="$2"
        shift 2
        ;;
      --env)
        [ "$#" -ge 2 ] || {
          echo "error: --env requires an argument" >&2
          exit 2
        }
        OPT_ENV="$2"
        shift 2
        ;;
      --)
        shift
        break
        ;;
      -*)
        echo "error: unknown option '$1' for ${subcmd}" >&2
        exit 2
        ;;
      *)
        break
        ;;
    esac
  done

  if [ -z "$OPT_PYTHON" ] || [ -z "$OPT_ENV" ] || [ "$#" -ne 1 ]; then
    echo "usage: $0 ${subcmd} --python <version> --env <venv-dir> <archive-path>" >&2
    exit 2
  fi
  if [ ! -f "$1" ]; then
    echo "error: distribution archive '$1' does not exist" >&2
    exit 1
  fi
  OPT_ARCHIVE="$1"
}

run_pure_wheel() {
  work_dir="${1:-}"
  if [ -z "$work_dir" ] || [ "$#" -ne 1 ]; then
    echo "usage: $0 pure-wheel <work-dir>" >&2
    exit 2
  fi
  dist_pure="${work_dir}/dist-pure"
  pure_env="${work_dir}/pure_env"

  HATCH_MATURIN_DISABLE=1 "$uv_bin" build --wheel --out-dir "$dist_pure"
  set -- "$dist_pure"/findfmt-*-py3-none-any.whl
  if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
    echo "error: expected exactly one pure-Python wheel in '${dist_pure}'" >&2
    exit 1
  fi
  pure_whl="$1"
  printf '%s\n' "$pure_whl"

  "$uv_bin" run check-wheel-contents --no-config "$dist_pure"
  "$uv_bin" venv "$pure_env"
  install_locked_deps "$pure_env" "0"
  install_local_archive "wheel" "$pure_env" "$pure_whl"
  venv_py="$(resolve_venv_python "$pure_env")"
  "$venv_py" "$smoke_script" --wheel "$pure_whl" --pure-python
}

run_wheel() {
  parse_env_and_archive "wheel" "$@"
  "$uv_bin" venv --python "$OPT_PYTHON" "$OPT_ENV"
  install_locked_deps "$OPT_ENV" "0"
  install_local_archive "wheel" "$OPT_ENV" "$OPT_ARCHIVE"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  "$venv_py" "$smoke_script" --wheel "$OPT_ARCHIVE" --expect-rust
}

run_sdist() {
  parse_env_and_archive "sdist" "$@"
  "$uv_bin" venv --python "$OPT_PYTHON" "$OPT_ENV"
  install_locked_deps "$OPT_ENV" "1"
  install_local_archive "sdist" "$OPT_ENV" "$OPT_ARCHIVE"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  "$venv_py" "$smoke_script" --sdist "$OPT_ARCHIVE" --expect-rust
}

run_refuse_python() {
  parse_env_and_archive "refuse-python" "$@"
  "$uv_bin" venv --seed --python "$OPT_PYTHON" "$OPT_ENV"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  refused_log="${OPT_ENV}/refused.txt"
  if "$venv_py" -m pip install --disable-pip-version-check --no-index --no-deps "$OPT_ARCHIVE" 2>"$refused_log"; then
    cat "$refused_log" >&2
    echo "error: pip unexpectedly accepted '${OPT_ARCHIVE}' on Python ${OPT_PYTHON}" >&2
    exit 1
  fi
  cat "$refused_log"
  if ! grep -qE "requires a different Python|is not a supported wheel" "$refused_log"; then
    echo "error: pip refusal output did not match expected Requires-Python diagnostic" >&2
    exit 1
  fi
}

mode="${1:-}"
[ "$#" -gt 0 ] && shift

case "$mode" in
  pure-wheel)
    run_pure_wheel "$@"
    ;;
  wheel)
    run_wheel "$@"
    ;;
  sdist)
    run_sdist "$@"
    ;;
  refuse-python)
    run_refuse_python "$@"
    ;;
  *)
    echo "usage: $0 {pure-wheel|wheel|sdist|refuse-python} ..." >&2
    exit 2
    ;;
esac
