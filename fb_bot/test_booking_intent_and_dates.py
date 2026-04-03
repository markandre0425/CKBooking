import unittest
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fb_webhook
import telegram_router


class BookingIntentAndDatesTest(unittest.TestCase):
    def test_extract_dates_handles_to_range_with_explicit_year(self):
        self.assertEqual(
            fb_webhook._extract_dates("available april 3 to april 6 2026"),
            ("2026-04-03", "2026-04-06"),
        )

    def test_date_only_booking_query_is_treated_as_check(self):
        booking_data = {
            "intent": "book",
            "guest": "",
            "checkin": "2026-04-03",
            "checkout": "2026-04-06",
            "amount": None,
            "vehicle": None,
            "visitors": "",
            "dp": None,
        }

        normalized = telegram_router.normalize_booking_intent(booking_data)

        self.assertEqual(normalized["intent"], "check")
        self.assertEqual(normalized["checkin"], "2026-04-03")
        self.assertEqual(normalized["checkout"], "2026-04-06")

    def test_optional_booking_fields_are_normalized_for_receipt_and_calendar(self):
        booking_data = {
            "guest": "Andre",
            "checkin": "2026-04-03",
            "checkout": "2026-04-06",
            "amount": "5400",
            "vehicle": None,
            "visitors": None,
            "dp": None,
        }

        normalized = telegram_router.normalize_booking_fields(booking_data)

        self.assertEqual(normalized["vehicle"], "Not provided")
        self.assertEqual(normalized["visitors"], "")
        self.assertEqual(normalized["dp"], 0)

    def test_csv_check_availability_supports_current_bookings_csv_headers(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_csv = Path(tmpdir) / "bookings.csv"
            temp_csv.write_text(
                "Timestamp,Guest,Check-in,Check-out,Amount,Vehicle,Visitors,Downpayment,Status\n"
                "2026-03-17 04:23:33,Marco,2026-03-16,2026-03-18,,Vios,,,Confirmed\n",
                encoding="utf-8",
            )
            original_csv = telegram_router.CSV_FILE
            try:
                telegram_router.CSV_FILE = temp_csv
                self.assertFalse(telegram_router.csv_check_availability("2026-03-16", "2026-03-17"))
                self.assertTrue(telegram_router.csv_check_availability("2026-03-18", "2026-03-19"))
            finally:
                telegram_router.CSV_FILE = original_csv

    def test_csv_check_availability_ignores_cancelled_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_csv = Path(tmpdir) / "bookings.csv"
            temp_csv.write_text(
                "Timestamp,Guest,Check-in,Check-out,Amount,Vehicle,Visitors,Downpayment,Status\n"
                "2026-03-17 04:23:33,Marco,2026-03-16,2026-03-18,,Vios,,,CANCELLED\n",
                encoding="utf-8",
            )
            original_csv = telegram_router.CSV_FILE
            try:
                telegram_router.CSV_FILE = temp_csv
                self.assertTrue(telegram_router.csv_check_availability("2026-03-16", "2026-03-17"))
            finally:
                telegram_router.CSV_FILE = original_csv


if __name__ == "__main__":
    unittest.main()
