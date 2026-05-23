#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
LOG="$ROOT/logs/tg_nightly_selftest.log"
STATUS_SCRIPT="$ROOT/scripts/tg_ops_status.sh"
GUARDRAIL_SCRIPT="$ROOT/scripts/tg_bot_guardrail.sh"

mkdir -p "$ROOT/logs"
TS="$(date -Is)"

echo "[$TS] selftest=start" | tee -a "$LOG"

set +e
GUARDRAIL_MODE=light bash "$GUARDRAIL_SCRIPT" >> "$LOG" 2>&1
RC=$?
set -e

if [[ "$RC" -eq 0 ]]; then
  echo "[$TS] selftest=guardrail_ok" | tee -a "$LOG"
else
  echo "[$TS] selftest=guardrail_failed rc=$RC" | tee -a "$LOG"
fi

bash "$STATUS_SCRIPT" >> "$LOG" 2>&1 || true
echo "[$TS] selftest=end rc=$RC" | tee -a "$LOG"

exit 0
