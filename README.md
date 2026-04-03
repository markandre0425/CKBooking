# CKBOOKING (v2)

This repository contains the CK Transient Inn automation infrastructure. The `v2` branch introduces hardened configuration, unified database path handling, and improved repository hygiene for easier maintenance and secure handovers.

## Core Structure

- `fb_bot/`: Facebook Messenger webhook bot and specialized helpers.
- `fb_post/`: Facebook post generation and promotional utilities, including `fb_post/fb_poster.py`.
- root-level: Operational scripts (`reminders.py`, `inspect_db.py`, `db_tool.py`).

## Configuration System

The repo uses a tiered environment configuration:
- `fb_bot/env_config.py`: Canonical loader for both bot-specific (`fb_bot/.env`) and root-level (`.env`) environments.
- Environment variables are **required** for production:
    - `FB_APP_SECRET`: Mandatory for secure signature verification.
    - `FB_PAGE_ACCESS_TOKEN`: Graph API access.
    - `TELEGRAM_BOT_TOKEN` & `OWNER_TELEGRAM_ID`: Alerting and forwarding.

## Unified Database

Access the SQLite database through the canonical helper:
- `fb_bot/db_paths.py`: Resolves `/home/andre/CKBOOKING/ck_booking.db` as the single source of truth.

## Common Operations

```bash
# Force a health audit after changes
/home/andre/venv/bin/python3 fb_bot/scripts/healthcheck.py

# Run database inspections
/home/andre/venv/bin/python3 inspect_db.py
/home/andre/venv/bin/python3 db_tool.py "SELECT * FROM successful_interactions LIMIT 5"
```

## PM2 & Deployment

- Bot entrypoint: `fb_bot/scripts/run_gunicorn.sh` (Port `5001` in `v2` via `ecosystem.config.js`).
- Interpretation: Always use `/home/andre/venv/bin/python3` for consistency.

---
*Note: This README is maintained for v2 operational clarity.*
