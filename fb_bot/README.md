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

### Local dev/test setup (recommended)
Use a project venv so tests and scripts run with consistent dependencies:
```bash
cd /home/andre/CKBOOKING/fb_bot
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -r requirements-dev.txt
pytest -q
```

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

### Telegram bot guardrail run (recommended before/after tg changes)
Runs syntax checks, focused tests in venv, restarts `tg_bot`, and prints health + recent logs.
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/tg_bot_guardrail.sh
```

### Telegram heartbeat checks and watchdog
Manual heartbeat health check:
```bash
/home/andre/CKBOOKING/fb_bot/scripts/check_tg_heartbeat.sh
```

Telegram in-chat ops command:
- `/ops` (or `ops`, `bot ops`) for concise tg runtime health snapshot

Watchdog (auto-heal tg_bot on repeated stale heartbeat):
- Script: `/home/andre/CKBOOKING/fb_bot/scripts/tg_bot_watchdog.sh`
- State: `/home/andre/CKBOOKING/fb_bot/temp/tg_watchdog_state.env`
- Log: `/home/andre/CKBOOKING/fb_bot/logs/tg_watchdog.log`

Current cron (every minute):
```cron
*/1 * * * * TG_HEARTBEAT_STALE_SEC=120 TG_WATCHDOG_FAIL_THRESHOLD=3 TG_WATCHDOG_COOLDOWN_SEC=600 TG_WATCHDOG_GUARDRAIL_MODE=light TG_WATCHDOG_NOTIFY=1 TG_WATCHDOG_NOTIFY_COOLDOWN_SEC=900 /home/andre/CKBOOKING/fb_bot/scripts/tg_bot_watchdog.sh
```

Optional overrides:
- `TG_HEARTBEAT_STALE_SEC` (default `120`)
- `TG_WATCHDOG_FAIL_THRESHOLD` (default `3`)
- `TG_WATCHDOG_COOLDOWN_SEC` (default `600`)
- `TG_WATCHDOG_GUARDRAIL_MODE` (`light` or `full`)
- `TG_WATCHDOG_NOTIFY` (`1` to enable Telegram alerts)
- `TG_WATCHDOG_NOTIFY_COOLDOWN_SEC` (default `900`)
- `TG_WATCHDOG_CHAT_ID` (optional explicit chat id for alerts)

### Trace a booking run by run_id (tg bot)
Filter PM2 logs for one end-to-end booking execution using the propagated `run_id`.
```bash
# explicit run id
python3 /home/andre/CKBOOKING/fb_bot/scripts/trace_run_id.py --run-id 3fa9b8c1d2e4

# auto-detect latest run id found in recent tg_bot logs
python3 /home/andre/CKBOOKING/fb_bot/scripts/trace_run_id.py --latest --lines 2000
```
Optional: add `--json` for machine-readable output.


### FB one-time follow-up nudge (anti-desperate mode)
- Max **one nudge total** per FB lead/thread (never repeated).
- Candidate inquiry is auto-registered when guest asks pricing/availability/booking intent.
- If guest sends opt-out style text (`no`, `later`, `stop`, `wag`, etc.), nudge is disabled.
- Quiet hours supported (default 21:00–08:00 Asia/Manila): nudges are skipped overnight.
- No-response closeout policy: after one nudge and `FB_FOLLOWUP_CLOSE_AFTER_MINUTES`, lead is marked inactive/closed.
- Due nudges and closeouts are processed by cron via `scripts/fb_followup_tick.sh`.

Config in `.env`:
- `FB_FOLLOWUP_ENABLED=1`
- `FB_FOLLOWUP_DELAY_MINUTES=240`
- `FB_FOLLOWUP_CLOSE_AFTER_MINUTES=1440`
- `FB_FOLLOWUP_TEXT=...`
- `FB_FOLLOWUP_QUIET_HOURS_ENABLED=1`
- `FB_FOLLOWUP_QUIET_START_HOUR=21`
- `FB_FOLLOWUP_QUIET_END_HOUR=8`
- `FB_FOLLOWUP_TICK_TOKEN=...` (protected `/followup-tick` trigger)

Manual tick:
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/fb_followup_tick.sh
```

Logs:
- `/home/andre/CKBOOKING/fb_bot/logs/fb_followup_tick.log`

### Availability teaser + language tuning (QoL)
- If requested dates are booked and pre-check includes `next_available`, Joy is instructed to offer that next window in the same reply.
- Lightweight language routing improves response style:
  - English-heavy guest text -> mostly English reply
  - Tagalog-heavy guest text -> mostly Tagalog reply
  - Mixed text -> balanced Taglish reply
- Standard unavailable-date fallback template added:
  - with next available window if available
  - otherwise asks for backup dates

### Fallback reply templates (QoL)
When AI fails/empty/JSON parse error/exception, fb_bot now sends intent-based fallback replies for:
- pricing
- location
- payment
- availability/date prompt
- unavailable-dates with next-window offer
- general inquiry fallback

These are configurable in `.env`:
- `FB_FALLBACK_PRICING_TEXT`
- `FB_FALLBACK_LOCATION_TEXT` (optional override; blank uses built-in location response)
- `FB_FALLBACK_PAYMENT_TEXT`
- `FB_FALLBACK_AVAILABILITY_PROMPT_TEXT`
- `FB_FALLBACK_UNAVAILABLE_WITH_NEXT_TEXT` (supports `{checkin}`, `{checkout}`, `{next_checkin}`, `{next_checkout}`)
- `FB_FALLBACK_UNAVAILABLE_NO_NEXT_TEXT` (supports `{checkin}`, `{checkout}`)
- `FB_FALLBACK_GENERAL_TEXT`

Starter template generator:
```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/fallback_env_template.sh
```
Copy the output into `/home/andre/CKBOOKING/fb_bot/.env`, then restart `fb_bot`.

### Payment proof assistant (manual verify only)
- FB receipt/image attachments now include a structured `PAYMENT PROOF CHECK` summary when forwarded to Telegram.
- System records proof checks in DB table: `fb_payment_proofs`.
- Extracts expected amount/reference from chat context and attempts OCR extraction from image URL.
- Always manual verification; **no auto-approval** is performed.
- If OCR is unavailable/fails, summary includes flags (e.g., `download_failed`, `ocr_unavailable_or_empty`, `amount_not_detected`).

### Workflow upgrades: reopen + priority queue + handoff packet
- Reopen-on-reply: if a lead previously marked `closed_no_reply` (or closed/inactive) sends a new message, stage is auto-reopened to `qualified`.
- Priority queue JSON is generated from lead pipeline with ordering by bucket/score recency:
  - `/home/andre/CKBOOKING/fb_bot/logs/fb_priority_queue.json`
- Booking handoff packet: first time a lead reaches `payment_pending`, Telegram gets a structured packet for owner action.
- Follow-up closeout now also marks lead stage as `closed_no_reply` in pipeline CSV.
- Lead dedup/merge enabled in pipeline writer:
  - hard merge by `sender_id` (FB ID)
  - soft merge by normalized name within 72-hour window (non-booked leads only)

### High-ROI conversion guardrails
- Quote completeness checker: for pricing/availability intents, if reply is missing required quote details, bot appends safe fallback quote details before sending.
- Payment completion accelerator: for `payment_pending` stage, bot can send one gentle reminder after `FB_PAYMENT_PENDING_REMINDER_MINUTES` (default 180) and notifies owner.
- Weekly funnel snapshot included in followup tick payload and via weekly digest script:
  - `/home/andre/CKBOOKING/fb_bot/scripts/fb_weekly_funnel_digest.py`
  - cron default: `0 9 * * 1`

### Config matrix (path/timeouts/ops overrides)
Set these in `/home/andre/CKBOOKING/fb_bot/.env` when needed:

| Variable | Default | Purpose |
|---|---|---|
| `FB_BOT_LOGS_DIR` | `/home/andre/CKBOOKING/fb_bot/logs` | Ops metrics + dead-letter logs directory |
| `FB_BOT_ASSETS_ROOT_DIR` | `/home/andre/CKBOOKING/fb_bot/assets` | Root assets directory |
| `FB_BOT_PROMO_ASSET_DIR` | `/home/andre/CKBOOKING/fb_bot/assets/ckpromotional` | Promo photo/video asset directory |
| `FB_AUTO_REPLY_STATE_PATH` | `/home/andre/CKBOOKING/fb_bot/auto_reply_state.txt` | Auto-reply ON/OFF state file |
| `FB_BOT_WORKFLOW_DIR` | `/home/andre/CKBOOKING/fb_bot/temp` | Workflow temp directory |
| `FB_BOT_HEARTBEAT_FILE` | `/home/andre/CKBOOKING/fb_bot/temp/tg_poll_heartbeat.txt` | Telegram poll heartbeat file |
| `FB_HEARTBEAT_STALE_SECONDS` | `180` | Heartbeat freshness threshold for status |
| `FB_PENDING_POST_PATH` | `/tmp/pending_fb_post.json` | Pending FB photo-post handoff file |
| `CK_BOOKINGS_CSV_PATH` | `/home/andre/CKBOOKING/bookings.csv` | Booking CSV fallback path |
| `FB_PM2_LOG_PATH` | `/home/andre/.pm2/logs/fb-bot-out.log` | PM2 out log path used by `/status` |
| `FB_API_TIMEOUT` | `15` | Facebook API request timeout (seconds) |
| `TELEGRAM_API_TIMEOUT` | `15` | Telegram API request timeout (seconds) |
| `OPS_ALERT_THROTTLE_SECONDS` | `600` | Ops alert throttle window (seconds) |
| `TELEGRAM_NETWORK_WARN_THROTTLE_SEC` | `60` | Telegram network warning throttle (seconds) |
| `TELEGRAM_POLL_RETRY_BASE_SEC` | `5.0` | Telegram polling retry base backoff |
| `TELEGRAM_POLL_RETRY_MAX_SEC` | `60.0` | Telegram polling retry max backoff cap |
| `FB_FALLBACK_PRICING_TEXT` | (set in `.env`) | Pricing fallback reply when AI fails |
| `FB_FALLBACK_LOCATION_TEXT` | blank (optional) | Location fallback override; blank uses built-in location response |
| `FB_FALLBACK_PAYMENT_TEXT` | (set in `.env`) | Payment fallback reply when AI fails |
| `FB_FALLBACK_AVAILABILITY_PROMPT_TEXT` | (set in `.env`) | Availability prompt fallback when dates are missing/unclear |
| `FB_FALLBACK_UNAVAILABLE_WITH_NEXT_TEXT` | (set in `.env`) | Unavailable-dates fallback with placeholders `{checkin}`, `{checkout}`, `{next_checkin}`, `{next_checkout}` |
| `FB_FALLBACK_UNAVAILABLE_NO_NEXT_TEXT` | (set in `.env`) | Unavailable-dates fallback with placeholders `{checkin}`, `{checkout}` |
| `FB_FALLBACK_GENERAL_TEXT` | (set in `.env`) | General fallback reply when AI fails |
| `FB_PAYMENT_PENDING_REMINDER_MINUTES` | `180` | One-time reminder delay for `payment_pending` leads |
| `FB_PAYMENT_PENDING_REMINDER_TEXT` | (set in `.env`) | One-time gentle payment proof reminder text |
| `CHECK_AVAIL_SCRIPT_PATH` | `/home/andre/.openclaw/ck-tools/booking/check_availability.py` | Local availability pre-check script path |
| `CHECK_AVAIL_PYTHON_PATH` | `/home/andre/venv/bin/python3` | Python interpreter for pre-check script |
