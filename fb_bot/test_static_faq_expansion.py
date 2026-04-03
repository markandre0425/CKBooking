# test_static_faq_expansion.py
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fb_webhook


class StaticFaqExpansionTest(unittest.TestCase):

    # --- Parking ---
    def test_parking_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("may parking ba kayo?")
        self.assertIsNotNone(result)
        self.assertIn("parking", result.lower())

    # --- Pet Policy ---
    def test_pet_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("pwede ba magdala ng pet?")
        self.assertIsNotNone(result)

    # --- Early Check-in ---
    def test_early_check_in_phrase_returns_static_response(self):
        result = fb_webhook.get_static_response("possible ba ang early check in?")
        self.assertIsNotNone(result)
        self.assertIn("2:00 PM", result)

    def test_early_without_checkin_does_not_match(self):
        # "early" alone must NOT match — must be the phrase "early check in"
        result = fb_webhook.get_static_response("maagang umalis sila")
        self.assertIsNone(result)

    # --- Payment ---
    def test_gcash_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("gcash ba ang payment?")
        self.assertIsNotNone(result)
        self.assertIn("GCash", result)

    def test_bank_transfer_phrase_returns_static_response(self):
        result = fb_webhook.get_static_response("pwede bang bank transfer?")
        self.assertIsNotNone(result)

    def test_payment_keyword_alone_returns_static_response(self):
        # "payment" alone (without availability keywords) must return static not AI
        result = fb_webhook.get_static_response("payment options niyo?")
        self.assertIsNotNone(result)

    # --- Cancellation ---
    def test_cancel_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("pano kung mag cancel?")
        self.assertIsNotNone(result)
        self.assertIn("reschedule", result.lower())

    def test_refund_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("may refund ba?")
        self.assertIsNotNone(result)

    # --- Promo / Discount ---
    def test_promo_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("may promo ba kayo ngayon?")
        self.assertIsNotNone(result)

    def test_discount_keyword_returns_static_response(self):
        result = fb_webhook.get_static_response("may discount ba para sa seniors?")
        self.assertIsNotNone(result)

    # --- Photos ---
    def test_photos_keyword_returns_send_all_photos_directive(self):
        result = fb_webhook.get_static_response("patingin naman ng photos")
        self.assertIsNotNone(result)
        self.assertIn("[SEND_ALL_PHOTOS]", result)

    def test_pictures_keyword_returns_send_all_photos_directive(self):
        result = fb_webhook.get_static_response("may pictures ba kayo ng unit?")
        self.assertIsNotNone(result)
        self.assertIn("[SEND_ALL_PHOTOS]", result)

    def test_video_keyword_returns_send_all_photos_directive(self):
        result = fb_webhook.get_static_response("may video tour ba?")
        self.assertIsNotNone(result)
        self.assertIn("[SEND_ALL_PHOTOS]", result)

    # --- Regression: existing branches still work ---
    def test_existing_rate_branch_still_works(self):
        result = fb_webhook.get_static_response("magkano po?")
        self.assertIsNotNone(result)
        self.assertIn("1,500", result)

    def test_existing_location_branch_still_works(self):
        result = fb_webhook.get_static_response("saan kayo located?")
        self.assertIsNotNone(result)
        self.assertIn("Baguio", result)

    def test_availability_still_passes_to_ai(self):
        result = fb_webhook.get_static_response("available ba kayo April 5?")
        self.assertIsNone(result)

    def test_book_keyword_still_passes_to_ai(self):
        result = fb_webhook.get_static_response("gusto ko mag book ng room")
        self.assertIsNone(result)

    def test_may_as_tagalog_word_does_not_trigger_availability_guard(self):
        # "may" is Tagalog for "there is/are" — it should NOT bypass to AI on its own
        result = fb_webhook.get_static_response("may parking ba?")
        self.assertIsNotNone(result)  # must hit parking branch, not AI guard

    def test_may_followed_by_digit_still_passes_to_ai(self):
        # "may 5" or "may 15" means the English month May — must still go to AI
        result = fb_webhook.get_static_response("may 5 to 7 po kami")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
