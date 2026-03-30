#!/bin/bash
# Start CKBooking Facebook bot, always using the virtualenv

VENV_PATH="/home/andre/venv"
BOT_PATH="/home/andre/CKBOOKING/fb_bot/fb_webhook.py"
LOG_PATH="/home/andre/CKBOOKING/fb_bot/webhook.log"

source "$VENV_PATH/bin/activate"
nohup python "$BOT_PATH" > "$LOG_PATH" 2>&1 &
echo "[CKBooking FB Bot started at $(date)] PID: $!"