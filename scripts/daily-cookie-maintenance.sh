#!/bin/bash
# linuxdosss daily cookie refresh + health check
# Run this from cron or manually.  Uses flock to prevent overlapping runs.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR"

LOG_FILE="$LOG_DIR/cookie-refresh.log"
LOCK_FILE="/tmp/linuxdosss-cookie-maintenance.lock"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Another cookie maintenance run is active"
    exit 1
fi

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"; }

run_cookie_refresh() {
    local refresh_cmd=(python3 "$ROOT/refresh_api_cookies.py" --once)
    if [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null 2>&1; then
        xvfb-run -a --server-args="-screen 0 1920x1080x24" "${refresh_cmd[@]}"
    else
        "${refresh_cmd[@]}"
    fi
}

# --- Step 1: Refresh cookies via headed browser ---
log "=== Cookie refresh start ==="

if run_cookie_refresh >> "$LOG_FILE" 2>&1; then
    log "Cookie refresh: OK"
else
    log "Cookie refresh: FAILED"
    # Do not stop here; health check will pick it up.
fi

# --- Step 2: Health check ---
log "=== Health check ==="

HEALTH_JSON=$(python3 "$ROOT/health_check.py" --json --no-probe 2>/dev/null) || HEALTH_RC=$?
if [ -z "${HEALTH_JSON:-}" ]; then
    HEALTH_JSON='{"status":"error"}'
fi
STATUS=$(echo "$HEALTH_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status','error'))" 2>/dev/null || echo "error")

log "Health status: $STATUS"

if [ "$STATUS" = "ok" ] || [ "$STATUS" = "warning" ]; then
    log "=== Daily cookie maintenance complete ==="
    exit 0
else
    log "=== Daily cookie maintenance FAILED ==="
    log "Manual warmup may be needed: python3 $ROOT/browser_warmup.py --wait 180"
    exit 1
fi
