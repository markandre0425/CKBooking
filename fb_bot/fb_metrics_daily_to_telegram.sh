#!/usr/bin/env bash
set -euo pipefail

BOT_DIR="/home/andre/CKBOOKING/fb_bot"
REPORT="$BOT_DIR/fb_metrics_report.py"
OUT_JSON="/tmp/fb_metrics_daily.json"

# Load bot env (token/chat id)
if [ -f "$BOT_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$BOT_DIR/.env"
  set +a
fi

BOT_TOKEN="${TELEGRAM_BOT_TOKEN:-${BOT_TOKEN:-}}"
CHAT_ID="${TELEGRAM_GROUP_ID:-${GROUP_ID:-${OWNER_TELEGRAM_ID:-}}}"

python3 "$REPORT" --tail 30000 > "$OUT_JSON"

BOT_TOKEN="$BOT_TOKEN" CHAT_ID="$CHAT_ID" python3 - <<'PY'
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, UTC

out_json = "/tmp/fb_metrics_daily.json"
with open(out_json, "r", encoding="utf-8") as f:
    data = json.load(f)

bot_token = os.environ.get("BOT_TOKEN", "")
chat_id = os.environ.get("CHAT_ID", "")

reasons = data.get("top_reasons", [])[:5]
intents = data.get("top_static_intents", [])[:5]
reason_text = "\n".join([f"- {k}: {v}" for k, v in reasons]) if reasons else "- none yet"
intent_text = "\n".join([f"- {k}: {v}" for k, v in intents]) if intents else "- none yet"

hour_utc = datetime.now(UTC).hour
report_label = "Morning Report (08:00 Manila)" if hour_utc < 4 else "Midday Report (12:00 Manila)"

summary = (
    f"📊 FB Bot Daily Metrics — {report_label}\n"
    f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S')} UTC\n\n"
    f"Decisions: {data.get('decisions', 0)}\n"
    f"FB Sent: {data.get('fb_sent', 0)}\n"
    f"Reply Rate: {data.get('reply_rate_pct', 0)}%\n"
    f"AI Attempted: {data.get('ai_attempted', 0)}\n"
    f"AI Success: {data.get('ai_success', 0)}\n\n"
    "Top Reasons:\n" + reason_text + "\n\n"
    "Top Static Intents:\n" + intent_text
)

print(summary)

if bot_token and chat_id:
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": summary,
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
    print("telegram_send=ok")
else:
    print("telegram_send=skipped_missing_token_or_chat")
PY
