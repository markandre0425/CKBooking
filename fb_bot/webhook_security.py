import hashlib
import hmac
import threading
from collections import OrderedDict


def is_valid_meta_signature(app_secret, raw_body, signature_header):
    """Validates Meta's X-Hub-Signature-256 header against the raw request body."""
    if not app_secret:
        return True

    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    provided = signature_header.split("=", 1)[1]
    return hmac.compare_digest(expected, provided)


class ProcessedEventCache:
    """Thread-safe bounded cache for deduplicating processed webhook events."""

    def __init__(self, max_entries=1000):
        self.max_entries = max_entries
        self._events = OrderedDict()
        self._lock = threading.Lock()

    def mark_processed(self, event_id):
        with self._lock:
            if event_id in self._events:
                self._events.move_to_end(event_id)
                return False

            self._events[event_id] = True
            if len(self._events) > self.max_entries:
                self._events.popitem(last=False)
            return True
