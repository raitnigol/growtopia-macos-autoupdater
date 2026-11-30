#!/bin/bash
# Fetch the official website target and inspect its plist without installing.
set -Eeuo pipefail
source "$(dirname "$0")/../Resources/core.sh"
task_root=$(mktemp -d "${TMPDIR:-/tmp/}gt-source-inspection.XXXXXX")
trap 'rm -rf "$task_root"' EXIT
trap 'exit 130' INT TERM
STATE="$task_root/state"
WORK="$task_root/work"
RUN_DIR="$task_root/run"
SOURCE=website
mkdir -p "$STATE" "$WORK" "$RUN_DIR"
probe_remote || fail 'Live website probe failed; inspect the HTTP and redirect log above.'
download_dmg || fail 'Live website download failed.'
printf '\nLIVE WEBSITE RESOLVED URL: %s\n' "$FETCH_URL"
python3 "$RESOURCES/../scripts/inspect_dmg_version.py" "$WORK/Growtopia.dmg"
