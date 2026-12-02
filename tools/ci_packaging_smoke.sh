#!/bin/sh
# Cross-platform packaging smoke-test helpers for ci.yml (#358, #475, #496, #594, #807).
set -eu

uv_bin="${UV_BIN:-uv}"
smoke_script="${FINDFMT_SMOKE_WHEEL_SCRIPT:-tools/smoke_wheel.py}"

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
  "$uv_bin" pip install --python "$pure_env" "$pure_whl"
  venv_py="$(resolve_venv_python "$pure_env")"
  "$venv_py" "$smoke_script" --wheel "$pure_whl" --pure-python
}

run_wheel() {
  parse_env_and_archive "wheel" "$@"
  "$uv_bin" venv --python "$OPT_PYTHON" "$OPT_ENV"
  "$uv_bin" pip install --python "$OPT_ENV" "$OPT_ARCHIVE"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  "$venv_py" "$smoke_script" --wheel "$OPT_ARCHIVE" --expect-rust
}

run_sdist() {
  parse_env_and_archive "sdist" "$@"
  "$uv_bin" venv --python "$OPT_PYTHON" "$OPT_ENV"
  "$uv_bin" pip install --python "$OPT_ENV" "$OPT_ARCHIVE"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  "$venv_py" "$smoke_script" --sdist "$OPT_ARCHIVE" --expect-rust
}

run_refuse_python() {
  parse_env_and_archive "refuse-python" "$@"
  "$uv_bin" venv --seed --python "$OPT_PYTHON" "$OPT_ENV"
  venv_py="$(resolve_venv_python "$OPT_ENV")"
  refused_log="${OPT_ENV}/refused.txt"
  if "$venv_py" -m pip install --disable-pip-version-check "$OPT_ARCHIVE" 2>"$refused_log"; then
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
