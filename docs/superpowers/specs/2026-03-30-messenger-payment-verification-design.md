# Messenger Payment Verification Design

Date: 2026-03-30
Repo: `/home/andre/CKBOOKING`
Scope: design for manual payment verification and post-payment booking completion in `fb_bot/`

## Goal

Add a reliable Messenger payment workflow where Joy can:

- send the QR code for Messenger-based payment
- detect guest claims of payment or proof-of-payment submissions
- wait for owner verification in Telegram before confirming anything
- collect authorization-letter details after payment confirmation
- reuse the existing receipt and authorization image generation flow

The design should improve the guest experience without introducing a second, disconnected booking pipeline.

## Non-Goals

- No automatic payment verification against GCash, bank APIs, or other external payment providers
- No new dashboard or web admin panel in this phase
- No redesign of the website booking flow
- No replacement of the existing Telegram owner workflow
- No removal of the current `nl_parser.py` / `telegram_router.py` / `image_utils.py` booking stack

## Current State

Current useful behavior already present:

- Joy can mention Messenger payment via QR and can send `payment_qr.jpeg`
- Telegram already acts as the owner-control channel for Facebook guest conversations
- `nl_parser.py` can parse booking-like details into structured fields
- `telegram_router.py` can validate dates, price, log bookings, and generate images
- `image_utils.py` already fills `Receipt.png` and `authorization.png` from structured booking data

Current gap:

- The bot has no formal payment-verification state
- There is no safe owner approval step before confirming a paid booking
- There is no proof-of-payment storage path for later reference
- The current image generation path expects structured booking data, but Messenger has no guided post-payment collection flow yet

## Approaches Considered

### 1. Telegram-gated payment verification with SQLite state

Store payment and form state in SQLite, save proof-of-payment files locally, and use Telegram reply commands (`/paid`, `/unpaid`) as the owner approval gate. After `/paid`, Joy collects the remaining fields in Messenger and then reuses the existing booking/image pipeline.

Pros:

- fits the current operational workflow
- deterministic and restart-safe
- keeps owner control in Telegram
- reuses existing booking and document generation code

Cons:

- adds more state handling inside the existing bot
- requires careful mapping between Messenger threads and Telegram commands

### 2. Fully manual Telegram workflow

Keep all payment follow-up manual through Telegram once the guest says they paid.

Pros:

- smallest implementation surface

Cons:

- poor guest experience
- too much owner involvement
- underuses the current bot capabilities

### 3. Separate admin dashboard

Create a lightweight UI for payment cases, proof-of-payment review, and booking completion.

Pros:

- clean long-term operator experience

Cons:

- significantly more scope
- not necessary to solve the current need

## Recommendation

Use approach 1: Telegram-gated payment verification with SQLite-backed payment state.

This is the best fit because it preserves the current Messenger + Telegram operating model, avoids unsafe auto-confirmation, survives process restarts, and reuses the existing booking and image-generation path rather than creating a parallel system.

## In-Scope Areas

- `/home/andre/CKBOOKING/fb_bot/fb_webhook.py`
- `/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py`
- `/home/andre/CKBOOKING/fb_bot/db.py`
- `/home/andre/CKBOOKING/fb_bot/image_utils.py`
- `/home/andre/CKBOOKING/fb_bot/nl_parser.py`
- `/home/andre/CKBOOKING/fb_bot/telegram_router.py`
- a new proof-of-payment storage directory under `fb_bot/`
- targeted tests near touched modules

## Proposed Design

### 1. Payment Case State

Add SQLite-backed payment case tracking for Facebook guests.

Suggested fields:

- `sender_id`
- `sender_name`
- `status`
- `checkin`
- `checkout`
- `amount`
- `dp`
- `guest`
- `vehicle`
- `visitors`
- `proof_received_at`
- `proof_file_path`
- `proof_count`
- `last_prompted_field`
- `authorization_status`
- timestamps for created / updated / verified

Status model:

- `payment_pending_verification`
- `payment_verified_no_dates`
- `payment_verified_ready_to_book`
- `awaiting_authorization_details`
- `booking_confirmed`

Boundary rule:

- payment verification state belongs in SQLite, not flat files
- proof-of-payment file paths are stored in SQLite, but the binary proof files live on disk
- one payment case should be open per guest at a time; new proof/messages update the active case instead of creating parallel open cases

State transition rules:

- new payment claim or proof received -> `payment_pending_verification`
- owner sends `/unpaid` -> remain in `payment_pending_verification`
- owner sends `/paid` with no complete dates -> `payment_verified_no_dates`
- owner sends `/paid` with complete dates that still pass availability -> `awaiting_authorization_details`
- dates collected after `payment_verified_no_dates` and availability passes -> `awaiting_authorization_details`
- all required authorization data collected and booking finalized -> `booking_confirmed`
- any later proof/image received while still unverified updates the active case and does not create a second open case
- owner sends `/unpaid` after an earlier `/paid` but before booking confirmation -> revert to `payment_pending_verification`

### 2. Proof-of-Payment Storage

When a guest sends payment proof in Messenger, the bot should save it locally for reference.

Recommended location:

- `/home/andre/CKBOOKING/fb_bot/proofofpayment/<sender_id>/` *if possible add their username from facebook*

File naming rule:

- timestamp-prefixed filenames, preserving extension where practical
- no user-provided raw filename should be trusted as the final saved name

Operational behavior:

- save proof before any owner action is required
- record the saved path in the payment case
- forward a Telegram notice that proof was received and saved
- keep multiple proof files for the same guest/case instead of overwriting a previous file
- plan for a later retention policy, but do not require auto-cleanup in this phase

Out of scope for this phase:

- OCR
- image content validation
- automatic matching against financial records

### 3. Telegram Owner Control

Use the existing Telegram reply workflow as the approval gate.

Owner commands:

- `/paid`
- `/unpaid`

Rules:

- commands must be sent as replies to the forwarded Telegram payment case message
- the forwarded message must carry enough FB thread identity to map back to the guest
- the forwarded message format must preserve the current parseable `FB ID: <digits>` line so the existing reply parser can still resolve the guest thread
- owner command parsing should be deterministic and reject unsupported variants silently or with a clear owner-facing hint
- command handling must run before any generic "reply to Facebook guest" branch so `/paid` and `/unpaid` are never forwarded verbatim to Messenger
- the Telegram bot must register explicit command handling for `/paid` and `/unpaid`; relying only on a non-command text handler is not sufficient

`/unpaid` behavior:

- keep the payment case open
- keep or return the case to `payment_pending_verification`
- send the guest a short Messenger reply:
  - `Thanks po. We haven’t confirmed the payment on our side yet. Please wait a bit or resend your proof of payment if needed.`

Idempotency rule:

- repeated `/unpaid` should be safe and should not create duplicate guest-facing confirmations if the case is already pending and unchanged
- `/unpaid` after a mistaken `/paid` is allowed only until the booking is actually confirmed; after `booking_confirmed`, the owner should use a separate cancellation or refund flow rather than this payment-verification command

`/paid` behavior:

- do not assume the booking can be finalized immediately
- re-check availability if dates are already known
- if dates are complete and available:
  - move to the authorization-info collection step
- if dates are missing or incomplete:
  - move to `payment_verified_no_dates`
  - ask for check-in and check-out first
- if dates are complete but no longer available:
  - do not book
  - tell the guest payment was received but the dates are no longer available and ask for alternative dates

Idempotency rule:

- repeated `/paid` should be safe; if the case is already verified, the bot should not create a duplicate booking or send duplicate confirmation media

Environment rule:

- the Telegram bot that receives owner replies must be the same bot/chat path used for forwarded payment alerts, or at minimum must share the same reply-thread semantics and FB ID parsing format
- implementation should validate this configuration at startup with a clear owner-facing or log-visible error if the required Telegram bot token or owner chat mapping is incomplete or inconsistent
- the design assumes one owner-control Telegram destination for payment alerts and reply commands; multi-chat approval is out of scope for this phase

### 4. Guest-Facing Payment Flow

When the guest says they paid or sends proof:

1. Joy replies in Messenger that payment was forwarded for manual verification.
2. The payment case is created or updated in SQLite.
3. Proof-of-payment media is saved locally if present.
4. Telegram receives a structured verification alert.
5. The guest waits for `/paid` or `/unpaid`.

Suggested Messenger acknowledgement:

- `Thanks po. I forwarded your payment for verification. I’ll confirm here once the owner checks it.`

Important rule:

- Joy must never claim the booking is confirmed before `/paid`
- if the guest sends additional messages while still pending verification, the bot should append that context to the active case and forward a concise update to Telegram rather than opening a separate flow

### 5. Hybrid Authorization-Info Collection

After `/paid`, Joy should collect the details needed for the authorization letter and receipt.

Required fields:

- full name
- check-in date
- check-out date
- number of guests
- vehicle plate number
- authorized companion / visitor names

Flow:

1. Joy sends one structured template asking for all fields in one message.
2. If the guest responds incompletely, Joy follows up one missing field at a time.
3. The payment case is updated after each guest response.
4. Once all required fields are present, the booking can be finalized.

Data merge rule:

- if dates, guest name, amount, vehicle, or visitors were already captured earlier in the conversation, Joy should reuse them and only ask for missing or conflicting fields
- if a newly provided field conflicts with an earlier captured field, the latest guest-provided value should be shown back for confirmation before finalization
- if the guest sends more proof or changes field values while `awaiting_authorization_details`, the active case should be updated and the owner should get a concise Telegram update only when the change affects booking certainty or payment review

Why hybrid is preferred:

- low friction for guests who can answer in one message
- resilient when guests reply partially or out of order

### 6. Reuse of Existing Booking and Image Generation

The current system already has valuable downstream logic:

- `nl_parser.py` for structured booking extraction
- `telegram_router.py` for calendar validation, local logging, and document generation
- `image_utils.py` for rendering `temp_receipt.png` and `temp_authorization.png`

Design rule:

- do not create a separate image-generation or booking-finalization system for Messenger payment cases
- instead, build a normalization step that converts collected Messenger payment/form data into the field shape already expected by the existing booking pipeline

Process-boundary rule:

- booking finalization should be owned by one shared Python path, not duplicated separately in the webhook and Telegram bot
- the implementation plan should either extract reusable booking-finalization helpers from `telegram_router.py` or create a shared module that both Telegram and Messenger-triggered flows can call directly
- avoid reusing only temporary filenames as implicit shared state without an owning helper, because both Telegram and Messenger flows may need receipt/authorization generation

Concurrency rule:

- SQLite updates for a payment case should be treated as transactional units
- implementation should assume the webhook process and Telegram owner-command process can update the same case close together
- state transitions must be written so duplicate delivery or near-simultaneous updates do not create duplicate bookings or inconsistent verification state

Important compatibility note:

- the existing pipeline assumes structured fields such as `guest`, `checkin`, `checkout`, `amount`, `vehicle`, `visitors`, and `dp`
- the new Messenger flow should normalize collected data into those same fields before finalization

### 7. Booking Finalization

Once payment is verified and required details are complete:

1. Re-check date availability.
2. If still available, finalize the booking through the existing booking path.
3. Generate receipt and authorization images using the existing templates.
4. Send a final guest confirmation in Messenger.
5. Forward the result and generated artifacts to Telegram if helpful for owner visibility.

If dates were not originally provided:

- `/paid` should not create a booking immediately
- the bot should first collect dates, then continue through the same finalization path

Messaging-window consideration:

- implementation should assume Messenger follow-ups may happen with delay; guest-facing replies after owner verification must stay within allowed Messenger policy for the current thread or degrade gracefully with an owner-facing warning if the platform rejects the send

### 8. Error Handling

Key cases:

- guest claims payment but sends no proof
- proof save fails
- owner sends `/paid` or `/unpaid` on a message that is not mapped to a payment case
- dates become unavailable between payment claim and `/paid`
- guest provides incomplete authorization information
- image generation fails after data collection
- owner sends `/paid` or `/unpaid` on a non-payment forward
- owner verification arrives before proof save succeeds

Behavior rules:

- owner-facing failures should be explicit in Telegram
- guest-facing failures should be polite and action-oriented
- no silent auto-confirmation
- no booking should be created if verification state or required fields are incomplete
- guest-facing text must never expose internal command words like `/paid` or `/unpaid`

### 9. Tests

Add focused tests for:

- payment case creation and state transitions
- proof-of-payment file path generation and persistence
- Telegram `/paid` and `/unpaid` reply parsing
- `/paid` behavior with complete dates, missing dates, and unavailable dates
- idempotent repeated `/paid` and `/unpaid`
- `/paid` and `/unpaid` handled before generic Telegram reply-to-Messenger forwarding
- command-handler coverage so `/paid` and `/unpaid` are not dropped by Telegram command filtering
- hybrid authorization-field completion logic
- normalization into existing booking/image-generation inputs
- regression checks that no guest receives a confirmed booking before owner approval
- guest-proof update behavior on an already-open case

## Open Questions Resolved

- Payment verification is manual: yes
- Owner approval channel: Telegram replies
- Telegram commands: `/paid` and `/unpaid`
- Proof-of-payment storage: local folder under `fb_bot/`
- Post-`/paid` info collection: hybrid flow
- State storage: SQLite
- `/unpaid` can roll a case back to pending only before final booking confirmation

## Implementation Notes for Planning

- The main risk is letting Messenger payment state sprawl across unrelated logic in `fb_webhook.py`
- The implementation plan should isolate payment-case persistence, Telegram owner command handling, Messenger field collection, and booking finalization into separate helpers
- The plan should explicitly reuse the current receipt and authorization generation path instead of reimplementing template filling
