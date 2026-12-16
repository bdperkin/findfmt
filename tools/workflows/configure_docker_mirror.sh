#!/bin/sh
# Configure Docker Engine to pull Docker Hub images via mirror.gcr.io first,
# avoiding shared GitHub Actions runner IP 429 rate limits on auth.docker.io.
set -eu

DAEMON_JSON="/etc/docker/daemon.json"
MIRROR_URL="https://mirror.gcr.io"
DO_RESTART=1

while [ "$#" -gt 0 ]; do
  case "$1" in
    --daemon-json)
      if [ "$#" -lt 2 ]; then
        echo "error: --daemon-json requires a path" >&2
        exit 2
      fi
      DAEMON_JSON="$2"
      shift 2
      ;;
    --mirror)
      if [ "$#" -lt 2 ]; then
        echo "error: --mirror requires a URL" >&2
        exit 2
      fi
      MIRROR_URL="$2"
      shift 2
      ;;
    --no-restart)
      DO_RESTART=0
      shift
      ;;
    *)
      echo "usage: $0 [--daemon-json PATH] [--mirror URL] [--no-restart]" >&2
      exit 2
      ;;
  esac
done

TMP_JSON="$(mktemp)"
trap 'rm -f "$TMP_JSON"' EXIT

if [ -s "$DAEMON_JSON" ]; then
  jq --arg mirror "$MIRROR_URL" \
    '.["registry-mirrors"] = ([$mirror] + ((."registry-mirrors" // []) | map(select(. != $mirror))))' \
    "$DAEMON_JSON" >"$TMP_JSON"
else
  jq -n --arg mirror "$MIRROR_URL" '{"registry-mirrors": [$mirror]}' >"$TMP_JSON"
fi

DAEMON_DIR="$(dirname "$DAEMON_JSON")"
if [ -w "$DAEMON_DIR" ] && { [ ! -e "$DAEMON_JSON" ] || [ -w "$DAEMON_JSON" ]; }; then
  cp "$TMP_JSON" "$DAEMON_JSON"
else
  sudo mkdir -p "$DAEMON_DIR"
  sudo cp "$TMP_JSON" "$DAEMON_JSON"
fi

if [ "$DO_RESTART" -eq 1 ]; then
  sudo systemctl restart docker
  docker info --format 'Active registry mirrors: {{json .RegistryConfig.Mirrors}}'
fi
