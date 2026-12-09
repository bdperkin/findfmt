#!/bin/sh
# Fan-in CI Gate check verifying every upstream ci.yml job succeeded (#731, #864).
set -eu

if [ "$#" -ne 0 ]; then
  echo "usage: $0" >&2
  exit 2
fi

failed=0
for entry in \
  "quality-gate:${QUALITY_GATE_RESULT:-}" \
  "packaging:${PACKAGING_RESULT:-}" \
  "deps-container:${DEPS_CONTAINER_RESULT:-}" \
  "tests:${TESTS_RESULT:-}"; do
  job="${entry%%:*}"
  result="${entry#*:}"
  printf '%s: %s\n' "$job" "$result"
  if [ "$result" != "success" ]; then
    printf "::error title=CI Gate failed::Upstream job '%s' finished with result '%s'.\n" \
      "$job" "$result"
    failed=1
  fi
done

exit "$failed"
