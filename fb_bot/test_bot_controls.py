import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from botpkg import tg_message_handlers


class DummyUser:
    def __init__(self, user_id=12345):
        self.id = user_id


class DummyMessage:
    def __init__(self):
        self.replies = []

    async def reply_text(self, text):
        self.replies.append(text)
        return None


class DummyUpdate:
    def __init__(self, user_id=12345):
        self.message = DummyMessage()
        self.effective_user = DummyUser(user_id)


class BotControlsTest(unittest.IsolatedAsyncioTestCase):
    async def test_auto_toggle_on_off_updates_state_file(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            update = DummyUpdate()

            handled_on = await tg_message_handlers.handle_auto_reply_toggle("bot on", update, base)
            self.assertTrue(handled_on)
            self.assertTrue((base / "auto_reply_state.txt").exists())
            self.assertEqual((base / "auto_reply_state.txt").read_text().strip(), "ON")

            handled_off = await tg_message_handlers.handle_auto_reply_toggle("bot off", update, base)
            self.assertTrue(handled_off)
            self.assertEqual((base / "auto_reply_state.txt").read_text().strip(), "OFF")

    async def test_status_and_help_commands_reply(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            update = DummyUpdate()

            # Ensure heartbeat line is deterministic and does not require real file
            with patch.object(tg_message_handlers, "_heartbeat_line", return_value="Polling heartbeat: fresh"):
                status_handled = await tg_message_handlers.handle_status_or_help("status", update, base)
            self.assertTrue(status_handled)
            self.assertTrue(any("FB Bot Status" in msg for msg in update.message.replies))

            help_handled = await tg_message_handlers.handle_status_or_help("help", update, base)
            self.assertTrue(help_handled)
            self.assertTrue(any("Commands:" in msg for msg in update.message.replies))

    async def test_non_control_text_not_handled(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            update = DummyUpdate()

            handled_status = await tg_message_handlers.handle_status_or_help("hello there", update, base)
            handled_toggle = await tg_message_handlers.handle_auto_reply_toggle("hello there", update, base)

            self.assertFalse(handled_status)
            self.assertFalse(handled_toggle)


if __name__ == "__main__":
    unittest.main()
