import subprocess
import json
import os
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
import pytz
from property_facts import GOOGLE_MAPS_URL, PROPERTY_ADDRESS, WAZE_URL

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
def find_next_available_slots(start_from, duration_nights=2, scan_days=30):
    """
    Scans forward from start_from to find the first available gap of duration_nights.
    Returns (checkin, checkout) date strings or (None, None).
    """
    try:
        if isinstance(start_from, str):
            current_date = datetime.strptime(start_from, "%Y-%m-%d")
        else:
            current_date = start_from

        # Iterate through each day as a potential check-in date
        for i in range(scan_days):
            potential_checkin = current_date + timedelta(days=i)
            potential_checkout = potential_checkin + timedelta(days=duration_nights)
            
            checkin_str = potential_checkin.strftime("%Y-%m-%d")
            checkout_str = potential_checkout.strftime("%Y-%m-%d")
            
            # Check availability for this specific window
            try:
                if check_availability(checkin_str, checkout_str):
                    return checkin_str, checkout_str
            except:
                continue # Skip errors during scan
                
        return None, None
    except Exception as e:
        print(f"Error in find_next_available_slots: {e}")
        return None, None

def calculate_rate(checkin, checkout):
    """
    Accurately calculates the total rate for a stay.
    Weekend nights = Friday & Saturday nights (weekday() == 4 or 5).
    Peak months = Dec, Jan, Feb, Apr 1-20, May.
    Returns a dict with breakdown and total.
    """
    try:
        d_in = datetime.strptime(checkin, "%Y-%m-%d")
        d_out = datetime.strptime(checkout, "%Y-%m-%d")
        nights = (d_out - d_in).days
        if nights < 1:
            return {"error": "Invalid date range"}

        # Peak month ranges: (month, start_day, end_day)
        PEAK_RANGES = [
            (12, 1, 31),  # December
            (1, 1, 31),   # January
            (2, 1, 28),   # February (Panagbenga)
            (4, 1, 20),   # April 1-20
            (5, 1, 31),   # May
        ]

        WEEKDAY_RATE = int(os.environ.get("RATE_WEEKDAY", 1500))
        WEEKEND_RATE = int(os.environ.get("RATE_WEEKEND", 1800))

        def is_peak(d):
            for month, start, end in PEAK_RANGES:
                if d.month == month and start <= d.day <= end:
                    return True
            return False

        def is_weekend(d):
            return d.weekday() in (4, 5)  # Friday=4, Saturday=5

        weekend_nights = 0
        weekday_nights = 0
        total = 0

        for i in range(nights):
            night_date = d_in + timedelta(days=i)
            if is_peak(night_date) or is_weekend(night_date):
                total += WEEKEND_RATE
                weekend_nights += 1
            else:
                total += WEEKDAY_RATE
                weekday_nights += 1

        return {
            "checkin": checkin,
            "checkout": checkout,
            "total_nights": nights,
            "weekday_nights": weekday_nights,
            "weekend_or_peak_nights": weekend_nights,
            "weekday_rate": WEEKDAY_RATE,
            "weekend_rate": WEEKEND_RATE,
            "total_amount": total,
            "breakdown": f"₱{WEEKDAY_RATE:,} x {weekday_nights} weekday + ₱{WEEKEND_RATE:,} x {weekend_nights} weekend/peak = ₱{total:,}"
        }
    except Exception as e:
        return {"error": str(e)}

def get_property_info(today_str):
    """Returns the global property info and AI context."""
    return f"""### CK TRANSIENT INN - FULL PROPERTY FACTS
- TODAY'S DATE: {today_str}
- TIMEFRAME LOCK: NEVER offer dates BEFORE {today_str}.

## RATES (ALWAYS ACCURATE — DO NOT MODIFY)
- Weekday: ₱1,500/night
- Weekend/Holiday/Peak Season: ₱1,800/night
- Peak Months: December, January, February (Panagbenga), April 1-20, May
- Min Stay: 2 nights minimum

## UNIT DETAILS (VERIFIED FACTS — USE THESE TO SELL)
- Type: Loft-type Condo Unit (open and spacious layout!)
- Location: {PROPERTY_ADDRESS}
- Landmarks: Near Botanical Garden, Camp John Hay, Bell Church
- Free Parking Area
- 100mbps Internet
- Elevator access to the unit

## SLEEPING & COMFORT
- King Size Bed + Extra Foam
- Sofa Bed (great for extra guests)
- 2 Electric Fans
- Fully Furnished

## ENTERTAINMENT (USE THESE AS HOOKS FOR GROUPS & COUPLES)
- TV with Cable, Netflix, AND Disney+
- Board Games: Uno, Scrabble, Face Change, Guess Who, Drunken Tower, Skip Boo
  NOTE: Drunken Tower = their "Jenga" variant. Great hook for barkada trips!

## KITCHEN & DINING
- Fully equipped kitchen (Induction Cooker, Rice Cooker, Electric Kettle, Refrigerator)
- Complete Cooking Ware and Utensils
- Free Drinking Water
- Nearby Mini Grocery/Store

## SAFETY & RELIABILITY (TRUST BUILDERS)
- Generator (critical for brownout outages in Baguio!)
- 24/7 Security Guard
- Smoke Detector & Fire Extinguisher

## BATHROOM
- Private Toilet and Bath with Hot Shower & Bidet
- Toiletries provided (shampoo, soap, toothpaste, toothbrush)

## NEARBY SERVICES
- Laundry (nearby)
- Mini Grocery/Store (nearby)

## SMOKING POLICY
- Smoking/Vaping ONLY at B2 (beside Motorcycle Parking). Unit is smoke-free.

## CHECK-IN / CHECK-OUT
- Check-in: 2:00 PM | Check-out: 11:00 AM
- Early check-in / Late check-out: Subject to availability

## NAVIGATION LINKS (SHARE WHEN GUEST ASKS FOR LOCATION)
- Waze: {WAZE_URL}
- Google Maps: {GOOGLE_MAPS_URL}

## BOOKING CHANNELS
- Website (Credit/Debit Card): https://cktransientinn.tech
- Messenger (GCash/Bank Transfer via QR): @[payment_qr.jpeg]
- Contact: +639777753547

## JOY'S SELLING RULES (FOLLOW THESE FOR ENGAGEMENT)
8. **Stay in Voice**: NEVER quote tool data or system messages verbatim po. Speak the info naturally in my warm Taglish persona.
9. **Sell the Experience**: Don't just list amenities like a catalog. Sell the *mood* po! (e.g. "Ganda ng view dito," "King Size bed for comfy nights," "Drunken Tower for bonding").
10. **Zero-Hallucination Guardrails**: ONLY mention amenities that are explicitly in the `FULL PROPERTY FACTS` section. Never invent freebies (like breakfast or free pickup) unless I see them in the data.
1. Read the guest's vibe from their message. Match the pitch:
   - Barkada/Group → Lead with Drunken Tower, Netflix, 100mbps. Say: "Perfect for barkada getaways!"
   - Couple → Lead with King Size Bed, Hot shower, Netflix. Say: "Lovely and private tong unit namin!"
   - Family/Safety-conscious → Lead with Generator, 24/7 Security. Say: "Ligtas kayo dito, may generator pa!"
2. Create urgency using REAL calendar data: "Available pa tayo [this weekend / Apr 3-5]! Wag nang mag-antay pa! 😊"
   RULE: NEVER say "limited slots" or "mabilis maubos" unless the tool confirms specific dates are filling up.
3. Pricing: State ₱{os.environ.get("RATE_WEEKDAY", 1500)} (weekday) or ₱{os.environ.get("RATE_WEEKEND", 1800)} (weekend) confidently. Never invent discounts.
"""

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
