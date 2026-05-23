#!/usr/bin/env python3
import sys
import json
import csv
import os
from datetime import datetime, timedelta
from pathlib import Path
import pytz
import availability_timeline
import db
import booking_conflicts

manila_tz = pytz.timezone('Asia/Manila')
from nl_parser import parse_booking
from google_calendar_utils import add_booking, list_bookings, get_philippine_holidays, calculate_rate, get_raw_bookings

# --- Fallback CSV Logic for Google Calendar Errors ---
def _csv_row_date_range(row):
    start_raw = (row.get("start_time") or row.get("Check-in") or "").strip()
    end_raw = (row.get("end_time") or row.get("Check-out") or "").strip()
    if not start_raw or not end_raw:
        return None, None
    return start_raw, end_raw


def _csv_row_status(row):
    return (row.get("Status") or row.get("status") or "").strip().upper()


def csv_check_availability(start_time, end_time):
    import csv
    from datetime import datetime as dt
    if not CSV_FILE.exists():
        return True
    with open(CSV_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            status = _csv_row_status(row)
            if status in {"CANCELLED", "CANCELLED_FORCEBOOK_OVERRIDE"}:
                continue
            start_raw, end_raw = _csv_row_date_range(row)
            if not start_raw or not end_raw:
                continue
            b_start = dt.strptime(start_raw, '%Y-%m-%d')
            b_end = dt.strptime(end_raw, '%Y-%m-%d')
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
        headers = [
            "Timestamp",
            "Guest",
            "Check-in",
            "Check-out",
            "Status",
        ]
        writer = csv.DictWriter(f, fieldnames=headers)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "Timestamp": datetime.now(manila_tz).strftime("%Y-%m-%d %H:%M:%S"),
            "Guest": booking_info.get("guest_name", ""),
            "Check-in": booking_info.get("start_time", ""),
            "Check-out": booking_info.get("end_time", ""),
            "Status": booking_info.get("status", "Confirmed"),
        })

# --- Occupancy helpers ---
def _load_calendar_events_for_window(start_time, end_time):
    return get_raw_bookings(start_time, end_time)


def _load_override_rows_for_window(start_time, end_time):
    db.init_db()
    conn = db.get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT *
            FROM booking_overrides
            WHERE status = 'FORCEBOOK_OVERRIDE'
              AND checkin < ?
              AND checkout > ?
            ORDER BY checkin ASC, checkout ASC
            """,
            (end_time, start_time),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _load_occupancy_window(checkin, checkout, max_search_days=60):
    window_end = (
        datetime.strptime(checkout, "%Y-%m-%d") + timedelta(days=max_search_days)
    ).strftime("%Y-%m-%d")
    calendar_events = _load_calendar_events_for_window(checkin, window_end)
    overrides = _load_override_rows_for_window(checkin, window_end)
    timeline = availability_timeline.build_occupancy_timeline(calendar_events, overrides)
    return calendar_events, overrides, timeline


def check_availability_with_fallback(start_time, end_time):
    try:
        _, _, timeline = _load_occupancy_window(start_time, end_time, max_search_days=1)
        return not availability_timeline.has_overlap(timeline, start_time, end_time)
    except Exception as e:
        print(f"[Safe default] Occupancy check failed: {e}. Treating dates as blocked.")
        return False

def _maybe_print_gws_auth_reauth_hint(exc: Exception):
    """
    When gws token/auth fails, guide the operator to re-auth.
    Keep this lightweight because router stdout is sent to Telegram.
    """
    msg = str(exc).lower()
    # Typical patterns:
    # - "Authentication failed: Failed to get token..."
    # - "token cache: Permission denied (os error 13)"
    is_token_issue = (
        ("authentication failed" in msg)
        or ("failed to get token" in msg)
        or ("token cache" in msg)
        or ("token" in msg and ("auth" in msg or "permission denied" in msg))
    )
    if not is_token_issue:
        return

    print(
        "⚠️ Google Calendar authentication/token issue detected.\n"
        "Please re-auth by running:\n"
        "  gws auth login\n"
        "Then try the booking again."
    )

def add_booking_with_fallback(booking_info):
    try:
        add_booking(**booking_info)
        csv_add_booking(booking_info)
        return True
    except Exception as e:
        _maybe_print_gws_auth_reauth_hint(e)
        print(f"[Fallback] Google Calendar add failed: {e}. Using CSV.")
        csv_add_booking(booking_info)
        return True

from image_utils import fill_receipt, fill_authorization

BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR.parent / "bookings.csv"
ROUTER_JSON_PREFIX = "__CK_ROUTER_JSON__="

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
        rate_info = calculate_rate(checkin_str, checkout_str)
        if isinstance(rate_info, dict) and "total_amount" in rate_info:
            return rate_info["total_amount"]
        return 0
    except Exception as e:
        print(f"DEBUG: Error calculating price: {e}")
        return 0


def normalize_booking_intent(booking_data):
    """
    Treat date-only 'booking' requests as availability checks.
    This avoids hard errors for inputs like 'booking april 3 to april 6'
    where the user is really asking if dates are free, not submitting a
    complete booking record yet.
    """
    intent = booking_data.get("intent", "book")
    guest = (booking_data.get("guest") or "").strip()
    checkin = booking_data.get("checkin")
    checkout = booking_data.get("checkout")
    amount = booking_data.get("amount")
    vehicle = booking_data.get("vehicle")
    visitors = (booking_data.get("visitors") or "").strip()
    dp = booking_data.get("dp")

    if (
        intent == "book"
        and not guest
        and checkin
        and checkout
        and not amount
        and not vehicle
        and not visitors
        and not dp
    ):
        booking_data["intent"] = "check"
    return booking_data


def normalize_booking_fields(booking_data):
    """Normalize optional fields so downstream image/calendar code gets stable types."""
    normalized = dict(booking_data)
    normalized["vehicle"] = (normalized.get("vehicle") or "Not provided").strip()
    normalized["visitors"] = (normalized.get("visitors") or "").strip()
    normalized["dp"] = normalized.get("dp") or 0
    normalized["fb_name"] = (normalized.get("fb_name") or "").strip()
    normalized["fb_id"] = str(normalized.get("fb_id") or "").strip()
    return normalized


def load_source_context_from_env():
    raw = os.environ.get("CK_FB_CONTEXT_JSON", "").strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print("DEBUG: Invalid CK_FB_CONTEXT_JSON payload ignored.")
        return {}
    return {
        "fb_name": (payload.get("fb_name") or "").strip(),
        "fb_id": str(payload.get("fb_id") or "").strip(),
    }


def attach_source_context(booking_data, source_context):
    enriched = dict(booking_data)
    if source_context.get("fb_name"):
        enriched["fb_name"] = source_context["fb_name"]
    if source_context.get("fb_id"):
        enriched["fb_id"] = source_context["fb_id"]
    return enriched


def build_conflict_result(parsed_booking, next_available, blocker_label=""):
    lines = ["❌ Requested dates are already booked."]
    if blocker_label:
        lines.append(f"Blocked by: {blocker_label}")
    if next_available:
        lines.append(
            f"Next available: {next_available['checkin']} to {next_available['checkout']}"
        )
    if parsed_booking.get("guest"):
        lines.append(f"Guest: {parsed_booking['guest']}")
    if parsed_booking.get("fb_name"):
        fb_line = f"Facebook: {parsed_booking['fb_name']}"
        if parsed_booking.get("fb_id"):
            fb_line += f" (ID: {parsed_booking['fb_id']})"
        lines.append(fb_line)
    if parsed_booking.get("vehicle") and parsed_booking.get("vehicle") != "Not provided":
        lines.append(f"Vehicle: {parsed_booking['vehicle']}")
    lines.append(
        "Reply with /forcebook on this message to record a local double-booking override (no Google Calendar sync)."
    )
    owner_message = "\n".join(lines)
    return {
        "status": "conflict",
        "owner_message": owner_message,
        "parsed_booking": parsed_booking,
        "next_available": next_available,
    }


def emit_router_result(payload, exit_code=0):
    message = payload.get("owner_message") or payload.get("message") or ""
    if message:
        print(message)
    if os.environ.get("CK_ROUTER_MACHINE_READABLE", "").strip() in ("1", "true", "yes"):
        print(f"{ROUTER_JSON_PREFIX}{json.dumps(payload, ensure_ascii=True, sort_keys=True)}")
    return exit_code


def find_next_available_range(checkin, checkout, max_search_days=60):
    try:
        calendar_events, overrides, _ = _load_occupancy_window(checkin, checkout, max_search_days=max_search_days)
    except Exception:
        return None
    return availability_timeline.find_next_available_range(
        calendar_events,
        overrides,
        checkin,
        checkout,
        max_search_days=max_search_days,
    )

def log_booking_local(data):
    """Logs booking details to CSV and TXT files."""
    timestamp = datetime.now(manila_tz).strftime("%Y-%m-%d %H:%M:%S")
    
    # 1. Log to CSV (Excel compatible)
    file_exists = os.path.isfile(CSV_FILE)
    headers = [
        "Timestamp",
        "Guest",
        "FB Name",
        "FB ID",
        "Check-in",
        "Check-out",
        "Amount",
        "Vehicle",
        "Visitors",
        "Downpayment",
        "Status",
    ]
    
    try:
        with open(CSV_FILE, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            if not file_exists:
                writer.writeheader()
            writer.writerow({
                "Timestamp": timestamp,
                "Guest": data.get("guest"),
                "FB Name": data.get("fb_name", ""),
                "FB ID": data.get("fb_id", ""),
                "Check-in": data.get("checkin"),
                "Check-out": data.get("checkout"),
                "Amount": data.get("amount"),
                "Vehicle": data.get("vehicle"),
                "Visitors": data.get("visitors"),
                "Downpayment": data.get("dp"),
                "Status": data.get("status", "Confirmed")
            })
        return True
    except Exception as e:
        print(f"DEBUG: Error writing to CSV: {e}")
        return False


def _insert_booking_override_row(conn, booking_data, source_conflict_chat_id=None, source_conflict_message_id=None):
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO booking_overrides (
            guest,
            checkin,
            checkout,
            fb_name,
            fb_id,
            vehicle,
            visitors,
            amount,
            dp,
            status,
            source_conflict_chat_id,
            source_conflict_message_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'FORCEBOOK_OVERRIDE', ?, ?)
        """,
        (
            booking_data.get("guest", ""),
            booking_data.get("checkin", ""),
            booking_data.get("checkout", ""),
            booking_data.get("fb_name", ""),
            booking_data.get("fb_id", ""),
            booking_data.get("vehicle", ""),
            booking_data.get("visitors", ""),
            str(booking_data.get("amount", "")),
            str(booking_data.get("dp", "")),
            source_conflict_chat_id,
            source_conflict_message_id,
        ),
    )


def _generate_forcebook_assets(booking_data):
    warnings = []
    try:
        fill_receipt(booking_data)
    except Exception as e:
        warnings.append(f"Receipt error: {e}")
    try:
        fill_authorization(booking_data)
    except Exception as e:
        warnings.append(f"Authorization error: {e}")
    return warnings


def record_forcebook_override(booking_data):
    booking_data = normalize_booking_fields(booking_data)
    missing = [
        field
        for field in ("guest", "checkin", "checkout")
        if not str(booking_data.get(field) or "").strip()
    ]
    if missing:
        return {
            "status": "error",
            "message": f"Missing critical booking fields for forcebook: {', '.join(missing)}",
        }

    message_lines = [
        "⚠️ Forcebook override recorded.",
        "Status: local double-booking override",
        "Google Calendar: skipped",
    ]
    if booking_data.get("fb_name"):
        fb_line = f"Facebook: {booking_data['fb_name']}"
        if booking_data.get("fb_id"):
            fb_line += f" (ID: {booking_data['fb_id']})"
        message_lines.append(fb_line)
    db.init_db()
    conn = db.get_db_connection()
    try:
        _insert_booking_override_row(conn, booking_data)
        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.close()
        return {
            "status": "error",
            "message": f"Local booking failed before images could be generated: {e}",
        }
    finally:
        if conn:
            conn.close()

    warnings = _generate_forcebook_assets(booking_data)
    if not warnings:
        message_lines.append("Receipt and authorization: generated")
        return {
            "status": "forcebook_confirmed",
            "calendar_sync": "skipped",
            "local_status": "FORCEBOOK_OVERRIDE",
            "message": "\n".join(message_lines),
        }

    message_lines.append("Local booking recorded, but image generation failed.")
    message_lines.extend(warnings)
    return {
        "status": "forcebook_confirmed",
        "calendar_sync": "skipped",
        "local_status": "FORCEBOOK_OVERRIDE",
        "message": "\n".join(message_lines),
    }


def forcebook_pending_conflict(chat_id, bot_message_id, ttl_minutes=15):
    db.init_db()
    conn = db.get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute(
            """
            SELECT rowid AS id, chat_id, bot_message_id, payload, created_at, resolved
            FROM pending_conflicts
            WHERE chat_id = ? AND bot_message_id = ?
            LIMIT 1
            """,
            (chat_id, bot_message_id),
        )
        row = cursor.fetchone()
        conflict = booking_conflicts._row_to_dict(row, ttl_minutes=ttl_minutes) if row else None
        if not conflict:
            conn.rollback()
            return {"status": "error", "message": "No pending conflict was found for that reply target."}
        if conflict["status"] == booking_conflicts.EXPIRED:
            conn.rollback()
            return {"status": "expired", "message": "That pending conflict already expired. Submit a fresh booking request."}
        if conflict["status"] == booking_conflicts.FORCEBOOK_CONFIRMED:
            conn.rollback()
            return {"status": "already_forcebooked", "message": "This conflict was already forcebooked earlier."}

        booking_data = normalize_booking_fields(conflict["parsed_booking"])
        _insert_booking_override_row(
            conn,
            booking_data,
            source_conflict_chat_id=chat_id,
            source_conflict_message_id=bot_message_id,
        )
        cursor.execute(
            """
            UPDATE pending_conflicts
            SET resolved = 1
            WHERE rowid = ? AND resolved = 0
            """,
            (conflict["id"],),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("pending conflict claim lost")
        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.close()
        return {"status": "error", "message": f"Could not complete /forcebook: {e}"}
    finally:
        if conn:
            conn.close()

    warnings = _generate_forcebook_assets(booking_data)
    message_lines = [
        "⚠️ Forcebook override recorded.",
        "Status: local double-booking override",
        "Google Calendar: skipped",
    ]
    if warnings:
        message_lines.append("Warning: image generation had issues after the override was saved.")
        message_lines.extend(warnings)
    else:
        message_lines.append("Receipt and authorization: generated")
    return {
        "status": "forcebook_confirmed",
        "calendar_sync": "skipped",
        "local_status": "FORCEBOOK_OVERRIDE",
        "booking_data": booking_data,
        "message": "\n".join(message_lines),
    }


def void_forcebook_override(booking_data, source_conflict_chat_id=None, source_conflict_message_id=None):
    guest = (booking_data.get("guest") or "").strip()
    checkin = (booking_data.get("checkin") or "").strip()
    if not guest or not checkin:
        return {
            "status": "error",
            "message": "No matching local forcebook override found to void.",
        }

    db.init_db()
    conn = db.get_db_connection()
    try:
        cursor = conn.cursor()
        if source_conflict_chat_id is not None and source_conflict_message_id is not None:
            cursor.execute(
                """
                UPDATE booking_overrides
                SET status = 'CANCELLED_FORCEBOOK_OVERRIDE',
                    cancelled_at = CURRENT_TIMESTAMP
                WHERE source_conflict_chat_id = ?
                  AND source_conflict_message_id = ?
                  AND status = 'FORCEBOOK_OVERRIDE'
                """,
                (source_conflict_chat_id, source_conflict_message_id),
            )
        else:
            cursor.execute(
                """
                UPDATE booking_overrides
                SET status = 'CANCELLED_FORCEBOOK_OVERRIDE',
                    cancelled_at = CURRENT_TIMESTAMP
                WHERE lower(guest) = lower(?)
                  AND checkin = ?
                  AND status = 'FORCEBOOK_OVERRIDE'
                """,
                (guest, checkin),
            )
        affected = cursor.rowcount
        conn.commit()
    finally:
        conn.close()

    if not affected:
        return {
            "status": "error",
            "message": "No matching local forcebook override found to void.",
        }
    return {
        "status": "voided",
        "local_status": "CANCELLED_FORCEBOOK_OVERRIDE",
        "calendar_sync": "not_applicable",
        "message": (
            "Local forcebook override cancelled. Google Calendar was never updated, "
            "so no calendar cancellation was needed."
        ),
    }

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
    
    booking_data = attach_source_context(booking_data, load_source_context_from_env())
    booking_data = normalize_booking_intent(booking_data)
    booking_data = normalize_booking_fields(booking_data)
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
    print(f"📅 Checking occupancy for {checkin} to {checkout}...")
    blocker_label = ""
    try:
        calendar_events, overrides, timeline = _load_occupancy_window(checkin, checkout)
        is_available = not availability_timeline.has_overlap(timeline, checkin, checkout)
        blocker_label = availability_timeline.blocker_summary(timeline, checkin, checkout)
    except Exception as e:
        print(f"DEBUG: Occupancy check failed: {e}")
        is_available = False
    
    if not is_available:
        conflict = build_conflict_result(
            booking_data,
            find_next_available_range(checkin, checkout),
            blocker_label=blocker_label,
        )
        sys.exit(emit_router_result(conflict, exit_code=2))
    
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
    if booking_data.get("fb_name"):
        fb_line = f"Facebook: {booking_data['fb_name']}"
        if booking_data.get("fb_id"):
            fb_line += f" (ID: {booking_data['fb_id']})"
        print(fb_line)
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
