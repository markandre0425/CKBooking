#!/usr/bin/env python3
import csv
import json
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path('/home/andre/CKBOOKING/fb_bot')
ENV_PATH = ROOT / '.env'
OPS_METRICS = ROOT / 'logs' / 'ops_metrics.json'
LEADS_CSV = ROOT / 'logs' / 'fb_leads_pipeline.csv'
WATCHDOG_STATE = ROOT / 'temp' / 'tg_watchdog_state.env'


def load_env(path: Path) -> dict:
    env = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
        s = line.strip()
        if not s or s.startswith('#') or '=' not in s:
            continue
        k, v = s.split('=', 1)
        env[k.strip()] = v.strip()
    return env


def load_ops_counts() -> dict:
    if not OPS_METRICS.exists():
        return {}
    try:
        data = json.loads(OPS_METRICS.read_text(encoding='utf-8', errors='ignore') or '{}')
        return data.get('counts', {}) or {}
    except Exception:
        return {}


def load_lead_stats() -> dict:
    stats = {'total': 0, 'hot': 0, 'warm': 0, 'cold': 0, 'stage_new': 0, 'stage_qualified': 0, 'stage_payment_pending': 0}
    if not LEADS_CSV.exists():
        return stats
    try:
        with open(LEADS_CSV, 'r', encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        stats['total'] = len(rows)
        for r in rows:
            bucket = (r.get('bucket') or '').lower()
            if bucket in ('hot', 'warm', 'cold'):
                stats[bucket] += 1
            st = (r.get('stage') or '').lower()
            if st == 'new':
                stats['stage_new'] += 1
            elif st == 'qualified':
                stats['stage_qualified'] += 1
            elif st == 'payment_pending':
                stats['stage_payment_pending'] += 1
    except Exception:
        pass
    return stats


def load_watchdog_state() -> dict:
    out = {'FAIL_COUNT': 'n/a', 'LAST_RESTART_TS': 'n/a'}
    if not WATCHDOG_STATE.exists():
        return out
    for line in WATCHDOG_STATE.read_text(encoding='utf-8', errors='ignore').splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            if k in out:
                out[k] = v
    return out


def send_telegram(token: str, chat_id: str, text: str):
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    payload = {'chat_id': chat_id, 'text': text, 'disable_web_page_preview': True}
    r = requests.post(url, json=payload, timeout=15)
    return r.status_code, (r.text or '')[:500]


def main():
    env = load_env(ENV_PATH)
    token = env.get('TELEGRAM_BOT_TOKEN') or env.get('BOT_TOKEN')
    chat_id = env.get('TELEGRAM_GROUP_ID') or env.get('GROUP_ID') or env.get('OWNER_TELEGRAM_ID')
    if not token or not chat_id:
        print('missing telegram token/chat_id')
        return

    counts = load_ops_counts()
    leads = load_lead_stats()
    wd = load_watchdog_state()

    text = (
        f"📊 Daily Ops Digest ({datetime.now().strftime('%Y-%m-%d')})\n"
        f"Leads: total={leads['total']} hot={leads['hot']} warm={leads['warm']} cold={leads['cold']}\n"
        f"Stages: new={leads['stage_new']} qualified={leads['stage_qualified']} payment_pending={leads['stage_payment_pending']}\n"
        f"Ops: ai_failed={counts.get('ai_failed_or_empty',0)} tg_forward_fail={counts.get('telegram_forward_fail',0)} fb_dead_letter={counts.get('fb_send_dead_letter',0)}\n"
        f"Watchdog: fail_count={wd.get('FAIL_COUNT')} last_restart_ts={wd.get('LAST_RESTART_TS')}"
    )

    code, body = send_telegram(token, chat_id, text)
    print('telegram_status', code)
    print('telegram_body', body)


if __name__ == '__main__':
    main()
