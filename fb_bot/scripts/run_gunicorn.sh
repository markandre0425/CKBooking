#!/usr/bin/env bash
# Production entry: Gunicorn WSGI server for fb_webhook Flask app.
# PM2 should use this instead of `python fb_webhook.py` (Flask dev server).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VENV_PYTHON="${VENV_PYTHON:-/home/andre/venv/bin/python3}"
PORT="${FB_BOT_PORT:-5006}"
WORKERS="${GUNICORN_WORKERS:-2}"
THREADS="${GUNICORN_THREADS:-10}"
TIMEOUT="${GUNICORN_TIMEOUT:-120}"

# gthread is required for --threads to take effect (sync workers ignore threads).
exec "$VENV_PYTHON" -m gunicorn \
  --worker-class gthread \
  --workers "$WORKERS" \
  --threads "$THREADS" \
  --bind "127.0.0.1:${PORT}" \
  --timeout "$TIMEOUT" \
  --access-logfile - \
  --error-logfile - \
  fb_webhook:app
