# test_joy_prompt_structure.py
"""
Tests that Joy's AI prompt has the right structure after the Voice Card rewrite.
We monkey-patch subprocess.run to capture the --message argument that would be
sent to the OpenClaw agent, then assert on its content.
"""
import unittest
from pathlib import Path
import sys
from unittest.mock import patch, MagicMock
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fb_webhook


def _capture_prompt(sender_id="test-123", sender_name="TestGuest", query="magkano po?"):
    """Run get_ai_response with a mocked subprocess and return the captured prompt."""
    captured = {}

    def fake_run(cmd, **kwargs):
        try:
            msg_idx = cmd.index("--message")
            captured["prompt"] = cmd[msg_idx + 1]
        except (ValueError, IndexError):
            captured["prompt"] = ""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = json.dumps({
            "result": {"payloads": [{"text": "Test reply po."}]}
        })
        return mock_result

    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conn_obj = MagicMock()
    mock_conn_obj.execute.return_value = mock_cursor
    mock_conn_obj.close.return_value = None

    with (
        patch("fb_webhook.subprocess.run", side_effect=fake_run),
        patch("fb_webhook.db.get_last_greeting_time", return_value=None),
        patch("fb_webhook.db.get_db_connection", return_value=mock_conn_obj),
        patch("fb_webhook.db.get_top_interactions", return_value=[]),
        patch("fb_webhook.db.check_guest_greeting", return_value=False),
        patch("fb_webhook._extract_dates", return_value=(None, None)),
    ):
        fb_webhook.get_ai_response(sender_id, sender_name, query)

    return captured.get("prompt", "")


class JoyPromptStructureTest(unittest.TestCase):

    def setUp(self):
        self.prompt = _capture_prompt()

    # --- Voice Card must be present ---
    def test_prompt_contains_voice_card_section(self):
        self.assertIn("VOICE CARD", self.prompt)

    def test_prompt_contains_assistant_identity(self):
        self.assertIn("Assistant of CK Transient Inn", self.prompt)

    def test_prompt_contains_taglish_instruction(self):
        self.assertIn("Taglish", self.prompt)

    def test_prompt_voice_card_mentions_no_bullet_points(self):
        self.assertIn("bullet", self.prompt.lower())

    def test_prompt_voice_card_mentions_short_replies(self):
        self.assertIn("short", self.prompt.lower())

    # --- Old 11-rule structure must be GONE ---
    def test_prompt_does_not_have_old_guidelines_header(self):
        self.assertNotIn("JOY'S CONCIERGE GUIDELINES", self.prompt)

    def test_prompt_does_not_reference_humanizer_skill(self):
        self.assertNotIn("@humanizer", self.prompt)

    def test_prompt_does_not_reference_marketing_psychology_skill(self):
        self.assertNotIn("@marketing-psychology", self.prompt)

    # --- 5 Hard Rules must be present ---
    def test_prompt_contains_no_hello_po_rule(self):
        self.assertIn("Hello po", self.prompt)

    def test_prompt_contains_no_emoji_rule(self):
        self.assertIn("emoji", self.prompt.lower())

    def test_prompt_contains_one_unit_rule(self):
        self.assertIn("one unit", self.prompt.lower())

    def test_prompt_contains_system_data_truth_rule(self):
        self.assertIn("system_data", self.prompt)

    def test_prompt_contains_plain_text_only_rule(self):
        self.assertIn("plain reply text", self.prompt.lower())

    # --- Guest query block must still be present ---
    def test_prompt_contains_guest_query_open_tag(self):
        self.assertIn("<guest_query>", self.prompt)

    def test_prompt_contains_guest_query_close_tag(self):
        self.assertIn("</guest_query>", self.prompt)


if __name__ == "__main__":
    unittest.main()
