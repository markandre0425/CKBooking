#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
VENV="/home/andre/venv/bin/activate"
MODE="${GUARDRAIL_MODE:-light}"   # light|full
MAX_LOAD1="${GUARDRAIL_MAX_LOAD1:-4.0}"
MAX_SWAP_USED_MB="${GUARDRAIL_MAX_SWAP_USED_MB:-1536}"
NICE_LEVEL="${GUARDRAIL_NICE_LEVEL:-10}"

cd "$ROOT"

if [[ ! -f "$VENV" ]]; then
  echo "ERROR: venv activation script missing: $VENV"
  exit 1
fi

source "$VENV"

load1=$(awk '{print $1}' /proc/loadavg)
swap_used_mb=$(free -m | awk '/Swap:/ {print $3}')

echo "[preflight] mode=$MODE load1=$load1 swap_used_mb=$swap_used_mb"

if python - "$load1" "$MAX_LOAD1" "$swap_used_mb" "$MAX_SWAP_USED_MB" <<'PY'
import sys
load1=float(sys.argv[1]); max_load=float(sys.argv[2])
swap=int(float(sys.argv[3])); max_swap=int(float(sys.argv[4]))
# exit 0 when healthy, 1 when constrained
sys.exit(0 if (load1 <= max_load and swap <= max_swap) else 1)
PY
then
  constrained=0
else
  constrained=1
fi

if [[ "$MODE" == "full" && "$constrained" -eq 1 ]]; then
  echo "WARN: System constrained. Downgrading to light mode (load/swap guard)."
  MODE="light"
fi

echo "[1/5] Syntax checks"
python -m py_compile refactored-group-bot-enhanced.py telegram_router.py fb_webhook.py

if [[ "$MODE" == "full" ]]; then
  echo "[2/5] Full test suite (nice=$NICE_LEVEL)"
  nice -n "$NICE_LEVEL" python -m unittest discover -s . -p 'test_*.py'
else
  echo "[2/5] Focused tests (light mode)"
  python -m unittest -q \
    test_turnover_overlap.py \
    test_booking_sync.py \
    test_forcebook_conflicts.py \
    test_booking_intent_and_dates.py \
    test_bot_controls.py \
    test_polling_resilience.py
fi

echo "[3/5] Restart tg_bot"
pm2 restart tg_bot

echo "[4/5] Health checks"
curl -k -s -o /dev/null -w "fb_webhook:%{http_code}\n" https://cktransientinn.tech/fb-webhook
pm2 list | sed -n '1,12p'

echo "[5/5] Last tg_bot logs"
tail -n 60 /home/andre/.pm2/logs/tg-bot-out.log || true
tail -n 40 /home/andre/.pm2/logs/tg-bot-error.log || true

echo "DONE: guardrail run completed (mode=$MODE)"
