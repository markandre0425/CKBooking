#!/usr/bin/env bash
# Automated smoke checks for fb_bot (run on the server after deploy or PM2 changes).
# Does not send real Facebook messages — use Messenger manually for end-to-end guest tests.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "$ROOT/.." && pwd)"
VENV_PYTHON="${VENV_PYTHON:-/home/andre/venv/bin/python3}"
PORT="${FB_BOT_PORT:-5006}"
BASE_LOCAL="http://127.0.0.1:${PORT}"

echo "== fb_bot unit tests"
cd "$REPO_ROOT"
"$VENV_PYTHON" -m unittest discover -s fb_bot -p 'test_*.py'

echo "== Local GET ${BASE_LOCAL}/webhook (expect 200)"
code_get=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_LOCAL/webhook" || true)
if [[ "$code_get" != "200" ]]; then
  echo "FAIL: GET webhook got HTTP $code_get (expected 200)"
  exit 1
fi
echo "OK GET $code_get"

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

echo "== Smoke checks finished OK"
echo "Manual: send test messages in Messenger (rates, location, photos, punctuation like * [ ])."
