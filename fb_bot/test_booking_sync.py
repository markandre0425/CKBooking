import csv
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import booking_sync


class BookingSyncTest(unittest.TestCase):
    def test_rebuild_bookings_csv_writes_minimal_rows_from_confirmed_calendar_events(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_csv = Path(tmpdir) / "bookings.csv"
            events = [
                {
                    "summary": "Guest: Mae Anne C. Reyes",
                    "status": "confirmed",
                    "start": {"date": "2026-03-03"},
                    "end": {"date": "2026-03-07"},
                },
                {
                    "summary": "booked unkown",
                    "status": "confirmed",
                    "transparency": "transparent",
                    "start": {"date": "2026-03-10"},
                    "end": {"date": "2026-03-12"},
                },
            ]

            booking_sync.rebuild_bookings_csv(output_csv, events)

            with output_csv.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(
                [row["Guest"] for row in rows],
                ["Guest: Mae Anne C. Reyes", "booked unkown"],
            )
            self.assertEqual(
                set(rows[0].keys()),
                {"Timestamp", "Guest", "Check-in", "Check-out", "Status"},
            )

    def test_rebuild_bookings_csv_is_stable_for_same_calendar_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_csv = Path(tmpdir) / "bookings.csv"
            events = [
                {
                    "summary": "Guest: Mae Anne C. Reyes",
                    "status": "confirmed",
                    "start": {"date": "2026-03-03"},
                    "end": {"date": "2026-03-07"},
                }
            ]

            booking_sync.rebuild_bookings_csv(output_csv, events)
            first = output_csv.read_text(encoding="utf-8")
            booking_sync.rebuild_bookings_csv(output_csv, events)
            second = output_csv.read_text(encoding="utf-8")

            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
