import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fb_webhook


class AiReplySafetyTest(unittest.TestCase):
    def test_build_agent_session_id_namespaces_webhook_sessions(self):
        self.assertTrue(hasattr(fb_webhook, "build_agent_session_id"))
        self.assertEqual(fb_webhook.build_agent_session_id("6170619766304520"), "fb-webhook-6170619766304520")

    def test_build_examples_context_strips_telegram_reply_metadata(self):
        self.assertTrue(hasattr(fb_webhook, "build_examples_context"))

        interactions = [
            {
                "guest_query": (
                    "👤 FB NAME: Andre Mark\n"
                    "🆔 FB ID: 6170619766304520\n\n"
                    "💬 MESSAGE:\n"
                    "payment method?\n\n"
                    "🤖 [OpenClaw AI Reply]:\n"
                    "As for payment, you can use GCash.\n\n"
                    "---\n"
                    "💡 Reply to this message to send back to Facebook."
                ),
                "human_response": "GCash or bank transfer po.",
            }
        ]

        context = fb_webhook.build_examples_context(interactions)

        self.assertIn("Guest: payment method?", context)
        self.assertIn("Owner: GCash or bank transfer po.", context)
        self.assertNotIn("Reply to this message to send back to Facebook", context)
        self.assertNotIn("FB NAME", context)
        self.assertNotIn("FB ID", context)
        self.assertNotIn("🤖", context)

    def test_output_filter_blocks_recipient_target_tool_failure(self):
        filtered = fb_webhook.output_filter(
            "It seems I didn't have the recipient information to send this message. "
            "Could you confirm where or to whom this message should be sent?"
        )

        self.assertEqual(
            filtered,
            "Sensya po, nagka-aberya lang saglit on my end. Pakisend ulit ng tanong niyo and I'll answer right away po.",
        )

    def test_strip_leading_hello_po_removes_model_duplicate(self):
        self.assertEqual(
            fb_webhook._strip_leading_hello_po("Hello po! Saan dates po ang preference ninyo?"),
            "Saan dates po ang preference ninyo?",
        )
        self.assertEqual(fb_webhook._strip_leading_hello_po("  hello po, test"), "test")
        self.assertEqual(fb_webhook._strip_leading_hello_po("No greeting here"), "No greeting here")


if __name__ == "__main__":
    unittest.main()
