"""Shared Telegram notifications to OWNER_TELEGRAM_ID for ops scripts."""
import os
import sys
from pathlib import Path

import requests

BOT_ROOT = Path(__file__).resolve().parent
if str(BOT_ROOT) not in sys.path:
    sys.path.insert(0, str(BOT_ROOT))

from env_config import load_bot_env_file, require_env_vars
from telegram_formatting import build_plain_text_payload


def send_owner_alert(body: str, title: str = "CK BOT ALERT") -> bool:
    """
    Send a plain-text message to the owner Telegram chat.
    Loads fb_bot/.env (same as healthcheck).
    """
    load_bot_env_file()
    require_env_vars(
        ["TELEGRAM_BOT_TOKEN", "OWNER_TELEGRAM_ID"],
        context_name="telegram owner alert",
    )
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    owner = os.environ["OWNER_TELEGRAM_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    text = f"{title}\n\n{body}"
    payload = build_plain_text_payload(owner, text)
    try:
        r = requests.post(url, json=payload, timeout=15)
        if r.status_code != 200:
            print(f"❌ Telegram API error: {r.status_code} {r.text}")
            return False
        return True
    except Exception as e:
        print(f"❌ Failed to send Telegram alert: {e}")
        return False
