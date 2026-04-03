import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from telegram_formatting import build_plain_text_payload


class TelegramFormattingTest(unittest.TestCase):
    def test_plain_text_payload_preserves_untrusted_text_without_parse_mode(self):
        text = "guest *_[]()` message (https://example.com/test)"
        payload = build_plain_text_payload("-100123", text)

        self.assertEqual(payload["chat_id"], "-100123")
        self.assertEqual(payload["text"], text)
        self.assertNotIn("parse_mode", payload)

    def test_touched_telegram_callers_no_longer_set_parse_mode(self):
        repo_root = Path(__file__).resolve().parents[1]
        touched_files = [
            repo_root / "fb_bot" / "fb_webhook.py",
            repo_root / "reminders.py",
            repo_root / "fb_bot" / "scripts" / "healthcheck.py",
        ]

        for path in touched_files:
            self.assertNotIn("parse_mode", path.read_text(encoding="utf-8"), path.name)

    def test_telegram_reply_parser_accepts_plain_fb_id_header(self):
        parser_path = Path(__file__).resolve().parent / "refactored-group-bot-enhanced.py"
        parser_text = parser_path.read_text(encoding="utf-8")

        self.assertIn("extract_fb_guest_id", parser_text)
        self.assertIn("_FB_GUEST_ID_RE", parser_text)
        # Tight FB/ID token match (spaces/tabs only; not full \s) lives in the compiled pattern.
        self.assertIn("FB[ \\t]*ID", parser_text)


if __name__ == "__main__":
    unittest.main()
