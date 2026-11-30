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
if [[ -n "${1:-}" ]]; then
    # Optional exact first-party Location captured by a tester when the website
    # blocks datacenter IPs. This is diagnostic input, not an app source setting.
    FETCH_URL=$1
    case "$FETCH_URL" in
        https://ubistatic-a.akamaihd.net/0098/*/Growtopia.dmg) ;;
        *) fail 'The inspection URL must be an official Growtopia CDN DMG.' ;;
    esac
    SOURCE=cdn
    if ! probe_url HEAD; then probe_url GET || fail 'The supplied official CDN URL could not be checked.'; fi
else
    probe_remote || fail 'Live website probe failed; inspect the HTTP and redirect log above.'
fi
# The app's progress reader uses macOS stat flags; this Linux inspection only
# needs the final file. Redirects have already been resolved and allowlisted.
code=$("$CURL" --disable --silent --show-error --fail --proto '=https' --connect-timeout 15 --max-time 180 --max-filesize 1073741824 -H 'Cache-Control: no-cache' -o "$WORK/Growtopia.dmg" -w '%{http_code}' "$FETCH_URL") || fail 'Live website download failed.'
[[ "$code" = 200 && -s "$WORK/Growtopia.dmg" ]] || fail 'The resolved URL returned an unexpected download response.'
printf '\nLIVE WEBSITE RESOLVED URL: %s\n' "$FETCH_URL"
python3 "$RESOURCES/../scripts/inspect_dmg_version.py" "$WORK/Growtopia.dmg"
