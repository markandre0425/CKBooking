import os
import sys
import csv
from datetime import datetime, timedelta

# Ensure we can import google_calendar_utils from the parent directory
BOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BOT_DIR not in sys.path:
    sys.path.append(BOT_DIR)

import google_calendar_utils
import booking_sync

CSV_PATH = os.path.join(os.path.dirname(BOT_DIR), 'bookings.csv')

def parse_date(date_str):
    if not date_str: return ""
    return date_str.split('T')[0]

def sync():
    now = datetime.now()
    start_time = now.strftime("%Y-%m-%d")
    end_time = (now + timedelta(days=90)).strftime("%Y-%m-%d")
    
    print(f"Fetching Google Calendar events from {start_time} to {end_time}...")
    
    # 1. Fetch live active events
    try:
        events = google_calendar_utils.get_raw_bookings(start_time, end_time)
    except Exception as e:
        print(f"Failed to fetch calendar events: {e}")
        return
        
    booking_sync.rebuild_bookings_csv(CSV_PATH, events)
    print("✅ CSV successfully rebuilt from confirmed Google Calendar events.")

if __name__ == "__main__":
    sync()
