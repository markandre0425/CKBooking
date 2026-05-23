import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def _load_group_bot_module():
    module_path = Path(__file__).resolve().parent / "refactored-group-bot-enhanced.py"
    spec = importlib.util.spec_from_file_location("refactored_group_bot", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


group_bot = _load_group_bot_module()


class _DummyPhoto:
    async def get_file(self):
        class _File:
            async def download_to_drive(self, _path):
                return None
        return _File()


class _DummyMessage:
    def __init__(self, chat_id=0):
        self.chat_id = chat_id
        self.photo = [_DummyPhoto()]
        self.reply_to_message = None

    async def reply_text(self, _text):
        return None


class _DummyUpdate:
    def __init__(self, chat_id):
        self.message = _DummyMessage(chat_id=chat_id)


class PendingPostPathTest(unittest.IsolatedAsyncioTestCase):
    async def test_handle_photo_uses_configured_pending_path(self):
        with tempfile.TemporaryDirectory() as td:
            pending = Path(td) / "pending_fb_post.json"
            pending.write_text("{\"expiry\": 0}", encoding="utf-8")

            update = _DummyUpdate(chat_id=group_bot.GROUP_ID)
            with patch.object(group_bot.app_config, "PENDING_FB_POST_PATH", pending):
                # Should consume/cleanup stale pending file path without crashing.
                await group_bot.handle_photo(update, None)

            self.assertFalse(pending.exists(), "expected pending file to be removed after expiry handling")


if __name__ == "__main__":
    unittest.main()
