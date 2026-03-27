import unittest
import os
import sqlite3
from datetime import datetime, timedelta
from holiday_context import get_holiday_context
import db

class TestCalendarSystem(unittest.TestCase):
    def setUp(self):
        # Use a temporary test database
        self.original_db_path = db.DB_PATH
        db.DB_PATH = "/tmp/test_ck_booking.db"
        if os.path.exists(db.DB_PATH):
            os.remove(db.DB_PATH)
        db.init_db()

    def tearDown(self):
        # Clean up test database
        if os.path.exists(db.DB_PATH):
            os.remove(db.DB_PATH)
        db.DB_PATH = self.original_db_path

    def test_holiday_context_inclusivity(self):
        """Verify that holiday context contains NO offensive geographical labels."""
        context = get_holiday_context()
        if context:
            forbidden_terms = ["Manila", "North Luzon", "Northern Luzon", "city dwellers"]
            for term in forbidden_terms:
                self.assertNotIn(term.lower(), context.lower(), f"Forbidden term '{term}' found in holiday context!")
            
            # Ensure it contains the new preferred wording
            self.assertIn("escape the city heat", context.lower())
            print(f"✅ Holiday Context Test Passed: {context}")

    def test_database_persistence(self):
        """Verify that posts can be saved and retrieved correctly."""
        post_id = db.save_post(
            platform="FB",
            content="Test Content",
            media_path=None,
            scheduled_for="2026-04-01T09:00:00",
            status="pending"
        )
        self.assertIsNotNone(post_id)
        
        # Verify retrieval for today
        today_str = "2026-04-01"
        # Mocking datetime for this check
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM posts WHERE scheduled_for LIKE ?", (f"{today_str}%",))
        rows = cursor.fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['content'], "Test Content")
        
        # Test analytics update
        db.update_analytics(post_id, likes=10, comments=5, shares=2, reach=100)
        cursor.execute("SELECT * FROM analytics WHERE post_id = ?", (post_id,))
        row = cursor.fetchone()
        self.assertEqual(row['likes'], 10)
        print("✅ Database Persistence Test Passed")

    def test_top_posts_ranking(self):
        """Verify that top posts are ranked by engagement score correctly."""
        p1 = db.save_post("FB", "Low engagement", None, "2026-04-01T09:00:00", "posted")
        p2 = db.save_post("FB", "High engagement", None, "2026-04-02T09:00:00", "posted")
        
        # (likes + comments*2 + shares*3)
        db.update_analytics(p1, likes=1, comments=0, shares=0, reach=10) # score 1
        db.update_analytics(p2, likes=5, comments=5, shares=2, reach=100) # score 5 + 10 + 6 = 21
        
        top = db.get_top_posts(limit=1)
        self.assertEqual(len(top), 1)
        self.assertEqual(top[0]['content'], "High engagement")
        print("✅ Top Posts Ranking Test Passed")

if __name__ == "__main__":
    unittest.main()
