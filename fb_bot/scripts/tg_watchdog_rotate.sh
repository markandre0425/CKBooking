#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
LOG="$ROOT/logs/tg_watchdog.log"
MAX_BYTES="${TG_WATCHDOG_LOG_MAX_BYTES:-1048576}"   # 1MB default
KEEP="${TG_WATCHDOG_LOG_KEEP:-5}"

mkdir -p "$ROOT/logs"
[[ -f "$LOG" ]] || touch "$LOG"

size=$(stat -c %s "$LOG" 2>/dev/null || echo 0)
if (( size < MAX_BYTES )); then
  echo "rotate=skip size=$size max=$MAX_BYTES"
  exit 0
fi

# shift older logs
for ((i=KEEP-1; i>=1; i--)); do
  if [[ -f "$LOG.$i" ]]; then
    mv -f "$LOG.$i" "$LOG.$((i+1))"
  fi
done

cp "$LOG" "$LOG.1"
: > "$LOG"

echo "rotate=done previous_size=$size kept=$KEEP"
exit 0
