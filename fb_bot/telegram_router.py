#!/usr/bin/env python3
import sys
import json
import csv
import os
from datetime import datetime
from pathlib import Path
import pytz

manila_tz = pytz.timezone('Asia/Manila')
from nl_parser import parse_booking
from google_calendar_utils import check_availability, add_booking, list_bookings, get_philippine_holidays

# --- Fallback CSV Logic for Google Calendar Errors ---
def csv_check_availability(start_time, end_time):
    import csv
    from datetime import datetime as dt
    if not CSV_FILE.exists():
        return True
    with open(CSV_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            b_start = dt.strptime(row['start_time'], '%Y-%m-%d')
            b_end = dt.strptime(row['end_time'], '%Y-%m-%d')
            s = dt.strptime(start_time, '%Y-%m-%d')
            e = dt.strptime(end_time, '%Y-%m-%d')
            # Overlap check
            if s < b_end and e > b_start:
                return False
    return True

def csv_add_booking(booking_info):
    import csv
    file_exists = CSV_FILE.exists()
    with open(CSV_FILE, 'a', newline='', encoding='utf-8') as f:
        headers = ['guest_name', 'start_time', 'end_time', 'vehicle', 'amount', 'visitors', 'dp']
        writer = csv.DictWriter(f, fieldnames=headers)
        if not file_exists:
            writer.writeheader()
        writer.writerow(booking_info)

# --- Wrapper functions to make Google Calendar primary ---
def check_availability_with_fallback(start_time, end_time):
    try:
        return check_availability(start_time, end_time)
    except Exception as e:
        print(f"[Fallback] Google Calendar check failed: {e}. Using CSV.")
        return csv_check_availability(start_time, end_time)

def add_booking_with_fallback(booking_info):
    try:
        add_booking(**booking_info)
        csv_add_booking(booking_info)
        return True
    except Exception as e:
        print(f"[Fallback] Google Calendar add failed: {e}. Using CSV.")
        csv_add_booking(booking_info)
        return True

from image_utils import fill_receipt, fill_authorization

BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR.parent / "bookings.csv"

# 2026 Philippine Holidays for Dynamic Pricing
PH_HOLIDAYS_2026 = {
    "2026-01-01", # New Year's Day
    "2026-02-17", # Chinese New Year
    "2026-02-25", # EDSA Anniversary
    "2026-03-20", # Eid'l Fitr (Tentative)
    "2026-04-02", # Maundy Thursday
    "2026-04-03", # Good Friday
    "2026-04-04", # Black Saturday
    "2026-04-09", # Araw ng Kagitingan
    "2026-05-01", # Labor Day
    "2026-05-27", # Eid'l Adha (Tentative)
    "2026-05-28", # Eid'l Adha (Tentative)
    "2026-06-12", # Independence Day
    "2026-08-21", # Ninoy Aquino Day
    "2026-08-31", # National Heroes Day
    "2026-11-01", # All Saints' Day
    "2026-11-02", # All Souls' Day
    "2026-11-30", # Bonifacio Day
    "2026-12-08", # Feast of Immaculate Conception
    "2026-12-25", # Christmas Day
    "2026-12-30", # Rizal Day
    "2026-12-31", # Last Day of Year
}

def is_peak_season(date_obj):
    """Peak season: Dec, Jan, April 1-20, May."""
    m = date_obj.month
    d = date_obj.day
    if m in [1, 12]: return True # Jan, Dec
    if m == 4 and 1 <= d <= 20: return True # April 1-20
    if m == 5: return True # May
    return False

def calculate_price(checkin_str, checkout_str):
    """ Calculates price based on dates.
    Normal: 1500 (weekday), 1800 (weekend/holiday)
    Matches website CKBookingModal.tsx logic.
    """
    try:
        start_date = datetime.strptime(checkin_str, "%Y-%m-%d")
        end_date = datetime.strptime(checkout_str, "%Y-%m-%d")
        
        # Merge live holidays with hardcoded ones
        live_holidays = get_philippine_holidays(checkin_str, checkout_str)
        all_holidays = PH_HOLIDAYS_2026.union(live_holidays)
        
        total = 0
        from datetime import timedelta
        
        current = start_date
        while current < end_date:
            date_str = current.strftime("%Y-%m-%d")
            is_weekend = current.weekday() in [4, 5, 6] # Fri, Sat, Sun
            is_holiday = date_str in all_holidays
            peak = is_peak_season(current)
            
            # Pricing: 1800 for Peak, Weekend, or Holiday. 1500 otherwise.
            if peak or is_weekend or is_holiday:
                total += 1800
            else:
                total += 1500
            current += timedelta(days=1)
        return total
    except Exception as e:
        print(f"DEBUG: Error calculating price: {e}")
        return 0

def log_booking_local(data):
    """Logs booking details to CSV and TXT files."""
    timestamp = datetime.now(manila_tz).strftime("%Y-%m-%d %H:%M:%S")
    
    # 1. Log to CSV (Excel compatible)
    file_exists = os.path.isfile(CSV_FILE)
    headers = ["Timestamp", "Guest", "Check-in", "Check-out", "Amount", "Vehicle", "Visitors", "Downpayment", "Status"]
    
    try:
        with open(CSV_FILE, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            if not file_exists:
                writer.writeheader()
            writer.writerow({
                "Timestamp": timestamp,
                "Guest": data.get("guest"),
                "Check-in": data.get("checkin"),
                "Check-out": data.get("checkout"),
                "Amount": data.get("amount"),
                "Vehicle": data.get("vehicle"),
                "Visitors": data.get("visitors"),
                "Downpayment": data.get("dp"),
                "Status": data.get("status", "Confirmed")
            })
    except Exception as e:
        print(f"DEBUG: Error writing to CSV: {e}")

def main():
    if len(sys.argv) < 2:
        print("Usage: telegram_router.py <command_text>")
        sys.exit(1)
    
    command_text = sys.argv[1]
    print(f"DEBUG: Processing command: {command_text}")
    
    # 1. Parse using AI
    booking_data = parse_booking(command_text)
    
    if "error" in booking_data:
        print(f"❌ Error during parsing: {booking_data['error']}")
        sys.exit(1)
    
    intent = booking_data.get("intent", "book")
    checkin = booking_data.get("checkin")
    checkout = booking_data.get("checkout")

    # Handle CHECK intent
    if intent == "check":
        if not checkin:
            checkin = "today"
        if not checkout:
            checkout = "next week"
        
        print(f"🔍 Fetching bookings from {checkin} to {checkout}...")
        summary = list_bookings(checkin, checkout)
        print(f"\n{summary}")
        return

    # Handle CANCEL intent
    if intent == "cancel":
        guest = booking_data.get("guest")
        if not all([guest, checkin]):
             print(f"❌ Error: Missing Guest or Check-in date for cancellation.")
             sys.exit(1)
        
        print(f"🗑️ Attempting to cancel booking for {guest} on {checkin}...")
        from google_calendar_utils import delete_booking
        success = delete_booking(guest, checkin, checkout or checkin)
        
        if success:
             # Update CSV
             try:
                 temp_rows = []
                 found = False
                 with open(CSV_FILE, mode='r', encoding='utf-8') as f:
                     reader = csv.DictReader(f)
                     headers = [h.strip() if h else h for h in reader.fieldnames]
                     for row in reader:
                         # Safely clean up keys and values, ignoring extra columns (lists)
                         r_guest = str(row.get("Guest") or "").strip()
                         r_checkin = str(row.get("Check-in") or "").strip()
                         
                         if r_guest.lower() == guest.lower() and r_checkin == checkin:
                             row["Status"] = "CANCELLED"
                             found = True
                         temp_rows.append(row)
                 
                 if found:
                     with open(CSV_FILE, mode='w', newline='', encoding='utf-8') as f:
                         writer = csv.DictWriter(f, fieldnames=headers)
                         writer.writeheader()
                         writer.writerows(temp_rows)
                     print(f"✅ Booking cancelled in CSV and Google Calendar!")
                 else:
                     print(f"⚠️ Calendar event deleted, but couldn't find exact match in CSV.")
             except Exception as e:
                 print(f"DEBUG: Error updating CSV during cancel: {e}")
        else:
             print(f"❌ Could not find or delete booking on Google Calendar.")
        return

    # Handle REPORT intent
    if intent == "report":
        if not checkin:
            print(f"❌ Error: Please specify a month for the report (e.g., 'pa report March')")
            return
            
        target_month = datetime.strptime(checkin, "%Y-%m-%d").strftime("%Y-%m")
        print(f"📊 Generating financial report for {datetime.strptime(checkin, '%Y-%m-%d').strftime('%B %Y')}...")
        
        try:
            total_revenue = 0
            booking_count = 0
            cancelled_count = 0
            
            if not os.path.exists(CSV_FILE):
                print("No data found to generate report.")
                return

            with open(CSV_FILE, mode='r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Clean up keys and values safely, handling possible list values from extra columns
                    cleaned_row = {}
                    for k, v in row.items():
                        if k is None: continue # Skip extra columns
                        cleaned_k = k.strip() if isinstance(k, str) else k
                        cleaned_v = v.strip() if isinstance(v, str) else v
                        cleaned_row[cleaned_k] = cleaned_v
                    
                    row_checkin = cleaned_row.get("Check-in", "")
                    if row_checkin.startswith(target_month):
                        status = cleaned_row.get("Status", "Confirmed")
                        if status == "CANCELLED":
                            cancelled_count += 1
                        else:
                            try:
                                amt = int(cleaned_row.get("Amount", 0))
                                total_revenue += amt
                                booking_count += 1
                            except:
                                pass
                                
            print(f"\n--- 📈 {datetime.strptime(checkin, '%Y-%m-%d').strftime('%B %Y')} Summary ---")
            print(f"✅ Confirmed Bookings: {booking_count}")
            print(f"❌ Cancelled Bookings: {cancelled_count}")
            print(f"💰 Total Revenue: ₱{total_revenue:,}")
            if booking_count > 0:
                print(f"Average Revenue/Booking: ₱{int(total_revenue/booking_count):,}")
            print("-" * 30)
            
        except Exception as e:
            print(f"DEBUG: Error generating report: {e}")
        return

    # Handle BOOK intent
    guest = booking_data.get("guest")
    amount = booking_data.get("amount")
    vehicle = booking_data.get("vehicle", "Not provided")
    visitors = booking_data.get("visitors", "")
    dp = booking_data.get("dp", "")

    # Auto-calculate price if not provided
    if not amount and checkin and checkout:
        calculated = calculate_price(checkin, checkout)
        if calculated > 0:
            amount = str(calculated)
            booking_data["amount"] = amount
            print(f"💰 Auto-calculated price: {amount} (including holiday/weekend premiums)")

    if not all([guest, checkin, checkout]):
        print(f"❌ Error: Missing critical details (Guest: {guest}, Check-in: {checkin}, Check-out: {checkout})")
        sys.exit(1)

    # 3. Check Calendar Availability
    print(f"📅 Checking calendar for {checkin} to {checkout}...")
    is_available = check_availability_with_fallback(checkin, checkout)
    
    if not is_available:
        print(f"❌ Error: Those dates are already BOOKED on the calendar. Please check other dates.")
        return
    
    # 4. Log Locally & Generate Images (Always if parsing is successful)
    print(f"💾 Recording booking locally...")
    log_booking_local(booking_data)
    
    print(f"🎨 Generating receipt and authorization...")
    fill_receipt(booking_data)
    fill_authorization(booking_data)

    # 5. Add to Google Calendar
    print(f"📝 Syncing to Google Calendar...")
    success = add_booking_with_fallback(dict(
    guest_name=guest,
    start_time=checkin,
    end_time=checkout,
    vehicle=vehicle,
    amount=amount,
    visitors=visitors,
    dp=dp
))
    
    if success:
        print(f"✅ Booking confirmed and synced to Google Calendar!")
    else:
        print(f"⚠️ Warning: Failed to sync to Google Calendar, but local records and images are ready.")

    # 5. Final Output for Bot
    print("\n--- Summary ---")
    print(f"Guest: {guest}")
    if visitors: print(f"Visitors: {visitors}")
    
    try:
        in_dt = datetime.strptime(checkin, '%Y-%m-%d')
        out_dt = datetime.strptime(checkout, '%Y-%m-%d')
        formatted_dates = f"{in_dt.strftime('%B %d, %Y')} to {out_dt.strftime('%B %d, %Y')}"
    except:
        formatted_dates = f"{checkin} to {checkout}"
        
    print(f"Dates: {formatted_dates}")
    print(f"Vehicle: {vehicle}")
    print(f"Total Amount: {amount}")
    if dp: print(f"Downpayment: {dp}")

if __name__ == "__main__":
    main()
