import csv
import os
import sys
from datetime import datetime

import availability_timeline
from google_calendar_utils import list_bookings


def handle_check_intent(checkin, checkout):
    if not checkin:
        checkin = "today"
    if not checkout:
        checkout = "next week"

    print(f"🔍 Fetching bookings from {checkin} to {checkout}...")
    summary = list_bookings(checkin, checkout)
    print(f"\n{summary}")


def handle_cancel_intent(booking_data, checkin, checkout, dry_run, csv_file):
    guest = booking_data.get("guest")
    if dry_run:
        print(f"🧪 DRY-RUN: would cancel booking for {guest} on {checkin} to {checkout or checkin} (no changes made).")
        return
    if not all([guest, checkin]):
        print("❌ Error: Missing Guest or Check-in date for cancellation.")
        sys.exit(1)

    print(f"🗑️ Attempting to cancel booking for {guest} on {checkin}...")
    from google_calendar_utils import delete_booking
    success = delete_booking(guest, checkin, checkout or checkin)

    if success:
        try:
            temp_rows = []
            found = False
            with open(csv_file, mode='r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                headers = [h.strip() if h else h for h in reader.fieldnames]
                for row in reader:
                    r_guest = str(row.get("Guest") or "").strip()
                    r_checkin = str(row.get("Check-in") or "").strip()

                    if r_guest.lower() == guest.lower() and r_checkin == checkin:
                        row["Status"] = "CANCELLED"
                        found = True
                    temp_rows.append(row)

            if found:
                with open(csv_file, mode='w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=headers)
                    writer.writeheader()
                    writer.writerows(temp_rows)
                print("✅ Booking cancelled in CSV and Google Calendar!")
            else:
                print("⚠️ Calendar event deleted, but couldn't find exact match in CSV.")
        except Exception as e:
            print(f"DEBUG: Error updating CSV during cancel: {e}")
    else:
        print("❌ Could not find or delete booking on Google Calendar.")


def handle_report_intent(checkin, csv_file):
    if not checkin:
        print("❌ Error: Please specify a month for the report (e.g., 'pa report March')")
        return

    target_month = datetime.strptime(checkin, "%Y-%m-%d").strftime("%Y-%m")
    print(f"📊 Generating financial report for {datetime.strptime(checkin, '%Y-%m-%d').strftime('%B %Y')}...")

    try:
        total_revenue = 0
        booking_count = 0
        cancelled_count = 0

        if not os.path.exists(csv_file):
            print("No data found to generate report.")
            return

        with open(csv_file, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                cleaned_row = {}
                for k, v in row.items():
                    if k is None:
                        continue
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
                        except Exception:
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


def print_booking_summary(booking_data, guest, checkin, checkout, vehicle, amount, visitors, dp):
    print("\n--- Summary ---")
    print(f"Guest: {guest}")
    if booking_data.get("fb_name"):
        fb_line = f"Facebook: {booking_data['fb_name']}"
        if booking_data.get("fb_id"):
            fb_line += f" (ID: {booking_data['fb_id']})"
        print(fb_line)
    if visitors:
        print(f"Visitors: {visitors}")

    try:
        in_dt = datetime.strptime(checkin, '%Y-%m-%d')
        out_dt = datetime.strptime(checkout, '%Y-%m-%d')
        formatted_dates = f"{in_dt.strftime('%B %d, %Y')} to {out_dt.strftime('%B %d, %Y')}"
    except Exception:
        formatted_dates = f"{checkin} to {checkout}"

    print(f"Dates: {formatted_dates}")
    print(f"Vehicle: {vehicle}")
    print(f"Total Amount: {amount}")
    if dp:
        print(f"Downpayment: {dp}")


def handle_book_intent(
    booking_data,
    checkin,
    checkout,
    dry_run,
    *,
    calculate_price_fn,
    load_occupancy_window_fn,
    build_conflict_result_fn,
    find_next_available_range_fn,
    emit_router_result_fn,
    log_booking_local_fn,
    fill_receipt_fn,
    fill_authorization_fn,
    add_booking_with_fallback_fn,
):
    guest = booking_data.get("guest")
    amount = booking_data.get("amount")
    vehicle = booking_data.get("vehicle", "Not provided")
    visitors = booking_data.get("visitors", "")
    dp = booking_data.get("dp", "")

    if not amount and checkin and checkout:
        calculated = calculate_price_fn(checkin, checkout)
        if calculated > 0:
            amount = str(calculated)
            booking_data["amount"] = amount
            print(f"💰 Auto-calculated price: {amount} (including holiday/weekend premiums)")

    if not all([guest, checkin, checkout]):
        print(f"❌ Error: Missing critical details (Guest: {guest}, Check-in: {checkin}, Check-out: {checkout})")
        sys.exit(1)

    print(f"📅 Checking occupancy for {checkin} to {checkout}...")
    blocker_label = ""
    try:
        _, _, timeline = load_occupancy_window_fn(checkin, checkout)
        is_available = not availability_timeline.has_overlap(timeline, checkin, checkout)
        blocker_label = availability_timeline.blocker_summary(timeline, checkin, checkout)
    except Exception as e:
        print(f"DEBUG: Occupancy check failed: {e}")
        is_available = False

    if not is_available:
        conflict = build_conflict_result_fn(
            booking_data,
            find_next_available_range_fn(checkin, checkout),
            blocker_label=blocker_label,
        )
        sys.exit(emit_router_result_fn(conflict, exit_code=2))

    if dry_run:
        print("🧪 DRY-RUN: booking is available and would be recorded/synced (no changes made).")
        print_booking_summary(booking_data, guest, checkin, checkout, vehicle, amount, visitors, dp)
        return

    print("💾 Recording booking locally...")
    log_booking_local_fn(booking_data)

    print("🎨 Generating receipt and authorization...")
    fill_receipt_fn(booking_data)
    fill_authorization_fn(booking_data)

    print("📝 Syncing to Google Calendar...")
    success = add_booking_with_fallback_fn(dict(
        guest_name=guest,
        start_time=checkin,
        end_time=checkout,
        vehicle=vehicle,
        amount=amount,
        visitors=visitors,
        dp=dp,
    ))

    if success:
        print("✅ Booking confirmed and synced to Google Calendar!")
    else:
        print("⚠️ Warning: Failed to sync to Google Calendar, but local records and images are ready.")

    print_booking_summary(booking_data, guest, checkin, checkout, vehicle, amount, visitors, dp)
