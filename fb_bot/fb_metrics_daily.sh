#!/usr/bin/env bash
set -euo pipefail

BOT_DIR="/home/andre/CKBOOKING/fb_bot"
REPORT="$BOT_DIR/fb_metrics_report.py"
OUT_FILE="/tmp/fb_metrics_daily.json"

python3 "$REPORT" --tail 30000 > "$OUT_FILE"
cat "$OUT_FILE"
