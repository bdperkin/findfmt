#!/bin/sh
# Shared hermetic gitignore setup and step-summary helpers for ci.yml and dependency-matrix.yml (#429, #807).
set -eu

setup_hermetic_gitignore() {
  if [ "$#" -ne 0 ]; then
    echo "usage: $0 setup-hermetic-gitignore" >&2
    exit 2
  fi
  if [ -n "${XDG_CONFIG_HOME:-}" ]; then
    git_cfg_dir="${XDG_CONFIG_HOME}/git"
  else
    home_dir="${USERPROFILE:-${HOME:-}}"
    if [ -z "$home_dir" ]; then
      echo "error: neither HOME nor USERPROFILE is set" >&2
      exit 1
    fi
    git_cfg_dir="${home_dir}/.config/git"
  fi
  mkdir -p "$git_cfg_dir"
  printf '*\n' >"${git_cfg_dir}/ignore"
}

record_summary() {
  if [ "$#" -ne 0 ]; then
    echo "usage: $0 record-summary" >&2
    exit 2
  fi
  summary_path="${GITHUB_STEP_SUMMARY:?GITHUB_STEP_SUMMARY must be set}"
  cell_id="${CELL_ID:?CELL_ID must be set}"
  resolution="${RESOLUTION:?RESOLUTION must be set}"
  prerelease="${PRERELEASE:?PRERELEASE must be set}"
  fork_strategy="${FORK_STRATEGY:?FORK_STRATEGY must be set}"
  job_status="${JOB_STATUS:?JOB_STATUS must be set}"
  {
    printf '### Dependency Matrix Result: %s\n\n' "$cell_id"
    printf '| Cell | Resolution | Prerelease | Fork Strategy | Status |\n'
    printf '| :--- | :--- | :--- | :--- | :--- |\n'
    printf "| \`%s\` | \`%s\` | \`%s\` | \`%s\` | **%s** |\n\n" \
      "$cell_id" "$resolution" "$prerelease" "$fork_strategy" "$job_status"
  } >>"$summary_path"
}

capture_tree() {
  env_dir="${1:-}"
  if [ -z "$env_dir" ] || [ "$#" -ne 1 ]; then
    echo "usage: $0 capture-tree <venv-dir>" >&2
    exit 2
  fi
  summary_path="${GITHUB_STEP_SUMMARY:?GITHUB_STEP_SUMMARY must be set}"
  uv_bin="${UV_BIN:-uv}"
  label="${RESOLUTION:-unknown} / ${PRERELEASE:-unknown}"
  if [ -n "${FORK_STRATEGY:-}" ]; then
    label="${label} / ${FORK_STRATEGY}"
  fi
  if [ -n "${CELL_ID:-}" ]; then
    label="${CELL_ID}: ${label}"
  fi
  {
    printf '### Dependency Tree (%s)\n' "$label"
    printf '```\n'
    "$uv_bin" pip tree --python "$env_dir" 2>&1 || true
    printf '```\n'
  } >>"$summary_path"
}

mode="${1:-}"
[ "$#" -gt 0 ] && shift

case "$mode" in
  setup-hermetic-gitignore)
    setup_hermetic_gitignore "$@"
    ;;
  record-summary)
    record_summary "$@"
    ;;
  capture-tree)
    capture_tree "$@"
    ;;
  *)
    echo "usage: $0 {setup-hermetic-gitignore|record-summary|capture-tree} ..." >&2
    exit 2
    ;;
esac
