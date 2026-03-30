import unittest
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nl_parser


class NlParserTest(unittest.TestCase):
    def test_parse_booking_accepts_valid_json_even_if_openclaw_exits_nonzero(self):
        stdout = """
[plugins] [lcm] Plugin loaded
{
  "intent": "book",
  "guest": "Kathleen Cadano - Olo-an; Kevin Olo-an",
  "checkin": "2026-03-16",
  "checkout": "2026-03-17",
  "amount": null,
  "vehicle": "Fortuner, Gray Metallic, NDV 5691",
  "visitors": "",
  "dp": null
}
"""
        fake_result = SimpleNamespace(returncode=-6, stdout=stdout, stderr="")

        with patch.object(nl_parser.subprocess, "run", return_value=fake_result):
            parsed = nl_parser.parse_booking(
                "Booking today until tomorrow\n\nKathleen Cadano - Olo-an\nKevin Olo-an\n\nFortuner\nGray Metallic\nNDV 5691"
            )

        self.assertEqual(parsed["intent"], "book")
        self.assertEqual(parsed["checkin"], "2026-03-16")
        self.assertEqual(parsed["checkout"], "2026-03-17")
        self.assertIn("Kathleen", parsed["guest"])


if __name__ == "__main__":
    unittest.main()
