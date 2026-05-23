#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
HB="$ROOT/temp/tg_poll_heartbeat.txt"
WD_STATE="$ROOT/temp/tg_watchdog_state.env"
WD_LOG="$ROOT/logs/tg_watchdog.log"

NOW="$(date +%s)"
ISO="$(date -Is)"

echo "=== TG OPS STATUS @ $ISO ==="

echo "[pm2]"
pm2 describe tg_bot | grep -E "status|restarts|uptime|script path|interpreter" | sed 's/^/  /' || true

echo "[heartbeat]"
if [[ -f "$HB" ]]; then
  RAW="$(tail -n 1 "$HB" 2>/dev/null || true)"
  TS="${RAW%%|*}"
  TAG="${RAW#*|}"
  if [[ "$TS" =~ ^[0-9]+$ ]]; then
    AGE="$((NOW-TS))"
    echo "  raw=$RAW"
    echo "  age_sec=$AGE"
    echo "  tag=$TAG"
  else
    echo "  raw=$RAW"
    echo "  age_sec=invalid"
  fi
  stat -c '  mtime_epoch=%Y size=%s' "$HB" 2>/dev/null || true
else
  echo "  missing"
fi

echo "[watchdog_state]"
if [[ -f "$WD_STATE" ]]; then
  sed 's/^/  /' "$WD_STATE"
else
  echo "  missing"
fi

echo "[watchdog_log_tail]"
if [[ -f "$WD_LOG" ]]; then
  tail -n 8 "$WD_LOG" | sed 's/^/  /'
else
  echo "  missing"
fi

echo "[auto_reply_state]"
if [[ -f "$ROOT/auto_reply_state.txt" ]]; then
  echo "  $(cat "$ROOT/auto_reply_state.txt")"
else
  echo "  missing"
fi

exit 0
