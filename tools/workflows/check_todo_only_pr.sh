#!/bin/sh
# Detect whether a pull_request event modifies only TODO.md so CI can skip
# slow Docker Hub container builds on roadmap-only updates while failing safe
# to false on push, workflow_dispatch, or shallow checkouts lacking HEAD^1.
set -eu

if [ "$#" -gt 1 ]; then
  echo "usage: $0 [repo-dir]" >&2
  exit 2
fi

REPO_DIR="${1:-.}"
SKIP="false"

if [ "${GITHUB_EVENT_NAME:-}" = "pull_request" ] \
  && git -C "$REPO_DIR" rev-parse --verify --quiet HEAD^1 >/dev/null 2>&1; then
  CHANGED="$(git -C "$REPO_DIR" diff --name-only HEAD^1 HEAD)"
  if [ "$CHANGED" = "TODO.md" ]; then
    SKIP="true"
  fi
fi

printf 'skip_container_smoke=%s\n' "$SKIP"
if [ -n "${GITHUB_OUTPUT:-}" ]; then
  printf 'skip_container_smoke=%s\n' "$SKIP" >>"$GITHUB_OUTPUT"
fi
