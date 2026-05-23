#!/usr/bin/env bash
set -euo pipefail

# Triggers one-time follow-up nudge processing (max one nudge per lead)
ROOT="/home/andre/CKBOOKING/fb_bot"
ENV_FILE="$ROOT/.env"
LOG="$ROOT/logs/fb_followup_tick.log"
mkdir -p "$ROOT/logs"

# Default to local fb_webhook gunicorn bind
URL="${FB_FOLLOWUP_TICK_URL:-http://127.0.0.1:5001/followup-tick}"
TOKEN=""
if [[ -f "$ENV_FILE" ]]; then
  TOKEN=$(grep -E '^FB_FOLLOWUP_TICK_TOKEN=' "$ENV_FILE" | head -n1 | cut -d'=' -f2- || true)
fi

if [[ -n "$TOKEN" ]]; then
  URL="$URL?token=$TOKEN"
fi

resp=$(curl -sS -X POST "$URL" 2>&1 || true)
code=$?
echo "[$(date -Is)] code=$code url=$URL resp=${resp:0:400}" >> "$LOG"

# never fail cron hard
exit 0
