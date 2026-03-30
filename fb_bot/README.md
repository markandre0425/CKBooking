# 🌸 Joy: CK Transient Inn Facebook AI Concierge

Joy is the autonomous AI guest assistant for the CK Transient Inn Facebook Page. She handles property inquiries, checks live availability, and sends promotional media all while maintaining a soulful, Baguio-local Taglish persona.

## 🧠 Architecture
- **Webhook Interface**: `/home/andre/CKBOOKING/fb_bot/fb_webhook.py` (Flask), served in production by **Gunicorn** (`scripts/run_gunicorn.sh`)
- **Primary Port**: **5006** (Configurable via `FB_BOT_PORT` in `.env`)
- **Nginx Proxy**: `/etc/nginx/sites-enabled/cktransientinn` (Proxies `/fb-webhook` to `127.0.0.1:5006/webhook`)
- **AI Brain**: OpenClaw Agent ID: `facebook-guest-bot`
- **Identity Config**: `/home/andre/.openclaw/agents/facebook-guest-bot/IDENTITY.md`
- **Memory**: SQLite database (`/home/andre/CKBOOKING/ck_booking.db`) via `db.py`

## 🚀 Key Features

### 1. Visual Concierge (Portfolio Delivery)
Joy can autonomously serve high-resolution media from the local file system.
- **Trigger**: `[SEND_ALL_PHOTOS]` sends the entire room gallery.
- **Assets**: Located in `/home/andre/CKBOOKING/fb_bot/assets/ckpromotional/`.

### 2. GCash QR Support
Joy proactively sends the payment QR code during the booking flow.
- **Trigger**: `[SEND: payment_qr.jpeg]`
- **Asset**: Located in `/home/andre/CKBOOKING/fb_bot/assets/payment_qr.jpeg`.

### 3. Smart Greetings
Joy maintains a "Smart Memory" to avoid robotic repetition.
- **Rule**: "Hello po!" is only sent in the first reply of a new interaction.
- **Memory**: Tracked via `guest_greetings` table in SQLite.

## 🛠️ Management & Debugging

### Preflight & Cleanup
Before starting Joy, ensure the port is clear of any zombie/stale processes:
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/preflight_check.sh 5006
```

### Production process (Gunicorn)
PM2 should run the shell wrapper, not `python fb_webhook.py` (Flask’s dev server is only for local debugging):
```bash
pm2 delete fb_bot 2>/dev/null || true
pm2 start /home/andre/CKBOOKING/fb_bot/scripts/run_gunicorn.sh --name fb_bot --cwd /home/andre/CKBOOKING/fb_bot --interpreter bash
pm2 save
```
Optional tuning via environment: `GUNICORN_WORKERS` (default `2`), `GUNICORN_THREADS` (default `1`), `GUNICORN_TIMEOUT` (default `120`).

Dependencies: `pip install -r /home/andre/CKBOOKING/fb_bot/requirements.txt`

### Restart Joy
```bash
pm2 restart fb_bot
```

### Health Monitoring
To verify external availability and test the Nginx-to-Bot bridge:
```bash
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_bot/scripts/healthcheck.py
```
*Note: This script sends a Telegram alert if the service returns a 502/504. Use the `venv` path to ensure all dependencies like `requests` are available.*

### Ops Telegram alert (webhook + PM2)
Checks the public webhook URL and that `fb_bot` / `tg_bot` are `online` in PM2. Sends **one Telegram message** to `OWNER_TELEGRAM_ID` if anything fails (same bot token as healthcheck).
```bash
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_bot/scripts/ops_notify.py
```
Optional env: `OPS_WEBHOOK_URL`, `OPS_PM2_PROCS` (comma-separated), `OPS_SKIP_WEBHOOK=1`, `OPS_SKIP_PM2=1`.

Example cron (once per hour, at minute 0):
```cron
0 * * * * /home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_bot/scripts/ops_notify.py >> /tmp/ops_notify.log 2>&1
```
For every 10 minutes instead, use `*/10` in the first field.

Sanity check (crontab line, script exists, cron service, log tail):
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/sanity_check_ops_cron.sh
```

### Smoke test (automated)
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/smoke_test_webhook.sh
```
Runs unit tests, local webhook GET/POST checks, and the public healthcheck by default. For Messenger behavior, test manually in the Facebook app.

### 📝 Migration Notes
- **March 2026**: Relocated bot from port `5005` to `5006` due to persistent zombie process conflict on the old port. All internal and Nginx configs updated to `5006`.

### Live Logs
To see Joy's thought process and incoming webhooks:
```bash
pm2 logs fb_bot --lines 50
tail -f /home/andre/CKBOOKING/fbauto.log
```

### Environment Settings
Adjust her brain-path or agent ID in `/home/andre/CKBOOKING/.env`:
- `FB_BOT_PORT`: Set to `5006`.
- `FB_APP_SECRET`: Set this to enable Meta `X-Hub-Signature-256` verification on incoming webhook POSTs.
- `OPENCLAW_BIN`: Path to current openclaw binary.
- `AGENT_NAME`: Set to `facebook-guest-bot`.
