#!/bin/sh
# Fail-fast release tag, commit, changelog, and milestone gate for release.yml (#327, #495, #498, #546, #807).
set -eu

tag="${1:-${RELEASE_TAG:-}}"
if [ -z "$tag" ]; then
  echo "error: release tag required (pass as \$1 or set RELEASE_TAG)" >&2
  exit 2
fi

repo_root="${FINDFMT_REPO_ROOT:-.}"
python_bin="${PYTHON_BIN:-python}"
if ! command -v "$python_bin" >/dev/null 2>&1; then
  python_bin="python3"
fi
git_bin="${GIT_BIN:-git}"
gh_bin="${GH_BIN:-gh}"
jq_bin="${JQ_BIN:-jq}"

"$python_bin" "${repo_root}/tools/verify_release_version.py" --tag "$tag" --repo "$repo_root"

# The pypi/testpypi environments only deploy v*.*.* tags; dispatch on the tag itself (#495).
expected_ref="refs/tags/${tag}"
if [ "${GITHUB_REF:-}" != "$expected_ref" ]; then
  echo "error: GITHUB_REF='${GITHUB_REF:-}' does not match '${expected_ref}'" >&2
  exit 1
fi

head_sha="$("$git_bin" -C "$repo_root" rev-parse HEAD)"
tag_sha="$("$git_bin" -C "$repo_root" rev-parse "${expected_ref}^{commit}")"
if [ "$head_sha" != "$tag_sha" ]; then
  echo "error: HEAD (${head_sha}) does not match ${expected_ref}^{commit} (${tag_sha})" >&2
  exit 1
fi

# The release notes come from CHANGELOG.md; fail now if it was not prepared (#498).
"$python_bin" "${repo_root}/tools/release_notes.py" --tag "$tag" \
  --changelog "${repo_root}/CHANGELOG.md" >/dev/null

# Fail fast if the matching GitHub milestone still has open issues (#546).
if [ -z "${GITHUB_REPOSITORY:-}" ]; then
  echo "error: GITHUB_REPOSITORY must be set to verify milestone state" >&2
  exit 1
fi

endpoint="repos/${GITHUB_REPOSITORY}/milestones?state=all&per_page=100"
milestones_json="$("$gh_bin" api --paginate "$endpoint")"
open_issues="$(
  printf '%s\n' "$milestones_json" \
    | TAG_FILTER="$tag" "$jq_bin" -r '.[] | select(.title == env.TAG_FILTER) | .open_issues'
)"
if [ -n "$open_issues" ] && [ "$open_issues" -ne 0 ]; then
  echo "error: GitHub milestone ${tag} still has ${open_issues} open issue(s)" >&2
  exit 1
fi
