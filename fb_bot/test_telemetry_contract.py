import json
import unittest
from unittest.mock import patch

import fb_webhook


class TelemetryContractTest(unittest.TestCase):
    def test_allowed_reason_codes_complete(self):
        expected = {
            fb_webhook.DECISION_REASON_STATIC_REPLIED,
            fb_webhook.DECISION_REASON_AI_REPLIED,
            fb_webhook.DECISION_REASON_AI_DISABLED_STATIC_MISS,
            fb_webhook.DECISION_REASON_AI_FAILED_OR_EMPTY,
            fb_webhook.DECISION_REASON_SEND_FAILED_FB_API,
        }
        self.assertTrue(expected.issubset(fb_webhook.ALLOWED_DECISION_REASONS))

    def test_log_message_decision_emits_schema_defaults(self):
        payloads = []

        with patch("builtins.print", side_effect=lambda *args, **kwargs: payloads.append(args[0])):
            fb_webhook.log_message_decision({"sender_id": "123", "sender_name": "Guest"})

        self.assertTrue(payloads)
        emitted = json.loads(payloads[-1])

        required_keys = {
            "event",
            "ts",
            "mid",
            "sender_id",
            "sender_name",
            "auto_reply_enabled",
            "static_match",
            "static_intent",
            "ai_attempted",
            "ai_success",
            "source",
            "fb_sent",
            "reason",
        }
        self.assertTrue(required_keys.issubset(set(emitted.keys())))
        self.assertEqual(emitted["event"], "message_decision")
        self.assertEqual(emitted["sender_id"], "123")
        self.assertEqual(emitted["sender_name"], "Guest")

    def test_log_message_decision_normalizes_unknown_reason(self):
        payloads = []

        with patch("builtins.print", side_effect=lambda *args, **kwargs: payloads.append(args[0])):
            fb_webhook.log_message_decision(
                {
                    "sender_id": "123",
                    "sender_name": "Guest",
                    "reason": "not_a_valid_reason",
                }
            )

        emitted = json.loads(payloads[-1])
        self.assertEqual(emitted["reason"], fb_webhook.DECISION_REASON_UNKNOWN)


if __name__ == "__main__":
    unittest.main()
