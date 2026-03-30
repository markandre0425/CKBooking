#!/home/andre/venv/bin/python3
import csv
import os
import requests
from datetime import datetime, timedelta
from pathlib import Path
import pytz
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "fb_bot"))

from root_env_config import load_root_env_file
from telegram_formatting import build_plain_text_payload

manila_tz = pytz.timezone('Asia/Manila')

BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR / "bookings.csv"

load_root_env_file()

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID", os.environ.get("OWNER_TELEGRAM_ID"))

if not BOT_TOKEN or not GROUP_ID:
    raise RuntimeError(
        "Missing required environment variables in reminders.py: TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_ID/OWNER_TELEGRAM_ID"
    )

def send_telegram_message(text):
    """Sends a text message to the Telegram group."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = build_plain_text_payload(GROUP_ID, text)
    try:
        res = requests.post(url, json=payload, timeout=5)
        return res.json().get("ok")
    except Exception as e:
        print(f"Error sending Telegram message: {e}")
        return False

def check_tomorrow_checkins():
    if not os.path.exists(CSV_FILE):
        print("DEBUG: CSV file not found.")
        return

    tomorrow = (datetime.now(manila_tz) + timedelta(days=1)).strftime("%Y-%m-%d")
    print(f"🔍 Searching for check-ins on {tomorrow}...")
    
    reminders = []
    seen_bookings = set()
    
    try:
        with open(CSV_FILE, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Handle potential spaces in headers
            headers = [h.strip() for h in reader.fieldnames]
            
            for row in reader:
                # Clean up keys and values safely
                cleaned_row = {}
                for k, v in row.items():
                    if k is None: continue
                    cleaned_k = k.strip() if isinstance(k, str) else k
                    cleaned_v = v.strip() if isinstance(v, str) else v
                    cleaned_row[cleaned_k] = cleaned_v
                
                checkin = cleaned_row.get("Check-in")
                status = cleaned_row.get("Status", "Confirmed")
                guest = cleaned_row.get("Guest", "Unknown")
                vehicle = cleaned_row.get("Vehicle", "N/A")
                
                # Deduplication logic: (Guest, Vehicle, Check-in)
                booking_key = (guest, vehicle, checkin)
                
                if checkin == tomorrow and status != "CANCELLED":
                    if booking_key not in seen_bookings:
                        reminders.append(cleaned_row)
                        seen_bookings.add(booking_key)
                    
        if reminders:
            count = len(reminders)
            summary = f"🔔 <b>REMINDER:</b> There {'is' if count == 1 else 'are'} {count} check-in{'s' if count != 1 else ''} for tomorrow!\n\n"
            for r in reminders:
                guest = r.get('Guest', 'Unknown')
                checkout = r.get('Check-out', 'N/A')
                vehicle = r.get('Vehicle', 'N/A')
                amount = r.get('Amount', 'N/A')
                dp = r.get('Downpayment', 'N/A')
                
                summary += f"👤 <b>Guest:</b> {guest}\n"
                summary += f"🗓️ <b>Until:</b> {checkout}\n"
                summary += f"🚗 <b>Vehicle:</b> {vehicle}\n"
                summary += f"💰 <b>Amount:</b> {amount} (DP: {dp})\n"
                summary += "──────────────────────\n"
            
            print(summary)
            send_telegram_message(summary)
        else:
            print("No check-ins found for tomorrow.")
            # Optional: Notify that search was performed
            # send_telegram_message("🔍 Daily check-in search completed. No bookings for tomorrow.")
            
    except Exception as e:
        print(f"DEBUG: Error reading CSV in reminders: {e}")

if __name__ == "__main__":
    check_tomorrow_checkins()
