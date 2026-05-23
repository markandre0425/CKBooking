#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
CHECK_SCRIPT="$ROOT/scripts/check_tg_heartbeat.sh"
GUARDRAIL_SCRIPT="$ROOT/scripts/tg_bot_guardrail.sh"
STATE_FILE="$ROOT/temp/tg_watchdog_state.env"
LOG_FILE="$ROOT/logs/tg_watchdog.log"
ENV_FILE="$ROOT/.env"

# Tunables
STALE_SEC="${TG_HEARTBEAT_STALE_SEC:-120}"
FAIL_THRESHOLD="${TG_WATCHDOG_FAIL_THRESHOLD:-3}"   # consecutive stale checks before restart
COOLDOWN_SEC="${TG_WATCHDOG_COOLDOWN_SEC:-600}"     # minimum seconds between restarts
GUARDRAIL_MODE="${TG_WATCHDOG_GUARDRAIL_MODE:-light}"

# Optional Telegram alerts
NOTIFY="${TG_WATCHDOG_NOTIFY:-0}"                    # 1=enable alerts, 0=disable
NOTIFY_COOLDOWN_SEC="${TG_WATCHDOG_NOTIFY_COOLDOWN_SEC:-900}"

mkdir -p "$ROOT/temp" "$ROOT/logs"

# Load environment (for BOT_TOKEN / TELEGRAM_GROUP_ID)
if [[ -f "$ENV_FILE" ]]; then
  set +u
  # shellcheck disable=SC1090
  source "$ENV_FILE" >/dev/null 2>&1 || true
  set -u
fi

# Load prior state
FAIL_COUNT=0
LAST_RESTART_TS=0
LAST_NOTIFY_TS=0
if [[ -f "$STATE_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$STATE_FILE" || true
fi

NOW="$(date +%s)"
TS_ISO="$(date -Is)"

set +e
CHECK_OUT="$(TG_HEARTBEAT_STALE_SEC="$STALE_SEC" "$CHECK_SCRIPT" 2>&1)"
CHECK_RC=$?
set -e

log() {
  echo "[$TS_ISO] $*" | tee -a "$LOG_FILE"
}

tg_notify() {
  local message="$1"

  if [[ "$NOTIFY" != "1" ]]; then
    return 0
  fi

  local since_notify=$((NOW - LAST_NOTIFY_TS))
  if (( since_notify < NOTIFY_COOLDOWN_SEC )); then
    log "notify=skip reason=cooldown since_notify=${since_notify}s cooldown=${NOTIFY_COOLDOWN_SEC}s"
    return 0
  fi

  local token="${BOT_TOKEN:-${TELEGRAM_BOT_TOKEN:-}}"
  local chat_id="${TG_WATCHDOG_CHAT_ID:-${TELEGRAM_GROUP_ID:-${GROUP_ID:-}}}"

  if [[ -z "$token" || -z "$chat_id" ]]; then
    log "notify=skip reason=missing_token_or_chat"
    return 0
  fi

  set +e
  python3 - "$token" "$chat_id" "$message" <<'PY'
import sys
import urllib.parse
import urllib.request

token, chat_id, text = sys.argv[1], sys.argv[2], sys.argv[3]
url = f"https://api.telegram.org/bot{token}/sendMessage"
payload = urllib.parse.urlencode({
    "chat_id": chat_id,
    "text": text,
    "disable_web_page_preview": "true",
}).encode()

with urllib.request.urlopen(url, data=payload, timeout=15) as r:
    body = r.read().decode("utf-8", errors="ignore")
    if '"ok":true' in body:
        print("ok")
    else:
        print("not_ok")
        raise SystemExit(1)
PY
  local rc=$?
  set -e

  if [[ "$rc" -eq 0 ]]; then
    LAST_NOTIFY_TS="$NOW"
    log "notify=sent"
  else
    log "notify=failed rc=$rc"
  fi
}

if [[ "$CHECK_RC" -eq 0 ]]; then
  FAIL_COUNT=0
  log "status=healthy fail_count=$FAIL_COUNT check='$CHECK_OUT'"
else
  FAIL_COUNT=$((FAIL_COUNT + 1))
  log "status=unhealthy rc=$CHECK_RC fail_count=$FAIL_COUNT threshold=$FAIL_THRESHOLD check='$CHECK_OUT'"

  if (( FAIL_COUNT >= FAIL_THRESHOLD )); then
    SINCE_RESTART=$((NOW - LAST_RESTART_TS))
    if (( SINCE_RESTART < COOLDOWN_SEC )); then
      log "action=skip_restart reason=cooldown since_restart=${SINCE_RESTART}s cooldown=${COOLDOWN_SEC}s"
      tg_notify "⚠️ TG watchdog detected stale heartbeat but restart skipped due to cooldown. fail_count=${FAIL_COUNT}, stale_sec=${STALE_SEC}."
    else
      log "action=restart mode=$GUARDRAIL_MODE reason=heartbeat_stale"
      set +e
      GUARDRAIL_MODE="$GUARDRAIL_MODE" bash "$GUARDRAIL_SCRIPT" >> "$LOG_FILE" 2>&1
      GR_RC=$?
      set -e
      if [[ "$GR_RC" -eq 0 ]]; then
        LAST_RESTART_TS="$NOW"
        FAIL_COUNT=0
        log "action=restart_result result=success"
        tg_notify "✅ TG watchdog restarted tg_bot successfully (mode=${GUARDRAIL_MODE}) after stale heartbeat."
      else
        log "action=restart_result result=failed rc=$GR_RC"
        tg_notify "❌ TG watchdog restart failed (rc=${GR_RC}) after stale heartbeat."
      fi
    fi
  fi
fi

cat > "$STATE_FILE" <<EOF
FAIL_COUNT=$FAIL_COUNT
LAST_RESTART_TS=$LAST_RESTART_TS
LAST_NOTIFY_TS=$LAST_NOTIFY_TS
EOF

exit 0
