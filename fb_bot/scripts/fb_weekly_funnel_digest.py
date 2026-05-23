#!/usr/bin/env python3
import json
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path('/home/andre/CKBOOKING/fb_bot')
ENV = ROOT / '.env'
LEADS = ROOT / 'logs' / 'fb_leads_pipeline.csv'


def load_env():
    out = {}
    if not ENV.exists():
        return out
    for line in ENV.read_text(encoding='utf-8', errors='ignore').splitlines():
        s = line.strip()
        if not s or s.startswith('#') or '=' not in s:
            continue
        k, v = s.split('=', 1)
        out[k.strip()] = v.strip()
    return out


def load_rows():
    import csv
    if not LEADS.exists():
        return []
    with open(LEADS, 'r', encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def funnel(rows):
    total = len(rows)
    q = sum(1 for r in rows if (r.get('stage') or '').lower() == 'qualified')
    p = sum(1 for r in rows if (r.get('stage') or '').lower() == 'payment_pending')
    closed = sum(1 for r in rows if (r.get('stage') or '').lower() in {'closed_no_reply', 'closed', 'inactive'})
    hot = sum(1 for r in rows if (r.get('bucket') or '').lower() == 'hot')
    return {
        'total': total,
        'qualified': q,
        'payment_pending': p,
        'closed': closed,
        'hot': hot,
        'qualified_rate': round((q / total) * 100, 2) if total else 0.0,
        'payment_pending_rate': round((p / total) * 100, 2) if total else 0.0,
    }


def send(token, chat_id, text):
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    r = requests.post(url, json={'chat_id': chat_id, 'text': text, 'disable_web_page_preview': True}, timeout=15)
    return r.status_code, (r.text or '')[:500]


def main():
    env = load_env()
    token = env.get('TELEGRAM_BOT_TOKEN') or env.get('BOT_TOKEN')
    chat_id = env.get('TELEGRAM_GROUP_ID') or env.get('GROUP_ID') or env.get('OWNER_TELEGRAM_ID')
    if not token or not chat_id:
        print('missing telegram config')
        return

    m = funnel(load_rows())
    text = (
        f"📈 Weekly Funnel Snapshot ({datetime.now().strftime('%Y-%m-%d')})\n"
        f"Leads total: {m['total']}\n"
        f"Qualified: {m['qualified']} ({m['qualified_rate']}%)\n"
        f"Payment Pending: {m['payment_pending']} ({m['payment_pending_rate']}%)\n"
        f"Closed: {m['closed']}\n"
        f"Hot leads: {m['hot']}"
    )
    code, body = send(token, chat_id, text)
    print(json.dumps({'status': code, 'body': body}, ensure_ascii=False))


if __name__ == '__main__':
    main()
