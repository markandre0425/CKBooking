#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/andre/CKBOOKING/fb_bot"
BACKUP_DIR="$ROOT/backups"
TS="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

echo "[1/5] Syntax check"
python3 -m py_compile "$ROOT/fb_webhook.py" "$ROOT/db.py" "$ROOT/botpkg/tg_message_handlers.py"

echo "[2/5] Backup key files"
cp "$ROOT/fb_webhook.py" "$BACKUP_DIR/fb_webhook.py.$TS"
cp "$ROOT/db.py" "$BACKUP_DIR/db.py.$TS"
cp "$ROOT/.env" "$BACKUP_DIR/env.$TS" 2>/dev/null || true

echo "[3/5] Restart fb_bot"
pm2 restart fb_bot
sleep 2

echo "[4/5] Health quick check"
pm2 describe fb_bot | sed -n '1,22p'

echo "[5/5] Done"
echo "backup_tag=$TS"
