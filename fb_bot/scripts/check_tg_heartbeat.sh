#!/usr/bin/env bash
set -euo pipefail

HEARTBEAT_FILE="${1:-/home/andre/CKBOOKING/fb_bot/temp/tg_poll_heartbeat.txt}"
STALE_SEC="${TG_HEARTBEAT_STALE_SEC:-120}"
NOW="$(date +%s)"

if [[ ! -f "$HEARTBEAT_FILE" ]]; then
  echo "HEARTBEAT_STATUS=missing file=$HEARTBEAT_FILE"
  exit 2
fi

RAW="$(tail -n 1 "$HEARTBEAT_FILE" 2>/dev/null || true)"
if [[ -z "$RAW" ]]; then
  echo "HEARTBEAT_STATUS=empty file=$HEARTBEAT_FILE"
  exit 2
fi

TS="${RAW%%|*}"
TAG="${RAW#*|}"
if [[ ! "$TS" =~ ^[0-9]+$ ]]; then
  echo "HEARTBEAT_STATUS=invalid raw='$RAW'"
  exit 2
fi

AGE="$((NOW - TS))"
if (( AGE > STALE_SEC )); then
  echo "HEARTBEAT_STATUS=stale age_sec=$AGE stale_sec=$STALE_SEC tag=$TAG ts=$TS"
  exit 1
fi

echo "HEARTBEAT_STATUS=healthy age_sec=$AGE stale_sec=$STALE_SEC tag=$TAG ts=$TS"
exit 0
