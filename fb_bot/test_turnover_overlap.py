import unittest
import availability_timeline as at


class TestTurnoverOverlap(unittest.TestCase):
    def test_back_to_back_turnover_is_available(self):
        timeline = [
            {
                "source": "calendar",
                "status": "confirmed",
                "checkin": "2026-04-11",
                "checkout": "2026-04-13",
            }
        ]
        self.assertFalse(at.has_overlap(timeline, "2026-04-13", "2026-04-14"))

    def test_true_overlap_still_blocked(self):
        timeline = [
            {
                "source": "calendar",
                "status": "confirmed",
                "checkin": "2026-04-11",
                "checkout": "2026-04-13",
            }
        ]
        self.assertTrue(at.has_overlap(timeline, "2026-04-12", "2026-04-13"))

    def test_next_available_respects_turnover_gap(self):
        calendar_events = [
            {
                "status": "confirmed",
                "start": {"date": "2026-04-11"},
                "end": {"date": "2026-04-13"},
            }
        ]
        result = at.find_next_available_range(
            calendar_events,
            [],
            "2026-04-12",
            "2026-04-13",
            max_search_days=5,
        )
        self.assertEqual(result, {"checkin": "2026-04-13", "checkout": "2026-04-14"})


if __name__ == "__main__":
    unittest.main()
