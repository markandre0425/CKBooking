import os
import sys
import csv
from datetime import datetime, timedelta

# Ensure we can import google_calendar_utils from the parent directory
BOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BOT_DIR not in sys.path:
    sys.path.append(BOT_DIR)

import google_calendar_utils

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
        
    active_calendar_bookings = []
    for e in events:
        if e.get("status") == "cancelled" or e.get("transparency") == "transparent":
            continue
        g_name = e.get("summary", "No Title").strip()
        c_in = parse_date(e.get("start", {}).get("date") or e.get("start", {}).get("dateTime", ""))
        c_out = parse_date(e.get("end", {}).get("date") or e.get("end", {}).get("dateTime", ""))
        active_calendar_bookings.append({
            "guest": g_name,
            "checkin": c_in,
            "checkout": c_out
        })

    # 2. Read CSV
    if not os.path.exists(CSV_PATH):
        print(f"File not found: {CSV_PATH}")
        return
        
    rows = []
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader)]
        for r in reader:
            if not any(r): continue
            rows.append(r)
            
    def matches(csv_guest, csv_in, csv_out, cal_b):
        return (csv_in == cal_b["checkin"] and 
                csv_out == cal_b["checkout"] and 
                csv_guest.lower() == cal_b["guest"].lower())
                
    modified = False
    
    # Step A: Check existing rows for cancellations
    for i, row in enumerate(rows):
        # Pad row if needed
        while len(row) < len(header):
            row.append("")
            
        status = row[8].strip() if len(row) > 8 else ""
        if status == "Confirmed":
            csv_in = row[2].strip()
            csv_out = row[3].strip()
            
            # Only process future or ongoing bookings
            if csv_out >= start_time:
                csv_guest = row[1].strip()
                # Is this booking in the active calendar?
                found = any(matches(csv_guest, csv_in, csv_out, cal_b) for cal_b in active_calendar_bookings)
                if not found:
                    print(f"🔄 Cancellation detected: {csv_guest} on {csv_in}")
                    rows[i][8] = "Cancelled"
                    modified = True

    # Step B: Check for new calendar events not in CSV
    for cal_b in active_calendar_bookings:
        # Check if cal_b exists in any row
        found = False
        for row in rows:
            csv_guest = row[1].strip()
            csv_in = row[2].strip()
            csv_out = row[3].strip()
            if matches(csv_guest, csv_in, csv_out, cal_b):
                found = True
                break
        
        if not found:
            print(f"🆕 New booking detected: {cal_b['guest']} on {cal_b['checkin']}")
            new_row = [
                now.strftime("%Y-%m-%d %H:%M:%S"),
                cal_b['guest'],
                cal_b['checkin'],
                cal_b['checkout'],
                "", "", "", "", "Confirmed"
            ]
            rows.append(new_row)
            modified = True
            
    if modified:
        with open(CSV_PATH, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(header)
            for r in rows:
                writer.writerow(r)
        print("✅ CSV successfully synced and updated.")
    else:
        print("✅ CSV is already up to date.")

if __name__ == "__main__":
    sync()
