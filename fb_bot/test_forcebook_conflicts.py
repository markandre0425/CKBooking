import csv
import contextlib
import importlib.util
import os
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import booking_conflicts
import availability_timeline
import db
import telegram_router


def load_group_bot_module():
    module_name = "refactored_group_bot_enhanced_test"
    module_path = Path(__file__).resolve().parent / "refactored-group-bot-enhanced.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    os.environ.setdefault("FB_PAGE_ACCESS_TOKEN", "test-fb-token")
    os.environ.setdefault("OWNER_TELEGRAM_ID", "123")
    os.environ.setdefault("TELEGRAM_GROUP_ID", "-100123")
    spec.loader.exec_module(module)
    module.GROUP_ID = -100123
    module.OWNER_TELEGRAM_ID = 123
    return module


class FakeUser:
    def __init__(self, user_id):
        self.id = user_id


class FakeSentMessage:
    def __init__(self, chat_id, message_id, text):
        self.chat_id = chat_id
        self.message_id = message_id
        self.text = text


class FakeMessage:
    def __init__(self, chat_id, text, message_id=500, reply_to_message=None):
        self.chat_id = chat_id
        self.text = text
        self.message_id = message_id
        self.reply_to_message = reply_to_message
        self.replies = []
        self.photo_captions = []
        self.next_reply_message_id = 777

    async def reply_text(self, text):
        self.replies.append(text)
        return FakeSentMessage(self.chat_id, self.next_reply_message_id, text)

    async def reply_photo(self, photo, caption=None):
        self.photo_captions.append(caption)
        if hasattr(photo, "close"):
            photo.close()
        return FakeSentMessage(self.chat_id, self.next_reply_message_id, caption or "")


class FakeUpdate:
    def __init__(self, message, user_id=123):
        self.message = message
        self.effective_user = FakeUser(user_id)


class ForcebookConflictsTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.group_bot = load_group_bot_module()

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "ck_booking_test.db"
        self.csv_path = Path(self.temp_dir.name) / "bookings.csv"
        db.DB_PATH = self.db_path
        db.init_db()
        telegram_router.CSV_FILE = self.csv_path

    def _fetch_override_rows(self):
        conn = db.get_db_connection()
        try:
            return conn.execute(
                "SELECT * FROM booking_overrides ORDER BY id ASC"
            ).fetchall()
        finally:
            conn.close()

    def test_db_init_creates_pending_conflicts_table_with_unique_reply_target(self):
        conn = db.get_db_connection()
        try:
            table_names = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            indexes = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                ).fetchall()
            }
        finally:
            conn.close()

        self.assertIn("pending_conflicts", table_names)
        self.assertIn("idx_pending_conflicts_chat_message", indexes)

    def test_create_pending_conflict_persists_fb_metadata(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={
                "guest": "Andre",
                "checkin": "2026-04-03",
                "checkout": "2026-04-06",
                "fb_name": "Joy Guest",
                "fb_id": "5772862739507756",
            },
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        loaded = booking_conflicts.get_pending_conflict(-100123, 777)

        self.assertEqual(loaded["status"], booking_conflicts.CONFLICT_DETECTED)
        self.assertEqual(loaded["parsed_booking"]["fb_name"], "Joy Guest")
        self.assertEqual(loaded["parsed_booking"]["fb_id"], "5772862739507756")

    def test_expired_pending_conflict_is_marked_expired(self):
        created = booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=778,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )
        booking_conflicts.force_expire(created["id"])

        loaded = booking_conflicts.get_pending_conflict(-100123, 778, include_resolved=True)

        self.assertEqual(loaded["status"], booking_conflicts.EXPIRED)

    def test_build_conflict_result_contains_next_available_forcebook_and_fb_name(self):
        result = telegram_router.build_conflict_result(
            parsed_booking={
                "guest": "Andre",
                "vehicle": "Fortuner",
                "checkin": "2026-04-03",
                "checkout": "2026-04-06",
                "fb_name": "Joy Guest",
                "fb_id": "5772862739507756",
            },
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        self.assertEqual(result["status"], "conflict")
        self.assertIn("/forcebook", result["owner_message"])
        self.assertIn("2026-04-06", result["owner_message"])
        self.assertIn("Joy Guest", result["owner_message"])

    def test_merged_occupancy_blocks_when_override_overlaps_without_calendar_event(self):
        calendar_events = []
        overrides = [
            {
                "checkin": "2026-04-03",
                "checkout": "2026-04-06",
                "status": "FORCEBOOK_OVERRIDE",
            }
        ]

        timeline = availability_timeline.build_occupancy_timeline(calendar_events, overrides)

        self.assertTrue(availability_timeline.has_overlap(timeline, "2026-04-04", "2026-04-05"))

    def test_find_next_available_range_uses_merged_timeline(self):
        calendar_events = [
            {"start": {"date": "2026-04-03"}, "end": {"date": "2026-04-06"}, "status": "confirmed"}
        ]
        overrides = [
            {
                "checkin": "2026-04-06",
                "checkout": "2026-04-08",
                "status": "FORCEBOOK_OVERRIDE",
            }
        ]

        result = availability_timeline.find_next_available_range(
            calendar_events, overrides, "2026-04-03", "2026-04-05"
        )

        self.assertEqual(result, {"checkin": "2026-04-08", "checkout": "2026-04-10"})

    def test_cancelled_override_does_not_block_merged_occupancy(self):
        timeline = availability_timeline.build_occupancy_timeline(
            [],
            [
                {
                    "checkin": "2026-04-03",
                    "checkout": "2026-04-06",
                    "status": "CANCELLED_FORCEBOOK_OVERRIDE",
                }
            ],
        )

        self.assertFalse(availability_timeline.has_overlap(timeline, "2026-04-04", "2026-04-05"))

    def test_emit_router_result_hides_machine_payload_by_default(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exit_code = telegram_router.emit_router_result(
                {"status": "conflict", "owner_message": "Conflict body"},
                exit_code=2,
            )

        self.assertEqual(exit_code, 2)
        output = buf.getvalue()
        self.assertIn("Conflict body", output)
        self.assertNotIn(telegram_router.ROUTER_JSON_PREFIX, output)

    def test_emit_router_result_includes_machine_payload_when_requested(self):
        buf = io.StringIO()
        with patch.dict(os.environ, {"CK_ROUTER_MACHINE_READABLE": "1"}, clear=False):
            with contextlib.redirect_stdout(buf):
                telegram_router.emit_router_result(
                    {"status": "conflict", "owner_message": "Conflict body"},
                    exit_code=2,
                )

        output = buf.getvalue()
        self.assertIn(telegram_router.ROUTER_JSON_PREFIX, output)

    def test_log_booking_local_writes_fb_name_and_id_columns(self):
        ok = telegram_router.log_booking_local(
            {
                "guest": "Andre",
                "fb_name": "Joy Guest",
                "fb_id": "5772862739507756",
                "checkin": "2026-04-03",
                "checkout": "2026-04-06",
                "amount": "5400",
                "vehicle": "Fortuner",
                "visitors": "",
                "dp": 0,
                "status": "Confirmed",
            }
        )

        self.assertTrue(ok)
        with open(self.csv_path, newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["FB Name"], "Joy Guest")
        self.assertEqual(rows[0]["FB ID"], "5772862739507756")

    def test_record_forcebook_override_returns_partial_failure_when_image_generation_fails(self):
        with (
            patch.object(telegram_router, "fill_receipt", side_effect=RuntimeError("receipt boom")),
            patch.object(telegram_router, "fill_authorization", return_value=None),
        ):
            result = telegram_router.record_forcebook_override(
                {
                    "guest": "Andre",
                    "fb_name": "Joy Guest",
                    "fb_id": "5772862739507756",
                    "checkin": "2026-04-03",
                    "checkout": "2026-04-06",
                    "amount": "5400",
                    "vehicle": "Fortuner",
                    "visitors": "",
                    "dp": 0,
                }
            )

        self.assertEqual(result["status"], "forcebook_confirmed")
        self.assertIn("Local booking recorded, but image generation failed", result["message"])

    def test_resolve_pending_conflict_returns_payload_only_once(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        first = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)
        second = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)

        self.assertIsNotNone(first)
        self.assertIsNone(second)

    def test_cleanup_expired_conflicts_hard_deletes_old_rows(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
            ttl_hours=0,
        )

        deleted = booking_conflicts.cleanup_expired_conflicts(ttl_minutes=15)

        self.assertGreaterEqual(deleted, 1)

    def test_resolve_pending_conflict_returns_none_when_row_is_expired(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
            ttl_hours=0,
        )

        payload = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)

        self.assertIsNone(payload)

    def test_forcebook_creates_sqlite_override_and_skips_google_calendar(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        with patch.object(telegram_router, "add_booking", autospec=True) as mocked_add_booking:
            result = telegram_router.forcebook_pending_conflict(-100123, 777)

        self.assertEqual(result["status"], "forcebook_confirmed")
        self.assertIsNone(booking_conflicts.resolve_pending_conflict(-100123, 777))
        rows = self._fetch_override_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["guest"], "Andre")
        self.assertEqual(rows[0]["status"], "FORCEBOOK_OVERRIDE")
        self.assertFalse(mocked_add_booking.called)

    def test_forcebook_insert_failure_does_not_consume_pending_conflict(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        with patch.object(telegram_router, "_insert_booking_override_row", side_effect=RuntimeError("db write failed")):
            result = telegram_router.forcebook_pending_conflict(-100123, 777)

        self.assertEqual(result["status"], "error")
        self.assertIsNotNone(booking_conflicts.get_pending_conflict(-100123, 777))

    def test_forcebook_image_generation_failure_returns_success_with_warning(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        with patch.object(telegram_router, "fill_receipt", side_effect=RuntimeError("receipt failed")):
            result = telegram_router.forcebook_pending_conflict(-100123, 777)

        self.assertEqual(result["status"], "forcebook_confirmed")
        self.assertIn("warning", result["message"].lower())

    def test_voidforcebook_cancels_local_override_without_touching_calendar(self):
        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )
        telegram_router.forcebook_pending_conflict(-100123, 777)

        with patch("google_calendar_utils.delete_booking", autospec=True) as mocked_delete_booking:
            result = telegram_router.void_forcebook_override(
                {"guest": "Andre", "checkin": "2026-04-03"},
                source_conflict_chat_id=-100123,
                source_conflict_message_id=777,
            )

        self.assertEqual(result["status"], "voided")
        rows = self._fetch_override_rows()
        self.assertEqual(rows[0]["status"], "CANCELLED_FORCEBOOK_OVERRIDE")
        self.assertFalse(mocked_delete_booking.called)

    def test_extract_fb_guest_context_reads_name_and_id(self):
        context = self.group_bot.extract_fb_guest_context(
            "FB NAME: Joy Guest\nFB ID: 5772862739507756\n\nMESSAGE:\nAvailable?"
        )
        self.assertEqual(context["fb_name"], "Joy Guest")
        self.assertEqual(context["fb_id"], "5772862739507756")

    async def test_handle_router_conflict_persists_pending_conflict_against_sent_message(self):
        message = FakeMessage(chat_id=-100123, text="booking apr 3 to 6")
        update = FakeUpdate(message)

        await self.group_bot.handle_router_conflict(
            update,
            None,
            {
                "status": "conflict",
                "owner_message": "❌ Requested dates are already booked.\nReply with /forcebook",
                "parsed_booking": {
                    "guest": "Andre",
                    "checkin": "2026-04-03",
                    "checkout": "2026-04-06",
                    "fb_name": "Joy Guest",
                },
                "next_available": {"checkin": "2026-04-06", "checkout": "2026-04-09"},
            },
        )

        stored = booking_conflicts.get_pending_conflict(-100123, 777)
        self.assertEqual(stored["status"], booking_conflicts.CONFLICT_DETECTED)
        self.assertEqual(stored["parsed_booking"]["fb_name"], "Joy Guest")

    async def test_handle_forcebook_command_rejects_missing_reply(self):
        message = FakeMessage(chat_id=-100123, text="/forcebook")
        update = FakeUpdate(message, user_id=123)

        await self.group_bot.handle_forcebook_command(update, None)

        self.assertIn("Reply to the conflict message", message.replies[-1])

    async def test_handle_forcebook_command_sends_receipt_and_authorization_images(self):
        conflict_message = FakeMessage(
            chat_id=-100123,
            text="❌ Requested dates are already booked.",
            message_id=777,
        )
        message = FakeMessage(
            chat_id=-100123,
            text="/forcebook",
            reply_to_message=conflict_message,
        )
        update = FakeUpdate(message, user_id=123)

        booking_conflicts.create_pending_conflict(
            chat_id=-100123,
            bot_message_id=777,
            original_text="booking apr 3 to 6",
            parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
            next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            workdir = Path(tmpdir)
            (workdir / "temp_receipt.png").write_bytes(b"receipt")
            (workdir / "temp_authorization.png").write_bytes(b"auth")
            old_workdir = self.group_bot.WORKFLOW_DIR
            try:
                self.group_bot.WORKFLOW_DIR = workdir
                with patch.object(
                    telegram_router,
                    "forcebook_pending_conflict",
                    return_value={"status": "forcebook_confirmed", "message": "ok"},
                ):
                    await self.group_bot.handle_forcebook_command(update, None)
            finally:
                self.group_bot.WORKFLOW_DIR = old_workdir

        self.assertEqual(message.photo_captions, ["🧾 Booking Receipt", "📄 Authorization Letter"])



    def test_generate_forcebook_assets_warns_when_generators_return_none(self):
        with (
            patch.object(telegram_router, "fill_receipt", return_value=None),
            patch.object(telegram_router, "fill_authorization", return_value=None),
        ):
            assets = telegram_router._generate_forcebook_assets(
                {
                    "guest": "Andre",
                    "checkin": "2026-04-03",
                    "checkout": "2026-04-06",
                }
            )

        self.assertTrue(any("Receipt error" in w for w in assets["warnings"]))
        self.assertTrue(any("Authorization error" in w for w in assets["warnings"]))

    def test_generate_forcebook_assets_creates_receipt_alias_when_successful(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            receipt = Path(tmpdir) / "temp_receipt.png"
            auth = Path(tmpdir) / "temp_authorization.png"
            receipt.write_bytes(b"receipt")
            auth.write_bytes(b"auth")

            with (
                patch.object(telegram_router, "fill_receipt", return_value=receipt),
                patch.object(telegram_router, "fill_authorization", return_value=auth),
            ):
                assets = telegram_router._generate_forcebook_assets(
                    {
                        "guest": "Andre",
                        "checkin": "2026-04-03",
                        "checkout": "2026-04-06",
                    }
                )

            self.assertEqual(assets["warnings"], [])
            self.assertTrue(assets["receipt_path"] and assets["authorization_path"])
            self.assertFalse((Path(tmpdir) / "Receipt.png").exists())

if __name__ == "__main__":
    unittest.main()
