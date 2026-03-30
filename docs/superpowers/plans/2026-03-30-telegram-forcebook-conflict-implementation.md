# Telegram Forcebook Conflict Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a safe Telegram booking-conflict flow that suggests the next available dates by default and supports an owner-only `/forcebook` reply command for local-only double-booking overrides.

**Architecture:** Keep the existing Telegram booking pipeline, but add one explicit conflict-signaling path in `telegram_router.py`, one persistent pending-conflict store in SQLite, and one owner-only command branch in `refactored-group-bot-enhanced.py`. The override path must reuse the existing local booking and image generation flow while skipping Google Calendar sync.

**Tech Stack:** Python, python-telegram-bot, SQLite, Google Calendar CLI wrapper, Pillow, unittest

---

## File Structure

**Create:**
- `fb_bot/booking_conflicts.py`
- `fb_bot/test_forcebook_conflicts.py`

**Modify:**
- `fb_bot/db.py`
- `fb_bot/telegram_router.py`
- `fb_bot/refactored-group-bot-enhanced.py`

**Explicitly unchanged unless implementation proves otherwise:**
- `fb_bot/image_utils.py` should be reused as-is through the existing receipt/authorization helpers

**Verification targets:**
- `fb_bot/test_forcebook_conflicts.py`
- `fb_bot/test_booking_intent_and_dates.py`
- existing `fb_bot` suite via `unittest discover`

---

## Chunk 1: Conflict Detection and Persistent Pending State

### Task 1: Add pending conflict persistence in SQLite

**Files:**
- Create: `fb_bot/booking_conflicts.py`
- Modify: `fb_bot/db.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_create_pending_conflict_persists_chat_and_message_binding(tmp_path):
    record = booking_conflicts.create_pending_conflict(
        chat_id=-100123,
        bot_message_id=777,
        original_text="Booking Apr 3-6",
        parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
        next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
    )

    loaded = booking_conflicts.get_pending_conflict(-100123, 777)

    assert loaded["status"] == "conflict_detected"
    assert loaded["chat_id"] == -100123
    assert loaded["bot_message_id"] == 777
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because `booking_conflicts` and/or the pending conflict table do not exist yet

- [ ] **Step 3: Write minimal implementation**

- Add a pending conflict table initializer in `db.py` (or called by `db.init_db()`).
- Create `booking_conflicts.py` helpers:
  - `create_pending_conflict(...)`
  - `get_pending_conflict(chat_id, bot_message_id)`
  - `mark_pending_conflict_resolved(...)`
  - `expire_old_pending_conflicts(...)`
- Store persistent fields from the approved spec:
  - `chat_id`, `bot_message_id`, `from_user_id` optional
  - original text
  - parsed booking JSON
  - next available JSON
  - `status`
  - `created_at`, `expires_at`
- Use a uniqueness rule for one unresolved pending conflict per `chat_id + bot_message_id`.
- Include explicit statuses: `conflict_detected`, `forcebook_confirmed`, `expired`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/db.py fb_bot/booking_conflicts.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: persist pending telegram booking conflicts"
```

### Task 2: Add TTL and expiry behavior

**Files:**
- Modify: `fb_bot/booking_conflicts.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_expired_pending_conflict_is_rejected():
    record = booking_conflicts.create_pending_conflict(...)
    booking_conflicts.force_expire(record["id"])

    loaded = booking_conflicts.get_pending_conflict(chat_id=-100123, bot_message_id=777)

    assert loaded["status"] == "expired"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because expiry status or TTL handling is not implemented yet

- [ ] **Step 3: Write minimal implementation**

- Add a default `24 hour` TTL constant in `booking_conflicts.py`.
- Expire pending rows on read if `now > expires_at`.
- Keep cleanup simple: lazy expiry on read is sufficient for V1; optionally add a small explicit purge helper for future cron/manual cleanup.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/booking_conflicts.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: add ttl expiry for pending booking conflicts"
```

### Task 3: Make `telegram_router.py` signal conflict explicitly

**Files:**
- Modify: `fb_bot/telegram_router.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_conflict_response_contains_next_available_and_forcebook_hint():
    result = telegram_router.build_conflict_result(
        parsed_booking={"guest": "Andre", "vehicle": "Fortuner", "checkin": "2026-04-03", "checkout": "2026-04-06"},
        next_available=("2026-04-06", "2026-04-09"),
    )

    assert result["status"] == "conflict"
    assert "/forcebook" in result["owner_message"]
    assert "2026-04-06" in result["owner_message"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because `telegram_router` has no structured conflict builder yet

- [ ] **Step 3: Write minimal implementation**

- Add a helper in `telegram_router.py` that builds a structured conflict payload.
- On booked dates:
  - compute first next available range
  - do not proceed to local log / images / calendar write
  - print or return a distinct conflict outcome the Telegram bot can treat as warning-style, not `✅`
- Prefer a machine-readable line or JSON payload over plain text-only signaling.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_router.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: add explicit telegram booking conflict signaling"
```

---

## Chunk 2: Telegram `/forcebook` Command and Local-Only Override Path

### Task 4: Capture pending conflict records from the Telegram bot response path

**Files:**
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Modify: `fb_bot/telegram_router.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_conflict_reply_creates_pending_conflict_record():
    reply = FakeTelegramMessage(chat_id=-100123, message_id=501, text="booking apr 3 to 6")
    sent = FakeTelegramMessage(chat_id=-100123, message_id=777, text="")
    bot = FakeBot(sent_message=sent)

    conflict = {
        "status": "conflict",
        "owner_message": "❌ Requested dates are already booked.\nReply with /forcebook",
        "parsed_booking": {"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
        "next_available": {"checkin": "2026-04-06", "checkout": "2026-04-09"},
    }

    handle_router_conflict(bot=bot, incoming_message=reply, conflict_result=conflict)

    stored = booking_conflicts.get_pending_conflict(-100123, 777)
    assert stored["original_text"] == "booking apr 3 to 6"
    assert stored["status"] == "conflict_detected"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because the Telegram bot does not yet persist conflict replies

- [ ] **Step 3: Write minimal implementation**

- In `refactored-group-bot-enhanced.py`, detect the structured conflict result from `telegram_router.py`.
- Send a warning-style Telegram message (not a green-check success).
- Capture the sent Telegram message id and persist the pending conflict record using:
  - `chat_id`
  - `bot_message_id`
  - original booking text
  - parsed booking payload
  - next available range

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/refactored-group-bot-enhanced.py fb_bot/telegram_router.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: store pending conflicts from telegram booking warnings"
```

### Task 5: Add owner-only `/forcebook` command handling before FB-reply forwarding

**Files:**
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Modify: `fb_bot/booking_conflicts.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_forcebook_reply_resolves_pending_conflict_before_fb_reply_logic():
    conflict_message = FakeTelegramMessage(chat_id=-100123, message_id=777, text="❌ Requested dates are already booked.")
    command_message = FakeTelegramMessage(
        chat_id=-100123,
        from_user_id=OWNER_ID,
        text="/forcebook",
        reply_to_message=conflict_message,
    )

    booking_conflicts.create_pending_conflict(
        chat_id=-100123,
        bot_message_id=777,
        original_text="booking apr 3 to 6",
        parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
        next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
    )

    result = handle_forcebook_command(command_message, context=FakeContext())

    assert result == "forcebook_handled"
    assert fake_fb_send_message.called is False

def test_non_owner_forcebook_is_rejected():
    command_message = FakeTelegramMessage(chat_id=-100123, from_user_id=999999, text="/forcebook")
    result = handle_forcebook_command(command_message, context=FakeContext())
    assert "owner only" in result.lower()

def test_owner_forcebook_without_reply_is_rejected():
    command_message = FakeTelegramMessage(chat_id=-100123, from_user_id=OWNER_ID, text="/forcebook")
    result = handle_forcebook_command(command_message, context=FakeContext())
    assert "reply to the conflict message" in result.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because `/forcebook` is not yet a dedicated command path

- [ ] **Step 3: Write minimal implementation**

- Register `/forcebook` explicitly in the Telegram bot.
- Process it before the generic `reply_to_message` Facebook-forwarding branch.
- Enforce owner-only authorization using the configured owner identity / allowlist.
- On invalid reply target, expired pending conflict, or non-owner use, send a clear owner-facing refusal.
- Treat edited Telegram conflict messages as still valid if they keep the same `message_id`; this flow is bound to `chat_id + bot_message_id`, not to immutable message text.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/refactored-group-bot-enhanced.py fb_bot/booking_conflicts.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: add owner-only forcebook telegram command"
```

### Task 6: Implement local-only override booking finalization

**Files:**
- Modify: `fb_bot/telegram_router.py`
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing test**

```python
def test_forcebook_writes_local_override_and_skips_google_calendar():
    booking_conflicts.create_pending_conflict(
        chat_id=-100123,
        bot_message_id=777,
        original_text="booking apr 3 to 6",
        parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06", "vehicle": "Fortuner"},
        next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
    )

    result = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)

    assert result["status"] == "forcebook_confirmed"
    assert result["calendar_sync"] == "skipped"
    assert result["local_status"] == "FORCEBOOK_OVERRIDE"
    assert mocked_fill_receipt.called
    assert mocked_fill_authorization.called
    assert mocked_add_booking_with_fallback.called is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because override booking finalization path does not exist yet

- [ ] **Step 3: Write minimal implementation**

- Add a forcebook-specific booking helper path that reuses:
  - normalized booking payload
  - local CSV/log write
  - `fill_receipt(...)`
  - `fill_authorization(...)`
- Mark the local booking as `FORCEBOOK_OVERRIDE`.
- Skip Google Calendar insertion entirely.
- Mark the pending conflict resolved after successful local recording using `forcebook_confirmed`.
- Return a confirmation message that includes:
  - `Status: local double-booking override`
  - `Google Calendar: skipped`
  - `Receipt and authorization: generated`

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_router.py fb_bot/refactored-group-bot-enhanced.py fb_bot/test_forcebook_conflicts.py
git commit -m "feat: finalize forcebook overrides locally without calendar sync"
```

### Task 7: Add explicit void/cancel handling for accidental forcebook overrides

**Files:**
- Modify: `fb_bot/telegram_router.py`
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Modify: `docs/superpowers/specs/2026-03-30-telegram-forcebook-conflict-design.md`
- Test: `fb_bot/test_forcebook_conflicts.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_forcebook_void_removes_local_override_without_touching_google_calendar():
    booking = seed_forcebook_override(status="FORCEBOOK_OVERRIDE")

    result = void_forcebook_override(booking["id"])

    assert result["local_status"] == "cancelled_forcebook_override"
    assert result["calendar_sync"] == "not_applicable"

def test_forcebook_confirmation_warns_about_calendar_desync():
    result = build_forcebook_confirmation(...)
    assert "not synced to Google Calendar" in result
    assert "cancel separately if needed" in result
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL because there is no explicit void path or desync warning yet

- [ ] **Step 3: Write minimal implementation**

- Reuse the closest existing cancel path if it can safely cancel a local-only override without touching Google Calendar.
- Otherwise add a dedicated owner-only helper for forcebook void/cancel.
- Make the owner-facing confirmation and cancel responses explicit that:
  - forcebook overrides are local-only
  - Google Calendar was never updated
  - later cancellation must update local override state separately from calendar-managed bookings

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_router.py fb_bot/refactored-group-bot-enhanced.py docs/superpowers/specs/2026-03-30-telegram-forcebook-conflict-design.md fb_bot/test_forcebook_conflicts.py
git commit -m "feat: add void path for local forcebook overrides"
```

### Task 8: Add explicit expiry, duplicate, missing-field, and no-next-slot coverage

**Files:**
- Modify: `fb_bot/test_forcebook_conflicts.py`
- Modify: `fb_bot/booking_conflicts.py`
- Modify: `fb_bot/telegram_router.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_forcebook_on_expired_conflict_returns_clear_error():
    result = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    assert "expired" in result["message"].lower()

def test_duplicate_forcebook_is_idempotent():
    first = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    second = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    assert first["status"] == "forcebook_confirmed"
    assert second["status"] == "forcebook_confirmed"
    assert second["duplicate"] is True

def test_conflict_without_next_slot_still_returns_safe_warning():
    result = telegram_router.build_conflict_result(
        parsed_booking={"guest": "Andre", "checkin": "2026-04-03", "checkout": "2026-04-06"},
        next_available=None,
    )
    assert "Requested dates are already booked" in result["owner_message"]
    assert "Next available:" not in result["owner_message"]

def test_forcebook_rejects_missing_critical_fields():
    booking_conflicts.create_pending_conflict(
        chat_id=-100123,
        bot_message_id=777,
        original_text="booking apr 3 to 6",
        parsed_booking={"guest": "", "checkin": "2026-04-03", "checkout": ""},
        next_available={"checkin": "2026-04-06", "checkout": "2026-04-09"},
    )
    result = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    assert "missing" in result["message"].lower()

def test_forcebook_warns_when_local_write_succeeds_but_image_generation_fails():
    mocked_log_booking_local.return_value = True
    mocked_fill_receipt.side_effect = RuntimeError("image failed")
    result = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    assert "local booking recorded" in result["message"].lower()
    assert "image generation failed" in result["message"].lower()

def test_forcebook_stops_cleanly_when_local_write_fails_before_assets():
    mocked_log_booking_local.return_value = False
    result = finalize_forcebook_override(chat_id=-100123, bot_message_id=777)
    assert "local booking failed" in result["message"].lower()
    assert mocked_fill_receipt.called is False

def test_forcebook_rejects_stale_reply_target():
    result = handle_forcebook_command(
        FakeTelegramMessage(
            chat_id=-100123,
            from_user_id=OWNER_ID,
            text="/forcebook",
            reply_to_message=FakeTelegramMessage(chat_id=-100123, message_id=999999, text="stale"),
        ),
        context=FakeContext(),
    )
    assert "no pending conflict" in result.lower()
```

- [ ] **Step 2: Run test to verify they fail**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: FAIL for all missing behaviors above

- [ ] **Step 3: Write minimal implementation**

- Return a clear expired-conflict message after TTL.
- Make duplicate `/forcebook` return the already-resolved outcome without double-writing.
- Handle “no next available slot found” with a warning that omits bogus replacement dates.
- Refuse forcebook finalization when critical parsed booking fields are missing.
- Return a partial-failure warning when local booking succeeds but receipt/authorization generation fails, including clear manual cleanup guidance.
- Stop before asset generation when local override write fails, and return a clear owner-facing failure message.
- Reject stale reply targets whose `reply_to_message.message_id` no longer matches a live unresolved pending conflict row.
- Note explicitly in the test module why "images succeed, then local write fails" is not a reachable path in the current implementation order (`local write -> receipt/auth generation`); if the execution order changes later, add a defensive regression test for that direction too.

- [ ] **Step 4: Run test to verify they pass**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/booking_conflicts.py fb_bot/telegram_router.py fb_bot/test_forcebook_conflicts.py
git commit -m "test: cover forcebook expiry and idempotent conflict handling"
```

---

## Chunk 3: Final Verification and Documentation

### Task 9: Run targeted and full verification

**Files:**
- Modify: `docs/superpowers/specs/2026-03-30-telegram-forcebook-conflict-design.md` (only if as-built behavior or operator wording needs to be recorded)
- Test: `fb_bot/test_forcebook_conflicts.py`
- Test: `fb_bot/test_booking_intent_and_dates.py`

- [ ] **Step 1: Run focused tests**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot.test_forcebook_conflicts fb_bot.test_booking_intent_and_dates -v`
Expected: PASS

- [ ] **Step 2: Run full suite**

Run: `/home/andre/venv/bin/python3 -m unittest discover -s fb_bot -p 'test_*.py' -q`
Expected: PASS

- [ ] **Step 3: Manually verify Telegram command path**

Run a local/manual flow:
- submit a booking request for already-booked dates
- confirm Telegram shows:
  - booked warning
  - first next available range
  - `/forcebook` hint
- reply `/forcebook` from owner account
- verify:
  - local record written with `FORCEBOOK_OVERRIDE`
  - receipt/auth generated
  - Google Calendar unchanged
  - owner-facing confirmation warns that canceling calendar-managed bookings and local override bookings are separate flows

- [ ] **Step 4: Update spec/doc notes if implementation details differ**

- Record final signaling mechanism (exit code vs structured output) in the spec if implementation chose one explicitly.
- Add a brief owner-facing note in docs if `/forcebook` has operational caveats.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-03-30-telegram-forcebook-conflict-design.md fb_bot/test_forcebook_conflicts.py
git commit -m "docs: finalize forcebook conflict handling plan and verification"
```

