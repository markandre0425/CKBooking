# Telegram Forcebook Conflict Design

Date: 2026-03-30
Repo: `/home/andre/CKBOOKING`
Scope: design for Telegram booking conflict handling and owner-only `/forcebook` override in `fb_bot/`

## Goal

Improve the Telegram booking flow so that when a booking request hits already-booked dates, the bot does not simply stop with a bare conflict error. Instead it should:

- warn that the dates are already booked
- suggest the first next available date range
- preserve the parsed booking details in the response
- offer an explicit owner-only override command, `/forcebook`
- if `/forcebook` is used, create a local override booking and generate receipt/authorization assets
- avoid writing double-booking overrides into Google Calendar

The design should keep the default path safe while giving the owner a deliberate override tool for real-world exceptions.

## Non-Goals

- No automatic double-booking logic in Messenger guest chats
- No Google Calendar schema changes or special overlap handling in the calendar itself
- No UI/dashboard for conflict resolution in this phase
- No redesign of the overall Telegram booking workflow outside conflict handling
- No removal of the existing availability-check and booking-generation pipeline

## Current State

Current Telegram booking behavior:

- `telegram_router.py` parses a booking-like request
- if dates are available, it logs locally, generates receipt/authorization images, and writes to Google Calendar
- if dates are already booked, it returns:
  - `❌ Error: Those dates are already BOOKED on the calendar. Please check other dates.`

Current gap:

- conflict response is too abrupt
- next available dates are not shown to help the owner continue quickly
- there is no structured owner override path
- any override done manually outside the bot can drift away from local booking records and generated documents

## Approaches Considered

### 1. Safe default with reply-based `/forcebook` override

Normal conflict path stops booking, suggests the first next available slot, and stores a pending conflict record. The owner can reply with `/forcebook` to explicitly create a local double-booking override without syncing it to Google Calendar.

Pros:

- safest default behavior
- explicit owner intent for double booking
- keeps Google Calendar trustworthy
- preserves local documentation and generated assets for the override case

Cons:

- adds a small amount of state handling for pending conflict records
- requires reply-command parsing in the Telegram bot

### 2. Hard stop only, no override

When dates are booked, always refuse and suggest the next available slot, but never allow the bot to proceed.

Pros:

- simplest and safest implementation

Cons:

- does not support real owner override scenarios
- forces manual work outside the bot for double-booking cases

### 3. Inline override embedded in the original booking text

Allow the owner to include something like `forcebook` directly inside the initial booking request.

Pros:

- fewer steps

Cons:

- easier to trigger accidentally
- harder to audit
- mixes parsing of booking intent and override intent in one message

## Recommendation

Use approach 1: safe default with reply-based `/forcebook` override.

This is the best fit because it preserves the current Telegram booking flow, makes double booking an explicit owner decision, and keeps Google Calendar clean while still letting the bot generate the same local records and assets as a normal booking.

## In-Scope Areas

- `/home/andre/CKBOOKING/fb_bot/telegram_router.py`
- `/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py`
- `/home/andre/CKBOOKING/fb_bot/db.py` or another shared persistence location for pending conflict state
- `/home/andre/CKBOOKING/fb_bot/image_utils.py`
- targeted tests near touched modules

## Proposed Design

### 1. Default Conflict Behavior

When a Telegram booking request parses successfully but requested dates overlap an existing booking:

- do not create a normal booking
- do not write to Google Calendar
- do not generate a normal "confirmed" success path
- do not return a success exit/status shape that would make the Telegram bot wrap the conflict in a green-check success message

Instead, return a structured owner-facing conflict response containing:

- a booked warning
- the first next available range only
- parsed guest details
- parsed vehicle details if present
- a clear note explaining `/forcebook`

Suggested response shape:

- `❌ Requested dates are already booked.`
- `Next available: <checkin> to <checkout>`
- `Guest: <parsed guest>`
- `Vehicle: <parsed vehicle>`
- `Reply with /forcebook on this message to record a local double-booking override (no Google Calendar sync).`

Signaling rule:

- the router should expose conflict as a distinct non-success outcome so the Telegram bot can render it as a warning/conflict message rather than `✅`
- implementation may use a non-zero exit code or structured machine-readable output, but the design requires explicit conflict signaling rather than relying on plain text alone

Why only one next available range:

- keeps Telegram output short and scannable
- reduces decision noise
- matches the approved owner preference

### 2. Pending Conflict Record

The conflict response should be backed by a persisted pending-conflict record rather than reconstructing the booking later from free text.

Suggested stored fields:

- pending conflict id
- `chat_id`
- `bot_message_id`
- optional `from_user_id` for audit/debug
- original Telegram booking text
- parsed booking payload (`guest`, `checkin`, `checkout`, `amount`, `vehicle`, `visitors`, `dp`)
- next available range
- created timestamp
- resolved status

Persistence rule:

- a pending conflict record must exist before the Telegram bot accepts `/forcebook`
- pending conflict records must be stored in persistent state (SQLite via `db.py` or an equivalent persisted store), not in in-memory Python state
- records should be short-lived and marked resolved after success or explicit expiry
- default TTL should be `24 hours`; expired conflicts must refuse `/forcebook` with a clear owner-facing message telling the owner to submit a fresh booking request
- pending conflict lookup must be bound to the exact Telegram reply target (`chat_id` + `bot_message_id`), not only to the raw booking text
- only one unresolved pending conflict should exist per originating bot message

Suggested statuses:

- `conflict_detected`
- `forcebook_confirmed`
- `expired`

### 3. `/forcebook` Owner Command

`/forcebook` should be:

- owner-only
- reply-only
- accepted only when replying to a Telegram conflict result message tied to a pending conflict record

Command-routing rule:

- `/forcebook` must be registered explicitly in the Telegram bot command path; relying only on `filters.TEXT & ~filters.COMMAND` is not sufficient
- `/forcebook` handling must run before any generic Facebook reply-forwarding branch so a reply to a conflict message is not intercepted by unrelated reply logic
- if the replied-to Telegram message does not represent a stored pending conflict, the bot should refuse the command with a clear owner-facing message

Owner-auth rule:

- `/forcebook` must be restricted to the configured owner Telegram identity or an explicit owner allowlist
- being in the Telegram group alone is not sufficient authority for a forcebook override

Owner-facing explanation must be explicit:

- the command will create a local override booking
- the booking will be marked as a double booking / owner override
- the booking will not be synced to Google Calendar

If `/forcebook` is used successfully:

- create the local booking record
- generate receipt and authorization assets
- mark the booking as forcebook/double-booking override
- skip Google Calendar insertion
- return a Telegram confirmation summarizing what happened

Suggested confirmation shape:

- `⚠️ Forcebook override recorded.`
- `Status: local double-booking override`
- `Google Calendar: skipped`
- `Receipt and authorization: generated`

### 4. Local Recording Rules

When `/forcebook` is used:

- booking must still be logged locally
- generated assets must still be created
- the local record must include a clear override marker
- the pending conflict record must be marked resolved so duplicate replies do not create repeated local overrides
- the implementation plan must include an explicit undo or void path for accidental forcebook overrides, either by reusing a cancellation flow or by adding a dedicated owner-only local-override cancel path

Recommended local marker:

- `Status = FORCEBOOK_OVERRIDE`

This keeps reporting and auditability clear and prevents confusion with ordinary confirmed bookings.

### 5. Google Calendar Rule

When the conflict path is triggered:

- normal booking path: stop and do not add the overlapping event

When `/forcebook` is used:

- still do not add the overlapping event to Google Calendar
- local CSV behavior must be explicit: forcebook overrides are still written locally and should carry `FORCEBOOK_OVERRIDE` status so reports and occupancy review can distinguish them from ordinary confirmed bookings

Reason:

- the main Google Calendar should remain the trusted occupancy record
- double-booking overrides should be visible locally without corrupting the canonical calendar view

Cancellation desync warning:

- because forcebook overrides are local-only, cancellation of the original Google Calendar booking can make the date range appear free again to normal availability checks
- the implementation plan must document this owner-facing risk clearly
- at minimum, if the canonical booking is canceled later, the owner must manually review any overlapping `FORCEBOOK_OVERRIDE` records
- future mitigation may include a reconciliation script or conflict-aware availability checks, but that is out of scope for this phase

### 6. Data Flow

Normal booked-date conflict flow:

1. Telegram booking message is parsed.
2. Dates are checked against availability.
3. Conflict is detected.
4. First next available range is computed.
5. Pending conflict record is stored.
6. Telegram receives the conflict response plus `/forcebook` hint.

Override flow:

1. Owner replies `/forcebook` to that conflict message.
2. Telegram bot resolves the associated pending conflict record.
3. Local booking record is written with override status.
4. Receipt and authorization images are generated.
5. Google Calendar write is skipped.
6. Telegram receives confirmation that override was recorded locally only.

Concurrency and staleness rule:

- `/forcebook` should resolve only the stored pending conflict payload for that exact bot message
- if a second booking request creates another conflict, it must produce a separate pending conflict record rather than mutating the first one
- expired or already-resolved pending conflicts must reject `/forcebook` cleanly

### 7. Error Handling

Key cases:

- `/forcebook` sent on a non-conflict message
- `/forcebook` sent after the pending conflict record expired
- duplicate `/forcebook` on the same conflict
- `/forcebook` sent by a non-owner group participant
- parsed payload missing critical guest or date fields
- local log succeeds but image generation fails
- image generation succeeds but local log fails
- no next available slot found in the configured search horizon
- pending conflict exists but the replied-to Telegram message was edited or is otherwise stale
- original Google Calendar booking is later canceled while a local-only forcebook override still overlaps the same dates

Behavior rules:

- owner-facing errors should clearly explain why `/forcebook` was refused
- duplicate `/forcebook` should be idempotent and not create duplicate local bookings
- if critical parsed fields are missing, the bot should refuse `/forcebook` and ask for a corrected normal booking request instead
- if a pending conflict is expired, the bot should say the conflict expired and that a fresh booking request is required

### 8. Tests

Add focused tests for:

- conflict response includes first next available range
- conflict response preserves parsed guest/vehicle data
- pending conflict record creation
- pending conflict lookup by `chat_id` + `bot_message_id`
- `/forcebook` only works on a reply to a valid conflict record
- `/forcebook` is handled before unrelated reply-to-Facebook forwarding
- command handler coverage for `/forcebook` so command filtering does not drop it
- owner-only authorization for `/forcebook`
- `/forcebook` is idempotent
- local override booking is written with explicit override status
- receipt/authorization generation still runs on forcebook
- Google Calendar insertion is skipped on forcebook
- non-conflict `/forcebook` replies return a clear owner-facing failure
- no-next-available-slot conflict response still returns a safe owner-facing message
- expired pending conflict returns a clear owner-facing expiry message
- forcebook override rows are distinguishable from ordinary bookings in local records

## Open Questions Resolved

- Default conflict path: show booked warning and next available slot
- Next available suggestions: first next available range only
- Override command: `/forcebook`
- Owner should be explicitly informed what `/forcebook` does: yes
- Forcebook should create local booking and assets: yes
- Forcebook should skip Google Calendar sync: yes

## Implementation Notes for Planning

- The implementation should isolate pending conflict persistence from the main booking logic so `telegram_router.py` does not become a large state machine
- The Telegram reply handler should process `/forcebook` before any generic reply behavior, similar to the payment-verification command pattern
- The plan should reuse the existing local image-generation path rather than creating a separate document flow for overrides
- The implementation plan must explicitly decide how the router signals conflict to the Telegram bot so the UX is warning-style rather than success-style
- The implementation plan must use persistent pending-conflict storage with a default `24 hour` TTL and cleanup strategy
- The implementation plan must include an owner-facing note and handling strategy for the cancellation-desync risk of local-only forcebook overrides
- The implementation plan must define how accidental forcebook overrides are voided or canceled
