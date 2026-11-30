#!/bin/bash
# Inspect the live website bundle on an ephemeral runner; never install or launch.
set -Eeuo pipefail
task_root=$(mktemp -d "${TMPDIR:-/tmp/}gt-source-inspection.XXXXXX")
set +e
(
    set -Eeuo pipefail
    source "$(dirname "$0")/../Resources/core.sh"
    STATE="$task_root/state"
    WORK="$task_root/work"
    RUN_DIR="$task_root/run"
    TARGET="$task_root/Applications/Growtopia.app"
    SOURCE=website
    PREFERRED_SOURCE=website
    MODE=inspect
    mkdir -p "$STATE" "$WORK" "$RUN_DIR" "${TARGET%/*}"
    trap cleanup EXIT
    trap 'exit 130' INT TERM
    probe_remote || fail 'Live website probe failed; inspect the HTTP and redirect log above.'
    download_dmg || fail 'Live website download failed.'
    stage_download
    printf '\nLIVE WEBSITE BUNDLE VERSION: %s\n' "${NEW_VERSION:-not provided}"
    printf 'LIVE WEBSITE RESOLVED URL: %s\n' "$FETCH_URL"
    printf 'Inspection only: the game was not installed or launched.\n'
)
task_code=$?
set -e
rm -rf "$task_root"
exit "$task_code"
