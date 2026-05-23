import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from botpkg import tg_message_handlers


def _load_group_bot_module():
    module_path = Path(__file__).resolve().parent / "refactored-group-bot-enhanced.py"
    spec = importlib.util.spec_from_file_location("refactored_group_bot", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


group_bot = _load_group_bot_module()


class PollingResilienceTest(unittest.TestCase):
    def test_parse_heartbeat_status_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "hb.txt"
            p.write_text("1700000000|polling_start\n", encoding="utf-8")
            status = tg_message_handlers.parse_heartbeat_status(p, now_ts=1700000010, stale_seconds=60)
            self.assertEqual(status["status"], "fresh")
            self.assertEqual(status["age_seconds"], 10)
            self.assertEqual(status["tag"], "polling_start")

    def test_parse_heartbeat_status_stale(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "hb.txt"
            p.write_text("1700000000|polling_network_retry\n", encoding="utf-8")
            status = tg_message_handlers.parse_heartbeat_status(p, now_ts=1700001000, stale_seconds=60)
            self.assertEqual(status["status"], "stale")
            self.assertGreater(status["age_seconds"], 60)

    def test_parse_heartbeat_status_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "hb.txt"
            p.write_text("not-a-timestamp\n", encoding="utf-8")
            status = tg_message_handlers.parse_heartbeat_status(p, now_ts=1700001000, stale_seconds=60)
            self.assertEqual(status["status"], "invalid")

    def test_compute_poll_retry_sleep_caps_backoff(self):
        with patch.object(group_bot.random, "uniform", return_value=0.0):
            backoff, jitter, sleep_s = group_bot.compute_poll_retry_sleep(20)
        self.assertEqual(jitter, 0.0)
        self.assertEqual(backoff, group_bot.POLL_RETRY_MAX_SEC)
        self.assertEqual(sleep_s, group_bot.POLL_RETRY_MAX_SEC)


if __name__ == "__main__":
    unittest.main()
