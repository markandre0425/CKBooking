import csv
from pathlib import Path


CSV_HEADERS = ["Timestamp", "Guest", "Check-in", "Check-out", "Status"]


def _event_date(event_part):
    return (event_part.get("dateTime") or event_part.get("date") or "")[:10]


def _stable_timestamp(event):
    updated = (event.get("updated") or "").strip()
    if updated:
        return updated.replace("T", " ")[:19]

    start_raw = (event.get("start", {}).get("dateTime") or event.get("start", {}).get("date") or "").strip()
    if start_raw:
        return start_raw.replace("T", " ")[:19]

    return ""


def normalize_confirmed_calendar_events(events):
    rows = []
    for event in events:
        if event.get("status") != "confirmed":
            continue
        rows.append(
            {
                "Timestamp": _stable_timestamp(event),
                "Guest": (event.get("summary") or "No Title").strip(),
                "Check-in": _event_date(event.get("start", {})),
                "Check-out": _event_date(event.get("end", {})),
                "Status": "Confirmed",
            }
        )
    rows.sort(key=lambda row: (row["Check-in"], row["Check-out"], row["Guest"]))
    return rows


def rebuild_bookings_csv(output_csv, events):
    output_path = Path(output_csv)
    rows = normalize_confirmed_calendar_events(events)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(rows)

