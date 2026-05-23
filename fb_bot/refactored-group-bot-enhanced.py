#!/usr/bin/env python3
"""Telegram bot that listens to group and triggers booking workflow"""
import os
import re
import requests
import subprocess
import sys
import tempfile
import json
import asyncio
import random
import time
import uuid
import threading
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
import db
import booking_conflicts
import telegram_router
import fb_webhook
from botpkg import tg_message_handlers
from botpkg import config as app_config
from env_config import load_bot_env_file, require_env_vars

load_bot_env_file()
require_env_vars(
    ["BOT_TOKEN", "FB_PAGE_ACCESS_TOKEN"],
    context_name="refactored-group-bot-enhanced",
)

# Config
BOT_TOKEN = os.environ.get("BOT_TOKEN")
GROUP_ID = int(os.environ.get("TELEGRAM_GROUP_ID", os.environ.get("GROUP_ID", "0")))
OWNER_TELEGRAM_ID = int(os.environ.get("OWNER_TELEGRAM_ID", "0") or "0")
# Token for Facebook API
FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN")

BASE_DIR = app_config.BASE_DIR
ROUTER = BASE_DIR / "telegram_router.py"

WORKFLOW_DIR = app_config.WORKFLOW_DIR
HEARTBEAT_FILE = app_config.HEARTBEAT_FILE

NETWORK_ERROR_MARKERS = (
    "connecterror",
    "networkerror",
    "all connection attempts failed",
)
NETWORK_WARN_THROTTLE_SEC = app_config.TELEGRAM_NETWORK_WARN_THROTTLE_SEC
POLL_RETRY_BASE_SEC = app_config.TELEGRAM_POLL_RETRY_BASE_SEC
POLL_RETRY_MAX_SEC = app_config.TELEGRAM_POLL_RETRY_MAX_SEC
HEARTBEAT_KEEPALIVE_SEC = int(os.environ.get("TG_HEARTBEAT_KEEPALIVE_SEC", "30") or "30")

_network_warn_last_ts = 0.0
_network_warn_suppressed = 0


def is_network_error_message(msg: str) -> bool:
    low = (msg or "").lower()
    return any(marker in low for marker in NETWORK_ERROR_MARKERS)


def log_network_warning(prefix: str, msg: str):
    global _network_warn_last_ts, _network_warn_suppressed
    now = time.time()
    elapsed = now - _network_warn_last_ts
    if _network_warn_last_ts > 0 and elapsed < NETWORK_WARN_THROTTLE_SEC:
        _network_warn_suppressed += 1
        return
    if _network_warn_suppressed:
        print(
            f"{prefix}_SUMMARY: suppressed={_network_warn_suppressed} within_throttle={NETWORK_WARN_THROTTLE_SEC}s",
            flush=True,
        )
        _network_warn_suppressed = 0
    print(f"{prefix}: {msg}", flush=True)
    _network_warn_last_ts = now


def write_heartbeat(tag: str):
    try:
        WORKFLOW_DIR.mkdir(parents=True, exist_ok=True)
        HEARTBEAT_FILE.write_text(f"{int(time.time())}|{tag}\n")
    except Exception as exc:
        print(f"WARN_HEARTBEAT_WRITE: {exc}", flush=True)

def heartbeat_keepalive_loop(stop_event: threading.Event):
    interval = max(5, HEARTBEAT_KEEPALIVE_SEC)
    while not stop_event.wait(interval):
        write_heartbeat("polling_alive")


def compute_poll_retry_sleep(retry_count: int) -> tuple[float, float, float]:
    exp = min(max(retry_count - 1, 0), 6)
    backoff = min(POLL_RETRY_MAX_SEC, POLL_RETRY_BASE_SEC * (2 ** exp))
    jitter = random.uniform(0, min(3.0, backoff * 0.2))
    return backoff, jitter, backoff + jitter


# Match FB guest PSID in forwarded Telegram text (plain, emoji, or legacy Markdown).
# Use [ \t] (not \s) between FB and ID so newlines cannot sneak into the match.
_FB_GUEST_ID_RE = re.compile(
    r"(?:🆔[ \t]*)?(?:\*\*)?[ \t]*FB[ \t]*ID[ \t]*(?:\*\*)?[ \t]*:[ \t]*(\d+)",
    re.IGNORECASE | re.MULTILINE,
)
_FB_GUEST_NAME_RE = re.compile(
    r"(?:👤[ \t]*)?(?:\*\*)?[ \t]*FB[ \t]*NAME[ \t]*(?:\*\*)?[ \t]*:[ \t]*(.+)",
    re.IGNORECASE | re.MULTILINE,
)


def extract_fb_guest_id(reply_to_text: str) -> str | None:
    """Return the Facebook guest PSID from a forwarded-owner message, or None."""
    if not reply_to_text:
        return None
    m = _FB_GUEST_ID_RE.search(reply_to_text)
    if m:
        return m.group(1)
    # Line-by-line fallback (avoids edge cases with long multiline bodies).
    for line in reply_to_text.splitlines():
        m = _FB_GUEST_ID_RE.match(line.strip())
        if m:
            return m.group(1)
    return None


def extract_fb_guest_name(reply_to_text: str) -> str | None:
    if not reply_to_text:
        return None
    match = _FB_GUEST_NAME_RE.search(reply_to_text)
    if match:
        return match.group(1).strip()
    for line in reply_to_text.splitlines():
        match = _FB_GUEST_NAME_RE.match(line.strip())
        if match:
            return match.group(1).strip()
    return None


def extract_fb_guest_context(reply_to_text: str) -> dict:
    return {
        "fb_id": extract_fb_guest_id(reply_to_text) or "",
        "fb_name": extract_fb_guest_name(reply_to_text) or "",
    }


def is_booking_message(text: str) -> bool:
    text_lower = (text or "").lower().strip()
    return any(k in text_lower for k in ["pa book", "booking", "mag book", "pa check", "list booking", "summary"])


def is_owner(update: Update) -> bool:
    if OWNER_TELEGRAM_ID <= 0:
        return False
    user = update.effective_user
    return bool(user and user.id == OWNER_TELEGRAM_ID)


async def process_fb_reply_if_any(update: Update, text: str) -> bool:
    """If owner replies to a forwarded FB thread, relay that reply back to Facebook."""
    if not update.message or not update.message.reply_to_message:
        return False

    replied_text = update.message.reply_to_message.text or ""
    fb_guest_id = extract_fb_guest_id(replied_text)
    if not fb_guest_id:
        return False

    outbound = (text or "").strip()
    if not outbound:
        await update.message.reply_text("⚠️ Empty reply. Please type a message to send to the guest.")
        return True

    ok = send_fb_message(fb_guest_id, outbound)
    if ok:
        await update.message.reply_text("✅ Sent to Facebook guest.")
    else:
        await update.message.reply_text("❌ Failed to send to Facebook guest. Check logs.")
    return True


def parse_router_output(output: str):
    payload = None
    clean_lines = []
    for line in output.splitlines():
        if line.startswith(telegram_router.ROUTER_JSON_PREFIX):
            raw = line[len(telegram_router.ROUTER_JSON_PREFIX):]
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                pass
            continue
        clean_lines.append(line)
    clean_output = "\n".join(clean_lines).strip()
    return payload, clean_output


def _mark_fb_lead_booked_from_router_payload(router_payload: dict) -> tuple[bool, str]:
    try:
        if not isinstance(router_payload, dict):
            return False, "no_payload"

        status = str(router_payload.get("status") or "").lower()
        if status not in {"booked", "booked_local", "ok", "success", "forcebook_confirmed"}:
            return False, f"status={status or 'n/a'}"

        booking_data = router_payload.get("booking_data") if isinstance(router_payload.get("booking_data"), dict) else {}
        fb_id = str(booking_data.get("fb_id") or "").strip()
        if not fb_id:
            return False, "missing_fb_id"

        changed = fb_webhook.mark_lead_booked(fb_id)
        return changed, f"fb_id={fb_id}"
    except Exception as e:
        return False, f"error={e}"


async def send_generated_booking_assets(message, asset_paths=None):
    import time

    current_time = time.time()

    def _resolve(path_str, fallback_name):
        if path_str:
            return Path(path_str)
        return WORKFLOW_DIR / fallback_name

    async def _send_media_with_retry(path_obj: Path, caption: str):
        last_err = None
        for attempt in range(1, 4):
            try:
                with open(path_obj, "rb") as handle:
                    await message.reply_photo(
                        photo=handle,
                        caption=caption,
                        connect_timeout=20,
                        read_timeout=60,
                        write_timeout=60,
                        pool_timeout=60,
                    )
                print(
                    "BOOKING_ASSET_SEND_OK path=%s mode=photo attempt=%s" % (path_obj, attempt),
                    flush=True,
                )
                return
            except Exception as e:
                last_err = e
                print(
                    "BOOKING_ASSET_SEND_RETRY path=%s mode=photo attempt=%s error=%s" % (path_obj, attempt, e),
                    flush=True,
                )
                await asyncio.sleep(min(2 * attempt, 5))

        try:
            with open(path_obj, "rb") as handle:
                await message.reply_document(
                    document=handle,
                    caption=caption,
                    connect_timeout=20,
                    read_timeout=60,
                    write_timeout=60,
                    pool_timeout=60,
                )
            print(
                "BOOKING_ASSET_SEND_OK path=%s mode=document" % (path_obj,),
                flush=True,
            )
            return
        except Exception as e:
            print(
                "BOOKING_ASSET_SEND_FAIL path=%s mode=document error=%s" % (path_obj, e),
                flush=True,
            )
            raise RuntimeError("Could not send %s: %s / fallback: %s" % (path_obj.name, last_err, e))

    auth_path = _resolve((asset_paths or {}).get("authorization_path") if isinstance(asset_paths, dict) else None, "temp_authorization.png")
    if auth_path.exists() and (asset_paths is not None or (current_time - os.path.getmtime(auth_path) < 30)):
        await _send_media_with_retry(auth_path, "📄 Authorization Letter")

    receipt_path = _resolve((asset_paths or {}).get("receipt_path") if isinstance(asset_paths, dict) else None, "temp_receipt.png")
    if receipt_path.exists() and (asset_paths is not None or (current_time - os.path.getmtime(receipt_path) < 30)):
        await _send_media_with_retry(receipt_path, "🧾 Booking Receipt")
async def handle_router_conflict(update: Update, context: ContextTypes.DEFAULT_TYPE, conflict_result: dict):
    sent = await update.message.reply_text(conflict_result["owner_message"])
    booking_conflicts.create_pending_conflict(
        chat_id=sent.chat_id,
        bot_message_id=sent.message_id,
        from_user_id=update.effective_user.id if update.effective_user else None,
        original_text=update.message.text or "",
        parsed_booking=conflict_result.get("parsed_booking") or {},
        next_available=conflict_result.get("next_available") or {},
    )
    return sent


def get_replied_conflict(update: Update, include_resolved=False):
    if not update.message or not update.message.reply_to_message:
        return None
    return booking_conflicts.get_pending_conflict(
        update.message.chat_id,
        update.message.reply_to_message.message_id,
        include_resolved=include_resolved,
    )


async def handle_forcebook_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or update.message.chat_id != GROUP_ID:
        return
    if not is_owner(update):
        await update.message.reply_text("⚠️ /forcebook is owner only.")
        return
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ Reply to the conflict message you want to forcebook.")
        return

    result = telegram_router.forcebook_pending_conflict(
        update.message.chat_id,
        update.message.reply_to_message.message_id,
    )
    await update.message.reply_text(result.get("message", "⚠️ Could not complete /forcebook."))
    if result.get("status") == "forcebook_confirmed":
        try:
            await send_generated_booking_assets(update.message, result.get("asset_paths"))
        except Exception as e:
            await update.message.reply_text(f"⚠️ Forcebook saved, but sending images failed: {e}")


async def handle_voidforcebook_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or update.message.chat_id != GROUP_ID:
        return
    if not is_owner(update):
        await update.message.reply_text("⚠️ /voidforcebook is owner only.")
        return
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ Reply to the conflict message that was forcebooked.")
        return

    conflict = get_replied_conflict(update, include_resolved=True)
    if not conflict or conflict["status"] != booking_conflicts.FORCEBOOK_CONFIRMED:
        await update.message.reply_text("⚠️ No forcebooked conflict was found for that reply target.")
        return
    result = telegram_router.void_forcebook_override(
        conflict["parsed_booking"],
        source_conflict_chat_id=update.message.chat_id,
        source_conflict_message_id=update.message.reply_to_message.message_id,
    )
    await update.message.reply_text(result.get("message", "⚠️ Could not void that forcebook override."))


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle photo messages — if a pending FB post exists, use the photo for it."""
    write_heartbeat("photo_received")
    print(f"DEBUG: Photo received from chat {update.message.chat_id}")
    if not update.message or update.message.chat_id != GROUP_ID:
        print(f"DEBUG: Ignoring photo from unmapped chat {update.message.chat_id}")
        return

    # Only handle photos sent as a reply (to the preview/reminder message) or standalone
    import json, time
    pending_file = app_config.PENDING_FB_POST_PATH
    if not pending_file.exists():
        print(f"DEBUG: No pending FB post file found at {pending_file}. Ignoring photo.")
        return  # No pending post, ignore this photo

    try:
        with open(pending_file) as f:
            pending = json.load(f)
        if time.time() > pending["expiry"]:
            pending_file.unlink(missing_ok=True)
            await update.message.reply_text("⏰ The 2-hour window for your Facebook post has already expired. I'll auto-post with a saved photo.")
            return
    except Exception as e:
        print(f"DEBUG: Error loading pending file: {e}")
        return

    await update.message.reply_text("📸 Got your photo! Analyzing it with AI and posting to Facebook...")

    # Download the photo (largest size)
    photo = update.message.photo[-1]
    tg_file = await context.bot.get_file(photo.file_id)

    # Save to a temp file
    suffix = ".jpg"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = tmp.name
    await tg_file.download_to_drive(tmp_path)

    # Import fb_poster utilities
    sys.path.insert(0, str(BASE_DIR))
    import fb_poster

    # Get weather and availability for context
    weather = fb_poster.get_baguio_weather()
    availability = fb_poster.get_availability_summary()

    # Try AI captioning first
    caption = fb_poster.generate_caption_from_image(tmp_path, availability, weather)
    if not caption:
        # Fall back to the original template-based message
        caption = pending["message_text"]

    # Post to Facebook with the user's photo
    success = fb_poster.post_to_facebook_with_file(caption, tmp_path)

    # Clean up
    os.remove(tmp_path)
    pending_file.unlink(missing_ok=True)

    if success:
        await update.message.reply_text(
            "✅ Posted to Facebook with your photo!\n\n"
            f"📝 Caption used:\n{caption}"
        )
    else:
        await update.message.reply_text("❌ Failed to post to Facebook. Check the logs.")




async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle messages with 'pa book' or 'booking' or FB replies"""
    if not update.message:
        return
    write_heartbeat("message_received")

    chat_id = update.message.chat_id
    text = update.message.text or ""
    run_id = uuid.uuid4().hex[:12]
    print(f"DEBUG: Message from {chat_id}: '{text}' run_id={run_id}", flush=True)

    if chat_id != GROUP_ID:
        print(f"DEBUG: Ignoring message from unauthorized chat {chat_id}", flush=True)
        return

    text, text_lower, dry_run = tg_message_handlers.parse_dry_run(text)
    reply_source_context = tg_message_handlers.build_reply_source_context(
        update,
        text,
        is_booking_message_fn=is_booking_message,
        extract_fb_guest_context_fn=extract_fb_guest_context,
    )

    if await process_fb_reply_if_any(update, text):
        return

    if await tg_message_handlers.handle_status_or_help(text_lower, update, BASE_DIR):
        return

    if await tg_message_handlers.handle_auto_reply_toggle(text_lower, update, BASE_DIR):
        return

    if not any(k in text_lower for k in ["pa book", "booking", "mag book", "pa check", "list booking", "summary"]):
        return

    if text_lower in ["booking", "pa book", "pa check"]:
        await update.message.reply_text("""📝 CK Transient Inn Booking

Examples:
pa book John April 1 April 3 5000
pa book 5000 John April 1-3 Toyota_ABC123 alice;bob 1000

🔍 Check Calendar:
pa check today
pa list bookings this week
pa summary March 2026

Date formats: today, tomorrow, march 12, 2026-04-01""")
        return

    await tg_message_handlers.run_booking_router(
        update,
        context,
        chat_id,
        text,
        dry_run,
        reply_source_context,
        run_id=run_id,
        router_path=ROUTER,
        parse_router_output_fn=parse_router_output,
        handle_router_conflict_fn=handle_router_conflict,
        send_generated_booking_assets_fn=send_generated_booking_assets,
        mark_booked_from_router_payload_fn=_mark_fb_lead_booked_from_router_payload,
    )

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    err = context.error
    msg = str(err)
    if is_network_error_message(msg):
        log_network_warning("WARN_TELEGRAM_NETWORK", msg)
    else:
        print(f"ERROR_TELEGRAM_HANDLER: {msg}", flush=True)

def send_fb_message(recipient_id, message_text):
    """Sends a message back to the Facebook user via Graph API."""
    url = f"https://graph.facebook.com/v21.0/me/messages?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": message_text}
    }
    try:
        response = requests.post(url, json=payload, timeout=30)
        res_data = response.json()
        if response.status_code == 200:
            print(f"✅ Successfully forwarded message to FB Guest {recipient_id}")
            return True
        else:
            print(f"❌ FB API Error (Status {response.status_code}): {res_data}")
            return False
    except Exception as e:
        print(f"Error sending FB message: {e}")
        return False

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Listen for photos (FB poster photo reply)
    photo_handler = MessageHandler(
        filters.PHOTO & ~filters.COMMAND,
        handle_photo
    )
    app.add_handler(photo_handler)

    app.add_handler(CommandHandler("forcebook", handle_forcebook_command))
    app.add_handler(CommandHandler("voidforcebook", handle_voidforcebook_command))
    app.add_handler(CommandHandler("cancelforcebooking", handle_voidforcebook_command))
    app.add_handler(CommandHandler("cancelfrocebooking", handle_voidforcebook_command))
    app.add_handler(CommandHandler("cancelforcebook", handle_voidforcebook_command))

    # Listen for any text with booking keywords
    text_handler = MessageHandler(
        filters.TEXT,
        handle_message
    )
    app.add_handler(text_handler)

    app.add_error_handler(error_handler)

    print("🤖 Bot started. Listening for 'pa book', 'booking', and photo replies...")
    print(
        f"INFO_TELEGRAM_RETRY_POLICY: base={POLL_RETRY_BASE_SEC}s max={POLL_RETRY_MAX_SEC}s warn_throttle={NETWORK_WARN_THROTTLE_SEC}s",
        flush=True,
    )
    retry_count = 0
    while True:
        keepalive_stop = threading.Event()
        keepalive_thread = threading.Thread(
            target=heartbeat_keepalive_loop,
            args=(keepalive_stop,),
            daemon=True,
            name="tg-heartbeat-keepalive",
        )
        keepalive_thread.start()
        try:
            write_heartbeat("polling_start")
            app.run_polling(bootstrap_retries=10, close_loop=False)
            if retry_count:
                print(f"INFO_TELEGRAM_POLLING_RECOVERED: retries_before_recovery={retry_count}", flush=True)
            keepalive_stop.set()
            keepalive_thread.join(timeout=1.0)
            break
        except Exception as e:
            msg = str(e)
            if is_network_error_message(msg):
                retry_count += 1
                backoff, jitter, sleep_s = compute_poll_retry_sleep(retry_count)
                write_heartbeat("polling_network_retry")
                log_network_warning(
                    "WARN_TELEGRAM_POLLING_RETRY",
                    f"{msg} | retry={retry_count} sleep={sleep_s:.1f}s",
                )
                keepalive_stop.set()
                keepalive_thread.join(timeout=1.0)
                time.sleep(sleep_s)
                continue
            keepalive_stop.set()
            keepalive_thread.join(timeout=1.0)
            raise

if __name__ == "__main__":
    main()
