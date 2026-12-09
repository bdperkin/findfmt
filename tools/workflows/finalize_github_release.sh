#!/bin/sh
# Post-publication GitHub Release draft cleanup and milestone closure helpers (#546, #632, #864).
set -eu

gh_bin="${GH_BIN:-gh}"
jq_bin="${JQ_BIN:-jq}"

require_release_context() {
  tag="${1:-${RELEASE_TAG:-}}"
  if [ -z "$tag" ]; then
    echo "error: release tag required (pass as argument or set RELEASE_TAG)" >&2
    exit 2
  fi
  if [ -z "${GITHUB_REPOSITORY:-}" ]; then
    echo "error: GITHUB_REPOSITORY must be set" >&2
    exit 1
  fi
  printf '%s\n' "$tag"
}

delete_superseded_drafts() {
  if [ "$#" -gt 1 ]; then
    echo "usage: $0 delete-superseded-drafts [release-tag]" >&2
    exit 2
  fi
  tag="$(require_release_context "${1:-}")"
  endpoint="repos/${GITHUB_REPOSITORY}/releases?per_page=100"
  releases_json="$("$gh_bin" api --paginate "$endpoint")"
  draft_ids="$(
    printf '%s\n' "$releases_json" \
      | TAG_FILTER="$tag" "$jq_bin" -r \
        '.[] | select(.draft == true and (.tag_name == env.TAG_FILTER or .name == env.TAG_FILTER)) | .id'
  )"
  for release_id in $draft_ids; do
    "$gh_bin" api -X DELETE "repos/${GITHUB_REPOSITORY}/releases/${release_id}"
  done
}

close_milestone() {
  if [ "$#" -gt 1 ]; then
    echo "usage: $0 close-milestone [release-tag]" >&2
    exit 2
  fi
  tag="$(require_release_context "${1:-}")"
  endpoint="repos/${GITHUB_REPOSITORY}/milestones?state=all&per_page=100"
  milestones_json="$("$gh_bin" api --paginate "$endpoint")"
  milestone_json="$(
    printf '%s\n' "$milestones_json" \
      | TAG_FILTER="$tag" "$jq_bin" -c '.[] | select(.title == env.TAG_FILTER)'
  )"
  if [ -z "$milestone_json" ]; then
    printf 'No GitHub milestone found matching %s; skipping.\n' "$tag"
    return 0
  fi
  state="$(printf '%s\n' "$milestone_json" | "$jq_bin" -r '.state')"
  if [ "$state" = "closed" ]; then
    printf 'GitHub milestone %s is already closed.\n' "$tag"
    return 0
  fi
  open_issues="$(printf '%s\n' "$milestone_json" | "$jq_bin" -r '.open_issues')"
  test "$open_issues" -eq 0
  milestone_num="$(printf '%s\n' "$milestone_json" | "$jq_bin" -r '.number')"
  "$gh_bin" api -X PATCH "repos/${GITHUB_REPOSITORY}/milestones/${milestone_num}" -f state=closed
}

mode="${1:-}"
[ "$#" -gt 0 ] && shift

case "$mode" in
  delete-superseded-drafts)
    delete_superseded_drafts "$@"
    ;;
  close-milestone)
    close_milestone "$@"
    ;;
  *)
    echo "usage: $0 {delete-superseded-drafts|close-milestone} [release-tag]" >&2
    exit 2
    ;;
esac
