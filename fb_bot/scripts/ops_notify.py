#!/usr/bin/env python3
"""
Ops check: public webhook HTTP + PM2 status for fb_bot / tg_bot.
Sends one Telegram alert on any failure (same chat as healthcheck).

Env (optional):
  OPS_WEBHOOK_URL   — default https://cktransientinn.tech/fb-webhook
  OPS_PM2_PROCS     — comma-separated PM2 app names, default fb_bot,tg_bot
  OPS_SKIP_WEBHOOK=1 — skip HTTP check
  OPS_SKIP_PM2=1     — skip PM2 (e.g. local dev without pm2)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import requests

BOT_ROOT = Path(__file__).resolve().parents[1]
if str(BOT_ROOT) not in sys.path:
    sys.path.insert(0, str(BOT_ROOT))

from telegram_alerts import send_owner_alert

DEFAULT_WEBHOOK = "https://cktransientinn.tech/fb-webhook"
DEFAULT_PM2 = ("fb_bot", "tg_bot")


def check_webhook(url: str) -> tuple[bool, str]:
    try:
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            return True, ""
        return False, f"Webhook {url} returned HTTP {r.status_code}"
    except Exception as e:
        return False, f"Webhook {url} failed: {e}"


def check_pm2(names: tuple[str, ...]) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            ["pm2", "jlist"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except FileNotFoundError:
        return False, "pm2 not found in PATH"
    except Exception as e:
        return False, f"pm2 jlist failed: {e}"

    if proc.returncode != 0:
        return False, f"pm2 jlist exit {proc.returncode}: {proc.stderr.strip() or proc.stdout.strip()}"

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        return False, f"pm2 jlist invalid JSON: {e}"

    seen: dict[str, str] = {}
    for entry in data:
        name = entry.get("name")
        if not name:
            continue
        status = (entry.get("pm2_env") or {}).get("status") or "unknown"
        seen[name] = status

    problems: list[str] = []
    for n in names:
        if n not in seen:
            problems.append(f"{n}: not in pm2 list")
        elif seen[n] != "online":
            problems.append(f"{n}: status={seen[n]} (expected online)")

    if problems:
        return False, "\n".join(problems)
    return True, ""


def main() -> int:
    webhook_url = os.environ.get("OPS_WEBHOOK_URL", DEFAULT_WEBHOOK).strip()
    raw_procs = os.environ.get("OPS_PM2_PROCS", "fb_bot,tg_bot")
    pm2_names = tuple(p.strip() for p in raw_procs.split(",") if p.strip())

    failures: list[str] = []

    if os.environ.get("OPS_SKIP_WEBHOOK", "").strip() not in ("1", "true", "yes"):
        ok, msg = check_webhook(webhook_url)
        if not ok:
            failures.append(msg)

    if os.environ.get("OPS_SKIP_PM2", "").strip() not in ("1", "true", "yes"):
        ok, msg = check_pm2(pm2_names or DEFAULT_PM2)
        if not ok:
            failures.append(msg)

    if not failures:
        print("✅ ops_notify: all checks OK")
        return 0

    body = "\n\n".join(failures)
    print(f"❌ ops_notify:\n{body}")
    send_owner_alert(body, title="OPS ALERT (fb_bot / tg_bot)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
