# Local Sync And Forcebook Redesign

Date: 2026-03-30
Repo: `/home/andre/CKBOOKING`
Scope: cleanup and rebuild of local booking records plus redesign of Telegram `/forcebook` conflict handling in `fb_bot/`

## Goal

Improve booking correctness and operator trust by:

- rebuilding `bookings.csv` from Google Calendar as the canonical source of truth
- keeping local owner-only overrides separate from calendar-backed bookings
- redesigning `/forcebook` so it is atomic, race-safe, and visible to the availability engine
- ensuring Telegram owner flows send receipt and authorization images in the group chat

The result should be a cleaner operational model: Google Calendar remains the canonical booking source, while local SQLite stores short-lived pending conflicts and persistent owner-only override exceptions.

## Non-Goals

- No removal or rewriting of valid Google Calendar events
- No attempt to make Google Calendar store local-only forcebook overrides
- No dashboard or admin UI for overrides in this phase
- No redesign of Facebook guest messaging beyond preserving available metadata
- No mixing of owner-only override rows into the calendar-backed CSV mirror

## Current State

Current behavior has two related problems:

- `bookings.csv` contains malformed, duplicate, and manual/test rows that do not cleanly mirror Google Calendar
- conflict handling is partly local, but the availability model still needs a stronger separation between:
  - canonical calendar bookings
  - local-only owner overrides

Current observations:

- Google Calendar is treated as correct by the owner
- `bookings.csv` is not a trustworthy source of truth and should be rebuilt
- the system already has a `/forcebook` concept, but the long-term model should make pending conflict consumption atomic and keep override state persistent

## Approaches Considered

### 1. Recommended: Calendar-backed CSV mirror with separate local override store

`bookings.csv` is rebuilt only from confirmed Google Calendar events. Owner-only overrides live in SQLite and are merged into availability checks, but are not written into the CSV mirror.

Pros:

- keeps one canonical source for normal bookings
- makes CSV rebuild deterministic and safe
- prevents sync from erasing local-only forcebook overrides
- keeps override audit/history separate from canonical bookings

Cons:

- availability logic must merge two sources
- reporting needs to deliberately choose whether to include overrides

### 2. Mixed CSV model

Rebuild `bookings.csv` from calendar, then append `FORCEBOOK_OVERRIDE` rows into the same file.

Pros:

- one local file shows both canonical bookings and overrides

Cons:

- sync becomes more fragile
- duplicate/confusing rows are more likely
- CSV ends up doing two unrelated jobs

### 3. Fully local mirror for all availability logic

Sync calendar into local storage, then treat local state as the main availability source.

Pros:

- one main query path at runtime

Cons:

- drift risk increases sharply
- unnecessary complexity for the current system
- weakens the explicit “calendar is canonical” rule

## Recommendation

Use approach 1: calendar-backed `bookings.csv` plus separate SQLite override state.

This best matches the owner’s decision that Google Calendar is the canonical booking source. It also gives `/forcebook` a clean exception model: local owner-only overrides stay explicit, auditable, and immune to future CSV rebuilds.

## In-Scope Areas

- `/home/andre/CKBOOKING/bookings.csv`
- `/home/andre/CKBOOKING/fb_bot/db.py`
- `/home/andre/CKBOOKING/fb_bot/telegram_router.py`
- `/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py`
- `/home/andre/CKBOOKING/fb_bot/google_calendar_utils.py` as needed for sync/read helpers
- `/home/andre/CKBOOKING/fb_bot/fb_webhook.py`
- targeted tests near touched modules

## Proposed Design

### 1. Canonical Data Model

Split local state into two clear layers:

#### A. `bookings.csv`

Purpose:

- a clean minimal mirror of confirmed Google Calendar events

Rules:

- rebuild from Google Calendar confirmed events only
- include confirmed transparent placeholder events because the owner approved syncing all confirmed calendar events
- write minimal rows only
- do not preserve old malformed/manual/test data during rebuild
- do not store `FORCEBOOK_OVERRIDE` rows here

Minimal CSV shape:

- `Timestamp`
- `Guest`
- `Check-in`
- `Check-out`
- `Status`

Notes:

- `Timestamp` should be stable across repeated syncs for the same calendar state when possible. Preferred order:
  - Google Calendar event `updated` or equivalent stable event metadata if readily available
  - otherwise a deterministic fallback such as the event start date/time rather than "time of sync"
- `Status` should reflect the mirrored calendar status shape used locally for reporting, typically `Confirmed`

#### B. SQLite local exception state

Purpose:

- store short-lived pending conflicts
- store persistent local-only override bookings

This keeps canonical bookings and local exceptions intentionally separate.

### 2. Pending Conflict Model

Add a dedicated SQLite table `pending_conflicts`.

Migration rule:

- replace the earlier pending-conflict model rather than running two parallel systems
- if the implementation reuses the current table name in code (`pending_booking_conflicts`), that is acceptable, but the data model must converge to this new single canonical pending-conflict contract

Columns:

- `chat_id` INTEGER
- `bot_message_id` INTEGER
- `payload` TEXT
- `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
- `resolved` BOOLEAN DEFAULT 0

Index rule:

- composite unique index on `(chat_id, bot_message_id)`

Payload contents:

- parsed booking data
- next available range
- optional Facebook metadata if present

Terminology rule:

- `payload` means one serialized JSON document containing all data needed for `/forcebook` finalization
- do not split the new canonical pending-conflict contract across multiple JSON columns in the long-term design

Behavior:

- created only when a booking request overlaps existing occupancy
- reply target is the exact bot message in the Telegram group
- pending rows are short-lived and consumable only once

### 3. Persistent Booking Override Model

Add a separate SQLite table for persistent owner-only overrides, e.g. `booking_overrides`.

Suggested columns:

- `id`
- `guest`
- `checkin`
- `checkout`
- `fb_name`
- `fb_id`
- `vehicle`
- `visitors`
- `amount`
- `dp`
- `status`
- `source_conflict_chat_id`
- `source_conflict_message_id`
- `created_at`
- `cancelled_at`

Status rules:

- active local override: `FORCEBOOK_OVERRIDE`
- cancelled local override: `CANCELLED_FORCEBOOK_OVERRIDE`

Behavior:

- these rows are never written to Google Calendar
- these rows are never written into rebuilt `bookings.csv`
- these rows must still affect availability checks

### 4. Facebook Identity Resolution

Forwarded Facebook guest messages in Telegram should not rely on live Graph lookup alone.

Add two small SQLite-backed identity layers:

- `fb_user_cache`
  - `fb_id`
  - `fb_name`
  - `updated_at`
- `fb_owner_aliases`
  - `fb_id`
  - `alias`
  - `updated_at`

Name resolution order for forwarded Telegram headers:

1. live Graph `name`
2. cached last-known Graph name
3. owner-defined alias for that `FB ID`
4. plain fallback `Guest`

Formatting rule:

- never include the numeric Facebook ID inside the fallback name
- the `FB ID` must appear only on the dedicated `FB ID:` line

Examples:

- preferred:
  - `FB NAME: Andre Mark`
  - `FB ID: 5772862739507756`
- fallback:
  - `FB NAME: Guest`
  - `FB ID: 5772862739507756`
- disallowed:
  - `FB NAME: Guest 5772862739507756`

Rationale:

- avoids ugly duplicated identifiers in the header
- preserves useful identity during temporary Graph failures
- gives the owner a durable manual naming fallback for guests whose live name cannot be resolved

### 5. Atomic Pending Conflict Resolution

Implement `resolve_pending_conflict(chat_id, message_id, ttl_minutes=15)`.

Required behavior:

- atomically mark the matching unresolved pending row as resolved
- only succeed if:
  - `chat_id` matches
  - `bot_message_id` matches
  - `resolved = 0`
  - `created_at` is within TTL
- return the `payload` only if the update succeeds
- return `None` if no row was updated

Recommended SQL intent:

- update-and-return in one statement or one transactional unit so duplicate `/forcebook` replies cannot both succeed

Why:

- prevents race conditions
- prevents double overrides from the same reply target
- cleanly handles invalid, expired, and already-processed cases with one outcome shape

Atomicity rule:

- claiming the pending conflict and inserting the local override must be part of one transaction or one compensating unit of work
- the system must not permanently consume a conflict row if override insertion fails afterward
- if receipt/authorization generation fails after the override insert succeeds, the override remains valid and the user gets a success-with-warning outcome

### 6. Expired Conflict Cleanup

Implement `cleanup_expired_conflicts()`.

Behavior:

- hard-delete pending conflict rows older than the TTL limit
- only applies to the short-lived `pending_conflicts` table
- does not delete override history

Rationale:

- keeps the pending table small
- avoids stale reply targets lingering forever

### 7. Unified Availability Engine

Availability must no longer rely exclusively on Google Calendar.

Instead, the availability engine should merge two sources:

- confirmed Google Calendar events
- active SQLite override rows with `status = 'FORCEBOOK_OVERRIDE'`

Then compute overlap and next-available results against that unified occupancy timeline.

Rules:

- local cancelled overrides must not block availability
- calendar data remains canonical for normal bookings
- overrides act as explicit local exceptions layered on top

Performance rule:

- do not fetch or scan the entire calendar or all overrides for every request
- bound both queries to the requested date window plus the forward-search horizon used for next-available calculation
- add the needed SQLite indexes so override lookups remain cheap by date/status
- keep the merge logic in one helper so normalization, ordering, and overlap checks are done once per request

Why:

- otherwise a forcebook override could be created locally and then later ignored by future availability checks

Authoritative-source rule:

- `bookings.csv` is a mirror/reporting artifact only after this redesign
- no availability code path should treat `bookings.csv` as an authoritative source of occupancy once the unified calendar + override engine exists

Operational trade-off:

- this adds some query/merge overhead compared with a calendar-only overlap check
- that overhead is acceptable for the current operator-driven booking volume as long as the implementation keeps the query window bounded and the override lookup indexed

Implementation risk note:

- the timeline unification helper is the trickiest logic in this redesign
- it must normalize Google Calendar event shapes and SQLite override rows into one chronological timezone-normalized occupancy model before overlap/next-available calculation
- this logic should live in one focused helper rather than being duplicated across booking paths

### 8. Conflict Signaling

When a booking request overlaps either source:

- do not create a normal booking
- do not write to Google Calendar
- do not create a normal confirmed local record
- insert a `pending_conflicts` row
- return the owner-facing response:

`❌ Requested dates are already booked.`
`Next available: <range>`
`Guest: <data>`
`Reply with /forcebook on this message to record a local double-booking override (no Google Calendar sync).`

If Facebook metadata exists, include it as an extra owner-facing line.

Handler signaling rule:

- the Telegram bot must treat this as a conflict/warning outcome, not a green-check success path

### 9. Telegram `/forcebook` Handler

Register `/forcebook` explicitly in the PTB app and ensure it runs before generic reply-forwarding logic.

Desired routing properties:

- owner-only
- reply-only
- higher priority than generic Facebook reply handling

Callback behavior:

1. Read `update.message.reply_to_message.message_id`
2. Validate the user against the owner allowlist
3. Call `resolve_pending_conflict(chat_id, reply_message_id, ttl_minutes=15)`
4. If it returns `None`, reply:
   - `⚠️ Override expired, invalid, or already processed.`
5. If it returns payload:
   - deserialize payload
   - write a local override row with `status = 'FORCEBOOK_OVERRIDE'`
   - generate standard receipt and authorization images
   - send those images into the Telegram group chat
   - skip Google Calendar insertion entirely
   - return final success summary

### 10. Telegram `/voidforcebook` Handler

Keep an explicit local undo path.

Behavior:

- owner-only
- reply-only
- the required reply target is the original conflict bot message in the Telegram group
- lookup should follow the stored `source_conflict_chat_id` + `source_conflict_message_id` lineage from the local override row
- marks the local override row cancelled
- does not touch Google Calendar

Reason:

- local-only overrides need a local-only undo path

V1 limitation:

- reply-only `/voidforcebook` is acceptable for the first version even though it can be tedious for older overrides
- a future enhancement may add a non-reply flow such as:
  - `/voidforcebook <guest>`
  - `/voidforcebook <fb_id>`
  - a Telegram picker/menu for active overrides

### 11. One-Time Cleanup And Sync

Implement a one-time cleanup/sync flow that:

- fetches confirmed Google Calendar events
- rebuilds `bookings.csv` from scratch
- writes minimal canonical rows only
- leaves SQLite pending conflicts and overrides untouched

This sync must be idempotent:

- rerunning it should produce the same booking semantics and stable row set for the same calendar state
- if stable timestamps are used as defined above, the file contents should also remain stable across reruns

### 12. Durability And Backup Expectations

Because local owner-only overrides are intentionally not written into Google Calendar or the rebuilt CSV mirror:

- SQLite becomes the sole durable store for:
  - pending conflicts
  - active local overrides
  - local override cancellation history

Risk:

- if the local SQLite database is lost or corrupted, the system loses memory of `FORCEBOOK_OVERRIDE` rows

Mitigation:

- the deployment must include regular backup of the SQLite database file
- backup frequency should be chosen so active override loss is operationally acceptable
- restore guidance should treat Google Calendar as canonical for normal bookings and SQLite backup as canonical for local overrides

### 13. Reporting Behavior

Default reporting should stay calendar-centric.

Recommended rule:

- standard reports count calendar-backed mirrored bookings
- local-only overrides remain separate unless a report explicitly opts into including them

This avoids silently mixing canonical bookings and exception records.

### 14. Cancellation And Operator Visibility

Canonical Google Calendar cancellations and local overrides are intentionally independent.

Implication:

- if a canonical calendar booking is cancelled but an overlapping active `FORCEBOOK_OVERRIDE` still exists, the dates remain blocked

Required operator behavior:

- the owner must cancel the local override separately via `/voidforcebook` if they want the dates reopened

Required product behavior:

- conflict/availability outputs should make it clear when blocking occupancy is coming from a local override rather than only from Google Calendar
- cancellation-related owner flows should warn when a local override still blocks the same date range
- reporting/listing flows should expose active local overrides distinctly so they do not become invisible “phantom” blockers

### 15. Error Handling

Key cases:

- duplicate `/forcebook` reply:
  - only first reply succeeds
- expired conflict:
  - returns the standard expired/invalid/already-processed warning
- invalid reply target:
  - same warning as above
- image generation failure after local override insert:
  - return success-with-warning
  - do not pretend nothing happened
- override insert failure after pending-conflict claim:
  - transaction rolls back or compensating logic restores claimability
  - do not leave the conflict permanently consumed without a stored override
- sync after overrides already exist:
  - CSV rebuild does not erase override rows because they live in SQLite
- calendar booking later matches an active override:
  - merged occupancy may treat them as one effective blocked span for availability
  - reporting may still keep them distinct unless explicitly deduped by later reporting logic
- canonical booking cancelled while a local override remains:
  - dates stay blocked
  - owner-facing flows should explain that `/voidforcebook` is required to reopen them

### 16. Testing

Targeted tests should cover:

- CSV rebuild from confirmed Google Calendar events
- CSV rebuild producing clean minimal rows
- availability overlap using calendar only
- availability overlap using override only
- availability overlap using merged calendar + overrides
- bounded override query behavior for requested date windows
- Facebook name resolution using:
  - live Graph success
  - cached name fallback
  - owner alias fallback
  - plain `Guest` fallback
- atomic conflict resolution succeeding only once
- expired conflict resolution returning `None`
- `/forcebook` sending receipt and authorization images into Telegram chat
- `/voidforcebook` cancelling local override only
- owner-facing cancellation warning when local override still blocks dates
- reports not silently mixing override rows into canonical mirrored rows

## Open Decisions Resolved

- Google Calendar is the source of truth for normal bookings
- `bookings.csv` should be rebuilt from calendar rather than patched in place
- sync should include all confirmed calendar events, including confirmed transparent placeholders
- rebuilt CSV rows should be minimal and clean
- local forcebook overrides should live outside synced CSV data

## Implementation Notes

- Existing local forcebook code should be migrated toward the new two-table SQLite model rather than continuing to overload CSV as exception storage
- Availability helper boundaries should be tightened so the merged occupancy logic lives in one place
- Existing image generation in `image_utils.py` should be reused rather than reimplemented
- Existing Telegram success-path asset posting should be shared with the `/forcebook` path
