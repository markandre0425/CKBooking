# CKBOOKING

This repo contains the current CK Transient Inn automation scripts. The active code is organized around two main folders:

- `fb_bot/` for the Facebook Messenger webhook bot and related bot helpers
- `fb_post/` for Facebook post generation and posting utilities

Root-level utility scripts are still used for operations that apply to the whole repo, such as `reminders.py`, `inspect_db.py`, and `db_tool.py`.

## Current Layout

- `fb_bot/fb_webhook.py`: active Flask webhook for Messenger replies
- `fb_bot/scripts/healthcheck.py`: external webhook health check and alerting
- `fb_bot/db.py`: shared SQLite access for bot memory and context
- `fb_post/fb_poster.py`: Facebook posting workflow entrypoint
- `reminders.py`: root-level reminder sender
- `inspect_db.py`: quick database inspection helper
- `db_tool.py`: CLI helper for ad hoc SQL queries

## Environment Files

The repo currently uses two explicit env loading paths:

- `fb_bot/.env`: used by the running Messenger bot and bot-local scripts
- `.env`: used by root-level utility scripts

There should be no reliance on implicit `load_dotenv()` discovery between the two locations.

## Runtime Notes

- The canonical database path is `/home/andre/CKBOOKING/ck_booking.db`
- The Messenger webhook runs on port `5006`
- PM2 should use `/home/andre/venv/bin/python3` as the interpreter for `fb_bot`

## Common Commands

```bash
# fb_bot runs under Gunicorn (see fb_bot/scripts/run_gunicorn.sh and fb_bot/README.md)
pm2 restart fb_bot --update-env
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_bot/scripts/healthcheck.py
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_post/fb_poster.py
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/inspect_db.py
python3 /home/andre/CKBOOKING/db_tool.py "SELECT name FROM sqlite_master WHERE type='table'"
```

## Smoke testing (automated + manual)

After deploy or PM2 changes:

```bash
bash /home/andre/CKBOOKING/fb_bot/scripts/smoke_test_webhook.sh
```

This runs `fb_bot` unit tests, checks local `GET/POST /webhook`, and (by default) the public URL healthcheck. It does **not** send Facebook messages — in Messenger, manually verify replies for rates, location, photos, and messages with punctuation.

Set `SMOKE_CHECK_PUBLIC=0` to skip the external healthcheck (e.g. offline debugging).

## Gunicorn tuning

`fb_bot/scripts/run_gunicorn.sh` uses **`gthread`** workers so `--threads` is honored. Override via environment:

- `GUNICORN_WORKERS` (default `2`)
- `GUNICORN_THREADS` (default `1`) — increase for concurrent I/O-bound webhook threads if needed
- `GUNICORN_TIMEOUT` (default `120` seconds) — raise if OpenClaw or Graph calls occasionally exceed this

## Notes

- `fb_bot/README.md` contains bot-specific operational notes
- This root README is meant to describe the current repo layout, not aspirational architecture
