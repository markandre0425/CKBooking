import unittest
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fb_webhook
import telegram_router
from google_calendar_utils import calculate_rate


class ReplyMediaAndPricingTest(unittest.TestCase):
    def test_telegram_router_price_matches_shared_rate_logic_on_non_peak_sunday(self):
        checkin = "2026-03-08"
        checkout = "2026-03-09"

        shared_total = calculate_rate(checkin, checkout)["total_amount"]
        telegram_total = telegram_router.calculate_price(checkin, checkout)

        self.assertEqual(shared_total, telegram_total)

    def test_send_all_photos_reply_sends_text_before_media(self):
        events = []
        data = {
            "object": "page",
            "entry": [
                {
                    "messaging": [
                        {
                            "sender": {"id": "5772862739507756"},
                            "message": {"mid": "mid-photo-order", "text": "send photos"},
                        }
                    ]
                }
            ],
        }

        with (
            patch.object(fb_webhook, "get_fb_user_name", return_value="Guest"),
            patch.object(fb_webhook, "get_static_response", return_value="[SEND_ALL_PHOTOS] Here are the photos po."),
            patch.object(fb_webhook, "forward_to_telegram"),
            patch.object(fb_webhook.processed_events, "mark_processed", return_value=True),
            patch.object(
                fb_webhook,
                "send_fb_message",
                side_effect=lambda recipient_id, text: events.append(("message", recipient_id, text)),
            ),
            patch.object(
                fb_webhook,
                "send_all_photos",
                side_effect=lambda recipient_id: events.append(("photos", recipient_id)),
            ),
        ):
            fb_webhook.handle_async_logic(data)

        self.assertEqual(
            events,
            [
                ("message", "5772862739507756", "Here are the photos po."),
                ("photos", "5772862739507756"),
            ],
        )

    def test_payment_qr_is_not_part_of_photo_bundle_but_is_still_sendable(self):
        self.assertNotIn("payment_qr.jpeg", fb_webhook.PHOTO_ASSETS)

        data = {
            "object": "page",
            "entry": [
                {
                    "messaging": [
                        {
                            "sender": {"id": "5772862739507756"},
                            "message": {"mid": "mid-qr-send", "text": "How can I pay?"},
                        }
                    ]
                }
            ],
        }

        with (
            patch.object(fb_webhook, "get_fb_user_name", return_value="Guest"),
            patch.object(fb_webhook, "get_static_response", return_value="[SEND: payment_qr.jpeg] Here is the QR po."),
            patch.object(fb_webhook, "forward_to_telegram"),
            patch.object(fb_webhook.processed_events, "mark_processed", return_value=True),
            patch.object(fb_webhook, "send_fb_message"),
            patch.object(fb_webhook, "send_fb_local_media") as send_fb_local_media,
        ):
            fb_webhook.handle_async_logic(data)

        send_fb_local_media.assert_called_once_with("5772862739507756", "payment_qr.jpeg", "image")


    def test_strict_mode_blocks_ambiguous_mixed_parking_smoking(self):
        data = {
            "object": "page",
            "entry": [
                {
                    "messaging": [
                        {
                            "sender": {"id": "5772862739507756"},
                            "message": {"mid": "mid-mixed", "text": "need parking and smoking area details"},
                        }
                    ]
                }
            ],
        }

        with (
            patch.object(fb_webhook, "STATIC_MATCH_STRICT_MODE", True),
            patch.object(fb_webhook, "OFF_MODE_ACK_ENABLED", False),
            patch.object(fb_webhook, "get_fb_user_name", return_value="Guest"),
            patch.object(fb_webhook, "forward_to_telegram"),
            patch.object(fb_webhook.processed_events, "mark_processed", return_value=True),
            patch.object(fb_webhook, "send_fb_message") as send_fb_message,
        ):
            with patch("os.path.exists", return_value=True), patch("builtins.open") as mopen:
                mopen.return_value.__enter__.return_value.read.return_value = "OFF"
                fb_webhook.handle_async_logic(data)

        send_fb_message.assert_not_called()


if __name__ == "__main__":
    unittest.main()
