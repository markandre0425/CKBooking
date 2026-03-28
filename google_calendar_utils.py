import subprocess
import json
import os
import requests
from datetime import datetime
from dotenv import load_dotenv
import pytz

# Load environment variables (from .env)
load_dotenv()

manila_tz = pytz.timezone('Asia/Manila')

# Path to the gws binary
GWS_BIN = "/home/andre/.npm-global/bin/gws"

# Telegram Configuration
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
OWNER_TELEGRAM_ID = os.environ.get("OWNER_TELEGRAM_ID")

def send_telegram_alert(message):
    """Sends a Telegram notification to the owner for system failures."""
    if not TELEGRAM_BOT_TOKEN or not OWNER_TELEGRAM_ID:
        print("Telegram Config Missing: Skipping alert.")
        return False
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": OWNER_TELEGRAM_ID,
        "text": f"🚨 **CK SYSTEM ALERT** 🚨\n{message}",
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, json=payload, timeout=10)
        return True
    except Exception as e:
        print(f"Failed to send Telegram alert: {e}")
        return False

def format_date_for_gws(date_str, is_end=False):
    """
    Ensures date strings are in a format gws likes (ISO 8601).
    """
    if not date_str:
        return None
    
    # Simple check for YYYY-MM-DD
    if len(date_str) == 10 and date_str.count('-') == 2:
        if is_end:
            # Check-out time is 11:00 AM
            return f"{date_str}T11:00:00+08:00"
        else:
            # Check-in time is 2:00 PM (14:00)
            return f"{date_str}T14:00:00+08:00"
    
    return date_str

def check_availability(start_time, end_time):
    """
    Checks availability using gws calendar events list.
    Returns True if AVAILABLE (no blocking events found).
    Returns False if BOOKED or on ERROR (Safe-by-default).
    """
    try:
        start_iso = format_date_for_gws(start_time)
        end_iso = format_date_for_gws(end_time, is_end=True)
        
        params = json.dumps({
            "calendarId": "primary",
            "timeMin": start_iso,
            "timeMax": end_iso,
            "singleEvents": True
        })
        
        cmd = [
            GWS_BIN, "calendar", "events", "list",
            "--params", params,
            "--format", "json"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.stdout.strip():
            # Robustly find JSON start
            stdout_clean = result.stdout.strip()
            if '{' in stdout_clean:
                try:
                    json_start = stdout_clean.find('{')
                    data = json.loads(stdout_clean[json_start:])
                    
                    if isinstance(data, dict) and "error" in data:
                        raise Exception(f"GWS List Error: {data['error'].get('message')}")
                    
                    items = data.get("items", [])
                    # Filter out non-blocking events (transparent or cancelled)
                    blocking_events = [
                        e for e in items
                        if e.get("transparency") != "transparent" and e.get("status") != "cancelled"
                    ]
                    
                    return len(blocking_events) == 0
                except json.JSONDecodeError as je:
                    raise Exception(f"JSON Decode Error in check_availability: {je}")
        
        if result.returncode != 0:
            raise Exception(f"GWS List Exit Code {result.returncode}. Stderr: {result.stderr}")
            
        return True # Truly no output means free
    except Exception as e:
        # Re-raise to let caller handle fallback
        raise e

def get_philippine_holidays(start_time, end_time):
    """
    Fetches holidays from the 'Holidays in Philippines' calendar.
    Returns a set of date strings (YYYY-MM-DD).
    """
    try:
        holiday_cal_id = "en.philippines#holiday@group.v.calendar.google.com"
        start_iso = format_date_for_gws(start_time)
        end_iso = format_date_for_gws(end_time, is_end=True)
        
        params = json.dumps({
            "calendarId": holiday_cal_id,
            "timeMin": start_iso,
            "timeMax": end_iso,
            "singleEvents": True
        })
        
        cmd = [
            GWS_BIN, "calendar", "events", "list",
            "--params", params,
            "--format", "json"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        holidays = set()
        if result.stdout.strip():
            stdout_clean = result.stdout.strip()
            if '{' in stdout_clean:
                json_start = stdout_clean.find('{')
                data = json.loads(stdout_clean[json_start:])
                items = data.get("items", [])
                for item in items:
                    start_data = item.get("start", {})
                    # Holidays are usually 'date' only
                    date_raw = start_data.get("date") or start_data.get("dateTime", "")[:10]
                    if date_raw:
                        holidays.add(date_raw)
        return holidays
    except Exception as e:
        print(f"Error in get_philippine_holidays: {e}")
        return set()

def get_raw_bookings(start_time, end_time):
    """
    Returns raw event data as a list of dictionaries.
    Used by bridge for technical formatting.
    """
    try:
        start_iso = format_date_for_gws(start_time)
        end_iso = format_date_for_gws(end_time, is_end=True)
        
        params = json.dumps({
            "calendarId": "primary",
            "timeMin": start_iso,
            "timeMax": end_iso,
            "singleEvents": True,
            "orderBy": "startTime"
        })
        
        cmd = [
            GWS_BIN, "calendar", "events", "list",
            "--params", params,
            "--format", "json"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.stdout.strip():
            stdout_clean = result.stdout.strip()
            if '{' in stdout_clean:
                json_start = stdout_clean.find('{')
                data = json.loads(stdout_clean[json_start:])
                return data.get("items", [])
        return []
    except Exception as e:
        print(f"Error in get_raw_bookings: {e}")
        return []

def list_bookings(start_time, end_time):
    """
    Fetches and formats events between start_time and end_time.
    Human-friendly format for Telegram.
    """
    try:
        events = get_raw_bookings(start_time, end_time)
        if not events:
            return "No bookings found for these dates."
        
        summary = "📅 Bookings found:\n"
        for event in events:
            start_data = event.get("start", {})
            start_raw = start_data.get("dateTime") or start_data.get("date", "")
            title = event.get("summary", "No Title")
            
            # Format date for readability
            try:
                if 'T' in start_raw:
                    dt = datetime.fromisoformat(start_raw.replace('Z', '+00:00')).astimezone(manila_tz)
                    date_str = dt.strftime('%B %d, %Y %H:%M')
                else:
                    dt = datetime.strptime(start_raw, '%Y-%m-%d')
                    date_str = dt.strftime('%B %d, %Y')
            except:
                date_str = start_raw
                
            summary += f"- {date_str}: {title}\n"
        return summary
    except Exception as e:
        return f"Exception in list_bookings: {e}"

def add_booking(guest_name, start_time, end_time, vehicle, amount, visitors="", dp=""):
    """
    Creates a new event using gws calendar events insert.
    """
    try:
        start_iso = format_date_for_gws(start_time)
        end_iso = format_date_for_gws(end_time, is_end=True)
        
        summary = f"Booking: {guest_name}"
        description = f"Vehicle: {vehicle}\nAmount: {amount}"
        if visitors:
            description += f"\nVisitors: {visitors}"
        if dp:
            description += f"\nDownpayment: {dp}"
        
        params = json.dumps({"calendarId": "primary"})
        event_body = json.dumps({
            "summary": summary,
            "description": description,
            "start": {"dateTime": start_iso},
            "end": {"dateTime": end_iso}
        })
        
        # Command: gws calendar events insert --params '{"calendarId": "primary"}' --json '...'
        cmd = [
            GWS_BIN, "calendar", "events", "insert",
            "--params", params,
            "--json", event_body
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            return True
        else:
            print(f"GWS Insert Error: {result.stderr} {result.stdout}")
            return False
    except Exception as e:
        print(f"Exception in add_booking: {e}")
        return False

def delete_booking(guest_name, start_time, end_time):
    """
    Deletes ALL events from Google Calendar matching guest_name and dates.
    Widens search to full day (or range) to ensure all duplicates are caught.
    """
    try:
        # If end_time is same as start_time, widen end_time by 1 day to 
        # ensure get_raw_bookings has a valid range (14:00 to 11:00 next day)
        if start_time == end_time:
            from datetime import timedelta
            end_dt = datetime.strptime(end_time, "%Y-%m-%d") + timedelta(days=1)
            end_time = end_dt.strftime("%Y-%m-%d")

        events = get_raw_bookings(start_time, end_time) 
        deleted_any = False
        
        for event in events:
            if guest_name.lower() in event.get("summary", "").lower():
                event_id = event["id"]
                print(f"🗑️ Deleting event ID: {event_id} ({event.get('summary')})")
                params = json.dumps({"calendarId": "primary", "eventId": event_id})
                cmd = [GWS_BIN, "calendar", "events", "delete", "--params", params]
                subprocess.run(cmd, capture_output=True, text=True)
                deleted_any = True
        
        return deleted_any
    except Exception as e:
        print(f"Exception in delete_booking: {e}")
        return False

def get_property_info(today_str):
    """Returns the global property info and AI context."""
    # Note: Availability list is handled separately by the callers usually, 
    # but we could also wrap it here if we wanted 'Full Context' centralization.
    return f"""### CK TRANSIENT INN - PROPERTY INFO
- TODAY'S DATE: {today_str}
- TIMEFRAME LOCK: NEVER offer dates BEFORE {today_str}.
- LOCATION: The Courtyards Condominium, Unit 4-224, Leonilla Hill, Baguio City.
- LANDMARKS: Very near Botanical Garden, Camp John Hay, and Bell Church.
- SMOKING/VAPING: Only allowed at B2 (near motorcycle parking). KEEP UNIT SMOKE-FREE.
- RATE: ₱1,500/night (Weekday) | ₱1,800/night (Weekend/Holiday/Peak Season).
- PEAK SEASON: December, January, February (Panagbenga), April 1-20, May.
- MIN STAY: 2 nights minimum.
- TO BOOK: Direct guests to https://cktransientinn.tech"""

if __name__ == '__main__':
    # Simple CLI for the website backend
    import sys
    if len(sys.argv) < 2:
        print("Usage: google_calendar_utils.py <list|check|add|info> [args]")
        sys.exit(1)
    
    cmd = sys.argv[1]
    if cmd == "info":
        # Returns global property context
        today = sys.argv[2] if len(sys.argv) > 2 else datetime.now(manila_tz).strftime("%Y-%m-%d")
        print(get_property_info(today))
        sys.exit(0)
        
    if cmd == "list":
        # python3 google_calendar_utils.py list [start] [end]
        start = sys.argv[2] if len(sys.argv) > 2 else datetime.now(manila_tz).strftime("%Y-%m-%d")
        now_dt = datetime.now(manila_tz)
        end = sys.argv[3] if len(sys.argv) > 3 else (now_dt.replace(year=now_dt.year + 1)).strftime("%Y-%m-%d")
        events = get_raw_bookings(start, end)
        for e in events:
            estart = e.get('start', {}).get('date') or e.get('start', {}).get('dateTime', '')[:10]
            eend = e.get('end', {}).get('date') or e.get('end', {}).get('dateTime', '')[:10]
            summary = e.get("summary", "No Title")
            print(f"BOOKED: {estart} to {eend} | Guest: {summary}")

    elif cmd == "check":
        # python3 google_calendar_utils.py check start end
        start, end = sys.argv[2], sys.argv[3]
        print(f"AVAILABLE: {check_availability(start, end)}")

    elif cmd == "add":
        # python3 google_calendar_utils.py add name start end vehicle amount
        if len(sys.argv) < 7:
            print("Usage: add <name> <start> <end> <vehicle> <amount>")
        else:
            success = add_booking(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6])
            print(f"SUCCESS: {success}")
