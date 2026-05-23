from __future__ import annotations

import os
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name, "") or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except Exception:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name, "") or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except Exception:
        return default


BASE_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = Path(os.environ.get("FB_BOT_LOGS_DIR", str(BASE_DIR / "logs")))
ASSETS_ROOT_DIR = Path(os.environ.get("FB_BOT_ASSETS_ROOT_DIR", str(BASE_DIR / "assets")))
PROMO_ASSET_DIR = Path(os.environ.get("FB_BOT_PROMO_ASSET_DIR", str(ASSETS_ROOT_DIR / "ckpromotional")))
AUTO_REPLY_STATE_PATH = Path(os.environ.get("FB_AUTO_REPLY_STATE_PATH", str(BASE_DIR / "auto_reply_state.txt")))
WORKFLOW_DIR = Path(os.environ.get("FB_BOT_WORKFLOW_DIR", str(BASE_DIR / "temp")))
HEARTBEAT_FILE = Path(os.environ.get("FB_BOT_HEARTBEAT_FILE", str(WORKFLOW_DIR / "tg_poll_heartbeat.txt")))
BOOKINGS_CSV_PATH = Path(os.environ.get("CK_BOOKINGS_CSV_PATH", str(BASE_DIR.parent / "bookings.csv")))
PM2_FB_LOG_PATH = Path(os.environ.get("FB_PM2_LOG_PATH", "/home/andre/.pm2/logs/fb-bot-out.log"))

FB_API_TIMEOUT = _env_int("FB_API_TIMEOUT", 15)
TELEGRAM_API_TIMEOUT = _env_int("TELEGRAM_API_TIMEOUT", 15)
OPS_ALERT_THROTTLE_SECONDS = _env_int("OPS_ALERT_THROTTLE_SECONDS", 600)
TELEGRAM_NETWORK_WARN_THROTTLE_SEC = _env_int("TELEGRAM_NETWORK_WARN_THROTTLE_SEC", 60)
TELEGRAM_POLL_RETRY_BASE_SEC = _env_float("TELEGRAM_POLL_RETRY_BASE_SEC", 5.0)
TELEGRAM_POLL_RETRY_MAX_SEC = _env_float("TELEGRAM_POLL_RETRY_MAX_SEC", 60.0)

HEARTBEAT_STALE_SECONDS = _env_int("FB_HEARTBEAT_STALE_SECONDS", 180)
PENDING_FB_POST_PATH = Path(os.environ.get("FB_PENDING_POST_PATH", "/tmp/pending_fb_post.json"))
CHECK_AVAIL_SCRIPT_PATH = Path(os.environ.get("CHECK_AVAIL_SCRIPT_PATH", "/home/andre/.openclaw/ck-tools/booking/check_availability.py"))
CHECK_AVAIL_PYTHON_PATH = Path(os.environ.get("CHECK_AVAIL_PYTHON_PATH", "/home/andre/venv/bin/python3"))
