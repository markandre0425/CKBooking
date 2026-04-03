import hashlib
import hmac
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from webhook_security import ProcessedEventCache, is_valid_meta_signature


class MetaSignatureValidationTest(unittest.TestCase):
    def test_accepts_valid_signature(self):
        body = b'{"object":"page"}'
        secret = "super-secret"
        digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        signature = f"sha256={digest}"

        self.assertTrue(is_valid_meta_signature(secret, body, signature))

    def test_rejects_invalid_signature(self):
        body = b'{"object":"page"}'

        self.assertFalse(
            is_valid_meta_signature("super-secret", body, "sha256=not-a-real-digest")
        )

    def test_rejects_missing_signature_when_secret_is_configured(self):
        self.assertFalse(is_valid_meta_signature("super-secret", b"{}", None))

    def test_allows_missing_secret_to_keep_current_behavior(self):
        self.assertTrue(is_valid_meta_signature("", b"{}", None))


class ProcessedEventCacheTest(unittest.TestCase):
    def test_marks_new_events_and_rejects_duplicates(self):
        cache = ProcessedEventCache(max_entries=3)

        self.assertTrue(cache.mark_processed("m1"))
        self.assertFalse(cache.mark_processed("m1"))

    def test_eviction_keeps_recent_entries_instead_of_clearing_all(self):
        cache = ProcessedEventCache(max_entries=2)

        self.assertTrue(cache.mark_processed("m1"))
        self.assertTrue(cache.mark_processed("m2"))
        self.assertTrue(cache.mark_processed("m3"))
        self.assertTrue(cache.mark_processed("m1"))


if __name__ == "__main__":
    unittest.main()
