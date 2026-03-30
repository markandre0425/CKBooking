import os
import requests
import sys
from pathlib import Path

BOT_ROOT = Path(__file__).resolve().parents[1]
if str(BOT_ROOT) not in sys.path:
    sys.path.insert(0, str(BOT_ROOT))

from env_config import load_bot_env_file, require_env_vars
from telegram_formatting import build_plain_text_payload

# Load the same bot-local env source as the running webhook process.
load_bot_env_file()
require_env_vars(
    ["TELEGRAM_BOT_TOKEN", "OWNER_TELEGRAM_ID"],
    context_name="fb_bot healthcheck",
)

FB_BOT_PORT = os.environ.get("FB_BOT_PORT", "5006")
WEBHOOK_URL = f"https://cktransientinn.tech/fb-webhook"
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
OWNER_TELEGRAM_ID = os.environ.get("OWNER_TELEGRAM_ID")

def send_telegram_alert(message):
    if not TELEGRAM_BOT_TOKEN or not OWNER_TELEGRAM_ID:
        print("❌ Error: Telegram credentials not found in .env")
        return
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = build_plain_text_payload(OWNER_TELEGRAM_ID, f"FB BOT ALERT\n\n{message}")
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"❌ Failed to send Telegram alert: {e}")

def check_health():
    print(f"🔍 Checking health for {WEBHOOK_URL}...")
    try:
        # Check external URL
        response = requests.get(WEBHOOK_URL, timeout=15)
        if response.status_code == 200:
            print("✅ Webhook is ONLINE (200 OK)")
            sys.exit(0)
        else:
            msg = f"Webhook returned status code: {response.status_code}"
            print(f"❌ {msg}")
            send_telegram_alert(msg)
            sys.exit(1)
    except Exception as e:
        msg = f"Webhook connection failed: {str(e)}"
        print(f"❌ {msg}")
        send_telegram_alert(msg)
        sys.exit(1)

if __name__ == "__main__":
    check_health()
