from datetime import datetime, timedelta


ACTIVE_OVERRIDE_STATUS = "FORCEBOOK_OVERRIDE"

# Booking time semantics (Asia/Manila local operations):
# - Check-in starts at 14:00 (2:00 PM)
# - Check-out ends at 11:00 AM
#
# IMPORTANT:
# The overlap model should be treated as half-open intervals [start, end), where
# the end is exclusive. This allows same-day turnover booking (checkout at 11:00,
# next check-in at 14:00) without false overlap.
CHECKIN_HOUR = 14
CHECKIN_MINUTE = 0
CHECKOUT_HOUR = 11
CHECKOUT_MINUTE = 0


def _date_only(value):
    if not value:
        return ""
    return str(value)[:10]


def _parse_checkin_datetime(value):
    day = datetime.strptime(_date_only(value), "%Y-%m-%d")
    return day.replace(hour=CHECKIN_HOUR, minute=CHECKIN_MINUTE, second=0, microsecond=0)


def _parse_checkout_datetime(value):
    day = datetime.strptime(_date_only(value), "%Y-%m-%d")
    return day.replace(hour=CHECKOUT_HOUR, minute=CHECKOUT_MINUTE, second=0, microsecond=0)


def normalize_calendar_events(events):
    normalized = []
    for event in events or []:
        if event.get("status") == "cancelled" or event.get("transparency") == "transparent":
            continue
        start = _date_only((event.get("start") or {}).get("dateTime") or (event.get("start") or {}).get("date"))
        end = _date_only((event.get("end") or {}).get("dateTime") or (event.get("end") or {}).get("date"))
        if not start or not end:
            continue
        normalized.append(
            {
                "source": "calendar",
                "status": event.get("status", "confirmed"),
                "checkin": start,
                "checkout": end,
            }
        )
    return normalized


def normalize_overrides(overrides):
    normalized = []
    for override in overrides or []:
        status = (override.get("status") or "").strip()
        if status != ACTIVE_OVERRIDE_STATUS:
            continue
        start = _date_only(override.get("checkin"))
        end = _date_only(override.get("checkout"))
        if not start or not end:
            continue
        normalized.append(
            {
                "source": "local_override",
                "status": status,
                "checkin": start,
                "checkout": end,
            }
        )
    return normalized


def build_occupancy_timeline(calendar_events, overrides):
    timeline = normalize_calendar_events(calendar_events) + normalize_overrides(overrides)
    timeline.sort(key=lambda item: (item["checkin"], item["checkout"], item["source"]))
    return timeline


def overlapping_entries(timeline, checkin, checkout):
    # Half-open interval model: [start, end)
    requested_start = _parse_checkin_datetime(checkin)
    requested_end = _parse_checkout_datetime(checkout)
    overlaps = []
    for entry in timeline:
        start = _parse_checkin_datetime(entry["checkin"])
        end = _parse_checkout_datetime(entry["checkout"])
        if requested_start < end and requested_end > start:
            overlaps.append(entry)
    return overlaps


def has_overlap(timeline, checkin, checkout):
    return bool(overlapping_entries(timeline, checkin, checkout))


def blocker_summary(timeline, checkin, checkout):
    overlaps = overlapping_entries(timeline, checkin, checkout)
    sources = {entry["source"] for entry in overlaps}
    if "local_override" in sources and "calendar" in sources:
        return "calendar booking plus local forcebook override"
    if "local_override" in sources:
        return "local forcebook override"
    if "calendar" in sources:
        return "calendar booking"
    return ""


def find_next_available_range(calendar_events, overrides, checkin, checkout, max_search_days=60):
    timeline = build_occupancy_timeline(calendar_events, overrides)
    requested_start_day = datetime.strptime(_date_only(checkin), "%Y-%m-%d")
    requested_end_day = datetime.strptime(_date_only(checkout), "%Y-%m-%d")
    nights = max((requested_end_day - requested_start_day).days, 1)
    candidate_start_day = requested_end_day
    for _ in range(max_search_days):
        candidate_end_day = candidate_start_day + timedelta(days=nights)
        candidate_checkin = candidate_start_day.strftime("%Y-%m-%d")
        candidate_checkout = candidate_end_day.strftime("%Y-%m-%d")
        if not has_overlap(timeline, candidate_checkin, candidate_checkout):
            return {"checkin": candidate_checkin, "checkout": candidate_checkout}
        candidate_start_day += timedelta(days=1)
    return None
