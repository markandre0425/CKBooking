#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "$ROOT/.." && pwd)"
VENV_PYTHON="${VENV_PYTHON:-/home/andre/venv/bin/python3}"
MODE="${SMOKE_MODE:-light}"             # light|full
MAX_LOAD1="${SMOKE_MAX_LOAD1:-4.0}"
MAX_SWAP_USED_MB="${SMOKE_MAX_SWAP_USED_MB:-1536}"
NICE_LEVEL="${SMOKE_NICE_LEVEL:-10}"

resolve_port() {
  if [[ -n "${FB_BOT_PORT:-}" ]]; then
    echo "$FB_BOT_PORT"
    return 0
  fi
  local env_file
  for env_file in "$ROOT/.env" "$REPO_ROOT/.env"; do
    if [[ -f "$env_file" ]]; then
      local value
      value=$(grep -E '^[[:space:]]*FB_BOT_PORT[[:space:]]*=' "$env_file" | tail -n1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d '[:space:]' || true)
      if [[ -n "$value" ]]; then
        echo "$value"
        return 0
      fi
    fi
  done
  echo "5006"
}

probe_webhook_port() {
  local preferred="$1"
  local candidates=("$preferred" "5001" "5006")
  local seen=" "
  for p in "${candidates[@]}"; do
    [[ -z "$p" ]] && continue
    [[ "$seen" == *" $p "* ]] && continue
    seen+="$p "
    local code
    code=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:${p}/webhook" || true)
    if [[ "$code" == "200" ]]; then
      echo "$p"
      return 0
    fi
  done
  return 1
}

preflight_constrained() {
  local load1 swap_used
  load1=$(awk '{print $1}' /proc/loadavg)
  swap_used=$(free -m | awk '/Swap:/ {print $3}')
  echo "[preflight] mode=$MODE load1=$load1 swap_used_mb=$swap_used"
  python - "$load1" "$MAX_LOAD1" "$swap_used" "$MAX_SWAP_USED_MB" <<'PY'
import sys
load1=float(sys.argv[1]); max_load=float(sys.argv[2])
swap=int(float(sys.argv[3])); max_swap=int(float(sys.argv[4]))
sys.exit(1 if (load1 > max_load or swap > max_swap) else 0)
PY
}

if preflight_constrained; then
  constrained=0
else
  constrained=1
fi

if [[ "$MODE" == "full" && "$constrained" -eq 1 ]]; then
  echo "WARN: System constrained. Downgrading to light mode (load/swap guard)."
  MODE="light"
fi

PREFERRED_PORT="$(resolve_port)"
if ACTIVE_PORT="$(probe_webhook_port "$PREFERRED_PORT")"; then
  PORT="$ACTIVE_PORT"
else
  PORT="$PREFERRED_PORT"
fi
BASE_LOCAL="http://127.0.0.1:${PORT}"

echo "== fb_bot unit tests"
cd "$REPO_ROOT"
if [[ "$MODE" == "full" ]]; then
  nice -n "$NICE_LEVEL" "$VENV_PYTHON" -m unittest discover -s fb_bot -p 'test_*.py'
else
  "$VENV_PYTHON" -m unittest -q \
    fb_bot/test_ai_reply_safety.py \
    fb_bot/test_reply_media_and_pricing.py \
    fb_bot/test_polling_resilience.py \
    fb_bot/test_bot_controls.py \
    fb_bot/test_telemetry_contract.py
fi

echo "== Local GET ${BASE_LOCAL}/webhook (expect 200)"
code_get=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_LOCAL/webhook" || true)
if [[ "$code_get" != "200" ]]; then
  echo "FAIL: GET webhook got HTTP $code_get (expected 200)"
  exit 1
fi
echo "OK GET $code_get (port ${PORT})"

echo "== Local unsigned POST ${BASE_LOCAL}/webhook (expect 403 when FB_APP_SECRET is set)"
code_post=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_LOCAL/webhook" \
  -H "Content-Type: application/json" \
  -d '{"object":"page"}' || true)
if [[ "$code_post" != "403" ]]; then
  echo "WARN: unsigned POST got HTTP $code_post (expected 403 if Meta signature verification is enabled)"
  echo "If FB_APP_SECRET is empty in dev, 200 is possible — check fb_webhook security settings."
fi
echo "POST returned $code_post"

echo "== Optional: public healthcheck (needs network)"
if [[ "${SMOKE_CHECK_PUBLIC:-1}" == "1" ]]; then
  "$VENV_PYTHON" "$ROOT/scripts/healthcheck.py" || true
fi

echo "== Smoke checks finished OK (mode=$MODE)"
echo "Manual: send test messages in Messenger (rates, location, photos, punctuation like * [ ])."
