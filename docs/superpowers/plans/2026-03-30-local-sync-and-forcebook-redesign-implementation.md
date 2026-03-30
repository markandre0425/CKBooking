# Local Sync And Forcebook Redesign Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild `bookings.csv` as a clean Google Calendar mirror, move owner-only override state into SQLite, make availability merge calendar plus overrides, and improve Facebook name resolution in Telegram forwards.

**Architecture:** Keep Google Calendar as the canonical source for normal bookings, but separate local exception state into SQLite tables for pending conflicts, booking overrides, Facebook name cache, and owner aliases. The Telegram bot should continue orchestrating the owner workflow, while `telegram_router.py` becomes responsible for merged occupancy logic and the one-time local sync rebuild path.

**Tech Stack:** Python, SQLite, python-telegram-bot, Google Calendar CLI wrapper (`gws`), unittest

---

## File Structure

**Create:**
- `fb_bot/booking_sync.py`
- `fb_bot/availability_timeline.py`
- `fb_bot/test_booking_sync.py`
- `fb_bot/test_facebook_identity_cache.py`

**Modify:**
- `fb_bot/db.py`
- `fb_bot/telegram_router.py`
- `fb_bot/refactored-group-bot-enhanced.py`
- `fb_bot/fb_webhook.py`
- `fb_bot/booking_conflicts.py`
- `fb_bot/google_calendar_utils.py`
- `fb_bot/scripts/sync_calendar_to_csv.py`
- `fb_bot/test_forcebook_conflicts.py`
- `fb_bot/test_booking_intent_and_dates.py`

**Explicitly reused as-is unless needed by implementation:**
- `fb_bot/image_utils.py` should continue generating `temp_receipt.png` and `temp_authorization.png`

**Verification targets:**
- `fb_bot/test_booking_sync.py`
- `fb_bot/test_forcebook_conflicts.py`
- `fb_bot/test_booking_intent_and_dates.py`
- `fb_bot/test_facebook_identity_cache.py`
- existing `fb_bot` suite via `unittest discover`

---

## Chunk 1: Canonical Local Mirror And SQLite Foundations

### Task 1: Add canonical SQLite tables for pending conflicts, overrides, and Facebook identity cache

**Files:**
- Modify: `fb_bot/db.py`
- Test: `fb_bot/test_forcebook_conflicts.py`
- Test: `fb_bot/test_facebook_identity_cache.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_db_init_creates_pending_conflicts_table_with_unique_reply_target():
    conn = db.get_db_connection()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    assert any(row["name"] == "pending_conflicts" for row in tables)

def test_db_init_creates_booking_overrides_and_fb_identity_tables():
    conn = db.get_db_connection()
    table_names = {row["name"] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    assert "booking_overrides" in table_names
    assert "fb_user_cache" in table_names
    assert "fb_owner_aliases" in table_names
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts fb_bot.test_facebook_identity_cache -v`
Expected: FAIL because the new canonical tables do not exist yet

- [ ] **Step 3: Write minimal implementation**

- Add `pending_conflicts` with:
  - `chat_id`
  - `bot_message_id`
  - `payload`
  - `created_at`
  - `resolved`
- Add a composite unique index on `(chat_id, bot_message_id)`.
- Add `booking_overrides` with explicit active/cancelled override state and source conflict lineage fields.
- Add `fb_user_cache` and `fb_owner_aliases`.
- Keep existing legacy pending-conflict storage only long enough to migrate code; do not leave two active models by the end.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts fb_bot.test_facebook_identity_cache -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/db.py fb_bot/test_forcebook_conflicts.py fb_bot/test_facebook_identity_cache.py
git commit -m "feat: add canonical booking conflict and identity tables"
```

### Task 2: Replace patch-in-place CSV sync with deterministic rebuild-from-calendar logic

**Files:**
- Create: `fb_bot/booking_sync.py`
- Modify: `fb_bot/scripts/sync_calendar_to_csv.py`
- Modify: `fb_bot/google_calendar_utils.py`
- Test: `fb_bot/test_booking_sync.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_rebuild_bookings_csv_writes_minimal_rows_from_confirmed_calendar_events(tmp_path):
    output_csv = tmp_path / "bookings.csv"
    events = [
        {"summary": "Guest: Mae Anne C. Reyes", "status": "confirmed", "start": {"date": "2026-03-03"}, "end": {"date": "2026-03-07"}},
        {"summary": "booked unkown", "status": "confirmed", "transparency": "transparent", "start": {"date": "2026-03-10"}, "end": {"date": "2026-03-12"}},
    ]

    booking_sync.rebuild_bookings_csv(output_csv, events)

    rows = list(csv.DictReader(output_csv.open(encoding="utf-8")))
    assert [row["Guest"] for row in rows] == ["Guest: Mae Anne C. Reyes", "booked unkown"]
    assert set(rows[0].keys()) == {"Timestamp", "Guest", "Check-in", "Check-out", "Status"}

def test_rebuild_bookings_csv_is_stable_for_same_calendar_input(tmp_path):
    output_csv = tmp_path / "bookings.csv"
    events = [
        {"summary": "Guest: Mae Anne C. Reyes", "status": "confirmed", "start": {"date": "2026-03-03"}, "end": {"date": "2026-03-07"}}
    ]

    booking_sync.rebuild_bookings_csv(output_csv, events)
    first = output_csv.read_text(encoding="utf-8")
    booking_sync.rebuild_bookings_csv(output_csv, events)
    second = output_csv.read_text(encoding="utf-8")

    assert first == second
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_booking_sync -v`
Expected: FAIL because the rebuild helper does not exist yet

- [ ] **Step 3: Write minimal implementation**

- Create `booking_sync.py` with helpers to:
  - normalize confirmed calendar events into minimal CSV rows
  - produce stable timestamps using event metadata if available, otherwise deterministic fallback
  - overwrite `bookings.csv` from scratch
- Update `scripts/sync_calendar_to_csv.py` to call the new rebuild helper instead of patching rows in place.
- Ensure confirmed transparent placeholders are included because the owner approved syncing all confirmed events.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_booking_sync -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/booking_sync.py fb_bot/scripts/sync_calendar_to_csv.py fb_bot/google_calendar_utils.py fb_bot/test_booking_sync.py
git commit -m "feat: rebuild bookings csv from canonical calendar state"
```

### Task 3: Make CSV fallback mirror the rebuilt minimal schema only

**Files:**
- Modify: `fb_bot/telegram_router.py`
- Modify: `fb_bot/test_booking_intent_and_dates.py`

- [ ] **Step 1: Write the failing test**

```python
def test_csv_add_booking_uses_minimal_mirror_shape_for_calendar_backed_rows(tmp_path):
    csv_path = tmp_path / "bookings.csv"
    telegram_router.CSV_FILE = csv_path

    telegram_router.csv_add_booking(
        {"guest_name": "Guest: Mae Anne C. Reyes", "start_time": "2026-03-03", "end_time": "2026-03-07"}
    )

    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert set(rows[0].keys()) == {"Timestamp", "Guest", "Check-in", "Check-out", "Status"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_booking_intent_and_dates -v`
Expected: FAIL because `csv_add_booking` still writes broader booking fields

- [ ] **Step 3: Write minimal implementation**

- Keep `bookings.csv` aligned with the new mirror shape.
- Do not use CSV to store owner-only override detail.
- Leave detailed override payload in SQLite only.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_booking_intent_and_dates -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_router.py fb_bot/test_booking_intent_and_dates.py
git commit -m "refactor: align csv mirror helpers with canonical sync schema"
```

---

## Chunk 2: Unified Availability And Atomic Override Flow

### Task 4: Centralize timeline normalization and merged occupancy checks

**Files:**
- Create: `fb_bot/availability_timeline.py`
- Modify: `fb_bot/telegram_router.py`
- Modify: `fb_bot/google_calendar_utils.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_merged_occupancy_blocks_when_override_overlaps_without_calendar_event():
    calendar_events = []
    overrides = [{"checkin": "2026-04-03", "checkout": "2026-04-06", "status": "FORCEBOOK_OVERRIDE"}]

    timeline = availability_timeline.build_occupancy_timeline(calendar_events, overrides)

    assert availability_timeline.has_overlap(timeline, "2026-04-04", "2026-04-05") is True

def test_find_next_available_range_uses_merged_timeline():
    calendar_events = [{"start": {"date": "2026-04-03"}, "end": {"date": "2026-04-06"}, "status": "confirmed"}]
    overrides = [{"checkin": "2026-04-06", "checkout": "2026-04-08", "status": "FORCEBOOK_OVERRIDE"}]

    result = availability_timeline.find_next_available_range(calendar_events, overrides, "2026-04-03", "2026-04-05")

    assert result == {"checkin": "2026-04-08", "checkout": "2026-04-10"}

def test_cancelled_override_does_not_block_merged_occupancy():
    timeline = availability_timeline.build_occupancy_timeline(
        [],
        [{"checkin": "2026-04-03", "checkout": "2026-04-06", "status": "CANCELLED_FORCEBOOK_OVERRIDE"}],
    )
    assert availability_timeline.has_overlap(timeline, "2026-04-04", "2026-04-05") is False
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because the merge helper does not exist yet

- [ ] **Step 3: Write minimal implementation**

- Create one focused helper module that:
  - normalizes Google Calendar event shapes
  - normalizes active SQLite override rows
  - produces one chronological timezone-normalized occupancy timeline
  - computes overlap and next-available ranges using bounded windows
- Add the SQLite indexes needed for cheap active-override lookups by date/status.
- Refactor `telegram_router.py` to use this helper rather than ad hoc calendar-only checks.
- Move all Telegram booking conflict/next-available call sites onto the merged helper in this task so there is no half-migrated availability window.
- Ensure `bookings.csv` is no longer treated as authoritative for occupancy once the merged engine is in place.
- Add one owner-facing marker in conflict/availability messaging when the blocker comes from a local override rather than only from calendar.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/availability_timeline.py fb_bot/telegram_router.py fb_bot/google_calendar_utils.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: merge calendar and local overrides for availability checks"
```

### Task 5: Replace legacy pending conflict helpers with atomic resolver and cleanup

**Files:**
- Modify: `fb_bot/booking_conflicts.py`
- Modify: `fb_bot/db.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_resolve_pending_conflict_returns_payload_only_once():
    booking_conflicts.create_pending_conflict(...)

    first = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)
    second = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)

    assert first is not None
    assert second is None

def test_cleanup_expired_conflicts_hard_deletes_old_rows():
    booking_conflicts.create_pending_conflict(..., ttl_minutes=0)
    deleted = booking_conflicts.cleanup_expired_conflicts(ttl_minutes=15)
    assert deleted >= 1

def test_resolve_pending_conflict_returns_none_when_row_is_expired():
    booking_conflicts.create_pending_conflict(..., ttl_minutes=0)
    payload = booking_conflicts.resolve_pending_conflict(-100123, 777, ttl_minutes=15)
    assert payload is None
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because the resolver/cleanup contract does not exist yet

- [ ] **Step 3: Write minimal implementation**

- Converge `booking_conflicts.py` to the new canonical model:
  - `payload`
  - `created_at`
  - `resolved`
- Implement:
  - `resolve_pending_conflict(chat_id, bot_message_id, ttl_minutes=15)`
  - `cleanup_expired_conflicts(ttl_minutes=15)`
- Keep the resolver primitive usable by `/forcebook`, but do not ship a consume-then-insert sequence across separate commits; Task 6 must complete the claim-plus-override unit safely.
- Remove or adapt legacy status/expires-at assumptions so the module matches the new spec.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/booking_conflicts.py fb_bot/db.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: add atomic pending conflict resolution"
```

### Task 6: Make `/forcebook` write SQLite overrides, skip calendar, and send assets

**Files:**
- Modify: `fb_bot/telegram_router.py`
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_forcebook_creates_sqlite_override_and_skips_google_calendar():
    payload = {"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"}
    booking_conflicts.create_pending_conflict(...)

    result = handle_forcebook(...)

    assert result["status"] == "forcebook_confirmed"
    assert booking_conflicts.resolve_pending_conflict(-100123, 777) is None
    assert override_row_exists("Andre", "2026-04-03", "FORCEBOOK_OVERRIDE")
    assert mocked_add_booking.called is False

async def test_forcebook_posts_receipt_and_authorization_to_group_chat():
    ...
    assert message.photo_captions == ["🧾 Booking Receipt", "📄 Authorization Letter"]

def test_forcebook_insert_failure_does_not_consume_pending_conflict():
    booking_conflicts.create_pending_conflict(...)
    mocked_insert_override.side_effect = RuntimeError("db write failed")

    result = handle_forcebook(...)

    assert result["status"] == "error"
    assert booking_conflicts.resolve_pending_conflict(-100123, 777) is not None

def test_forcebook_image_generation_failure_returns_success_with_warning():
    booking_conflicts.create_pending_conflict(...)
    mocked_generate_assets.side_effect = RuntimeError("receipt failed")

    result = handle_forcebook(...)

    assert result["status"] == "forcebook_confirmed"
    assert "warning" in result["message"].lower()

def test_voidforcebook_cancels_local_override_without_touching_calendar():
    seed_forcebook_override(...)

    result = handle_voidforcebook(...)

    assert result["status"] == "voided"
    assert override_row_status(...) == "CANCELLED_FORCEBOOK_OVERRIDE"
    assert mocked_delete_booking.called is False
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because overrides are not stored in the new table yet

- [ ] **Step 3: Write minimal implementation**

- In `telegram_router.py`, replace CSV-backed forcebook persistence with SQLite `booking_overrides`.
- In `refactored-group-bot-enhanced.py`, register `/forcebook` and `/voidforcebook` so the command path runs before generic reply-forwarding handling.
- In `refactored-group-bot-enhanced.py`, resolve the replied pending conflict atomically, validate owner-only reply handling, then:
  - write the override row
  - generate receipt/auth images
  - send both images to the Telegram group chat
  - skip Google Calendar entirely
- Make claim-plus-override one transactional or compensating unit so a consumed pending conflict cannot exist without a stored override row.
- If image generation fails after the override insert succeeds, return success-with-warning rather than rolling back the override.
- Keep `/voidforcebook` as a local-only cancel path against the override row tied to the original conflict message.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_router.py fb_bot/refactored-group-bot-enhanced.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: persist and cancel local forcebook overrides in sqlite"
```

---

## Chunk 3: Facebook Identity Resolution And Final Verification

### Task 7: Add Facebook name cache and owner alias fallback

**Files:**
- Modify: `fb_bot/fb_webhook.py`
- Modify: `fb_bot/db.py`
- Create: `fb_bot/test_facebook_identity_cache.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_fb_name_resolution_uses_cached_name_when_graph_lookup_fails():
    db.upsert_fb_user_cache("5772862739507756", "Andre Mark")
    assert fb_webhook.resolve_fb_display_name("5772862739507756") == "Andre Mark"

def test_fb_name_resolution_falls_back_to_owner_alias_then_guest():
    db.upsert_fb_owner_alias("5772862739507756", "Repeat Guest from March")
    assert fb_webhook.resolve_fb_display_name("5772862739507756") == "Repeat Guest from March"
    assert fb_webhook.resolve_fb_display_name("123456") == "Guest"
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_facebook_identity_cache -v`
Expected: FAIL because the resolver/cache helpers do not exist yet

- [ ] **Step 3: Write minimal implementation**

- Add DB helpers for:
  - upserting cached Facebook names
  - reading cached names
  - upserting owner aliases
  - reading owner aliases
- In `fb_webhook.py`, replace `get_fb_user_name()` fallback behavior with a resolver chain:
  - live Graph name
  - cached last-known name
  - owner alias
  - plain `Guest`
- Never emit `Guest <id>` in the `FB NAME:` line; keep the ID only in `FB ID:`.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_facebook_identity_cache -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/fb_webhook.py fb_bot/db.py fb_bot/test_facebook_identity_cache.py
git commit -m "feat: cache facebook names and owner aliases"
```

### Task 8: Final sync/availability verification

**Files:**
- Test: `fb_bot/test_booking_sync.py`
- Test: `fb_bot/test_forcebook_conflicts.py`
- Test: `fb_bot/test_booking_intent_and_dates.py`
- Test: `fb_bot/test_facebook_identity_cache.py`

- [ ] **Step 1: Run focused tests**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_booking_sync fb_bot.test_forcebook_conflicts fb_bot.test_booking_intent_and_dates fb_bot.test_facebook_identity_cache -v`
Expected: PASS

- [ ] **Step 2: Run full suite**

Run: `/home/andre/venv/bin/python3 -m unittest discover -s fb_bot -p 'test_*.py' -q`
Expected: PASS

- [ ] **Step 3: Manual operator verification**

Verify these flows in the real Telegram group:
- send a normal manual booking and confirm receipt/auth images arrive
- trigger a conflict and confirm the warning includes next available range and clearly indicates when a local override is the blocker
- reply `/forcebook` and confirm:
  - Google Calendar is unchanged
  - SQLite override blocks future availability
  - receipt/auth images arrive in group chat
- reply `/voidforcebook` to the original conflict message and confirm dates reopen if no calendar booking still blocks them
- cancel or simulate cancellation of a calendar-backed booking while an overlapping local override remains and confirm the owner-facing flow still warns that the dates stay blocked until `/voidforcebook`
- forward a Facebook guest whose live name lookup fails and confirm the header shows either cached name, alias, or plain `Guest`, never `Guest <id>`
- run or inspect any calendar-centric report path and confirm local-only overrides are excluded by default unless explicitly opted in

- [ ] **Step 4: Update docs/spec notes if implementation details differ**

- Record final table names if implementation reused legacy physical names while converging the contract.
- Record any operator caveat for SQLite backups if deployment docs need an explicit backup reminder.

- [ ] **Step 5: Commit**

```bash
git add fb_bot/test_booking_sync.py fb_bot/test_forcebook_conflicts.py fb_bot/test_booking_intent_and_dates.py fb_bot/test_facebook_identity_cache.py
git commit -m "test: verify sync and forcebook redesign flows"
```

