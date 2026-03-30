import os
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_paths import get_db_path


class DbPathsTest(unittest.TestCase):
    def test_default_db_path_points_to_repo_root_db(self):
        original = os.environ.get("CKBOOKING_DB_PATH")
        os.environ.pop("CKBOOKING_DB_PATH", None)
        try:
            self.assertEqual(str(get_db_path()), "/home/andre/CKBOOKING/ck_booking.db")
        finally:
            if original is not None:
                os.environ["CKBOOKING_DB_PATH"] = original

    def test_override_db_path_uses_single_env_name(self):
        original = os.environ.get("CKBOOKING_DB_PATH")
        os.environ["CKBOOKING_DB_PATH"] = "/tmp/custom-booking.db"
        try:
            self.assertEqual(str(get_db_path()), "/tmp/custom-booking.db")
        finally:
            if original is None:
                os.environ.pop("CKBOOKING_DB_PATH", None)
            else:
                os.environ["CKBOOKING_DB_PATH"] = original

    def test_scoped_db_callers_no_longer_use_inconsistent_literals(self):
        repo_root = Path(__file__).resolve().parents[1]
        targets = [
            repo_root / "fb_bot" / "db.py",
            repo_root / "fb_bot" / "generate_faq.py",
            repo_root / "inspect_db.py",
            repo_root / "db_tool.py",
        ]

        for path in targets:
            text = path.read_text(encoding="utf-8")
            self.assertIn("get_db_path", text, path.name)
            self.assertNotIn("/home/andre/CKBOOKING/fb_bot/ck_booking.db", text, path.name)
            self.assertNotIn("sqlite3.connect('ck_booking.db')", text, path.name)


if __name__ == "__main__":
    unittest.main()
