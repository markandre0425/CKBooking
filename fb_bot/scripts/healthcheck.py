import os
import requests
import sys
from pathlib import Path

BOT_ROOT = Path(__file__).resolve().parents[1]
if str(BOT_ROOT) not in sys.path:
    sys.path.insert(0, str(BOT_ROOT))

from env_config import load_bot_env_file
from telegram_alerts import send_owner_alert

FB_BOT_PORT = os.environ.get("FB_BOT_PORT", "5006")
WEBHOOK_URL = f"https://cktransientinn.tech/fb-webhook"

def check_health():
    load_bot_env_file()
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
            send_owner_alert(msg, title="FB BOT ALERT")
            sys.exit(1)
    except Exception as e:
        msg = f"Webhook connection failed: {str(e)}"
        print(f"❌ {msg}")
        send_owner_alert(msg, title="FB BOT ALERT")
        sys.exit(1)

if __name__ == "__main__":
    check_health()
