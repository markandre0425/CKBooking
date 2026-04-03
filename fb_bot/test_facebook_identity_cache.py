import sqlite3
import tempfile
import unittest
import importlib
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import db


class FacebookIdentityCacheTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "ck_booking_test.db"
        db.DB_PATH = self.db_path
        self.fb_webhook = None

    def load_fb_webhook(self):
        import os

        os.environ.setdefault("FB_PAGE_ACCESS_TOKEN", "test-fb-token")
        os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-tg-token")
        os.environ.setdefault("OWNER_TELEGRAM_ID", "123")
        os.environ.setdefault("TELEGRAM_GROUP_ID", "123")
        os.environ.setdefault("WEATHER_API_KEY", "test-weather")
        os.environ.setdefault("FB_VERIFY_TOKEN", "test-verify")
        os.environ.setdefault("FB_APP_SECRET", "test-secret")

        module = importlib.import_module("fb_webhook")
        self.fb_webhook = importlib.reload(module)
        return self.fb_webhook

    def test_db_init_creates_booking_override_and_fb_identity_tables(self):
        db.init_db()
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            table_names = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            conn.close()

        self.assertIn("booking_overrides", table_names)
        self.assertIn("fb_user_cache", table_names)
        self.assertIn("fb_owner_aliases", table_names)

    def test_fb_name_resolution_uses_cached_name_when_graph_lookup_fails(self):
        db.init_db()
        db.upsert_fb_user_cache("5772862739507756", "Andre Mark")
        fb_webhook = self.load_fb_webhook()

        with patch.object(fb_webhook.requests, "get", side_effect=RuntimeError("graph down")):
            self.assertEqual(
                fb_webhook.resolve_fb_display_name("5772862739507756"),
                "Andre Mark",
            )

    def test_fb_name_resolution_falls_back_to_owner_alias_then_guest(self):
        db.init_db()
        db.upsert_fb_owner_alias("5772862739507756", "Repeat Guest from March")
        fb_webhook = self.load_fb_webhook()
        failed_response = Mock(status_code=500)

        with patch.object(fb_webhook.requests, "get", return_value=failed_response):
            self.assertEqual(
                fb_webhook.resolve_fb_display_name("5772862739507756"),
                "Repeat Guest from March",
            )
            self.assertEqual(fb_webhook.resolve_fb_display_name("123456"), "Guest")


if __name__ == "__main__":
    unittest.main()
