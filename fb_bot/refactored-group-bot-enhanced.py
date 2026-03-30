#!/usr/bin/env python3
"""Telegram bot that listens to group and triggers booking workflow"""
import os
import re
import requests
import subprocess
import sys
import tempfile
import json
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
import db
import booking_conflicts
import telegram_router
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

BASE_DIR = Path(__file__).resolve().parent
ROUTER = BASE_DIR / "telegram_router.py"

WORKFLOW_DIR = BASE_DIR / "temp"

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


async def send_generated_booking_assets(message):
    import time

    current_time = time.time()

    receipt_path = WORKFLOW_DIR / "temp_receipt.png"
    if receipt_path.exists() and (current_time - os.path.getmtime(receipt_path) < 30):
        with open(receipt_path, "rb") as handle:
            await message.reply_photo(photo=handle, caption="🧾 Booking Receipt")

    auth_path = WORKFLOW_DIR / "temp_authorization.png"
    if auth_path.exists() and (current_time - os.path.getmtime(auth_path) < 30):
        with open(auth_path, "rb") as handle:
            await message.reply_photo(photo=handle, caption="📄 Authorization Letter")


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
    if result.get("status") == "forcebook_confirmed":
        await send_generated_booking_assets(update.message)
    await update.message.reply_text(result.get("message", "⚠️ Could not complete /forcebook."))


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
    print(f"DEBUG: Photo received from chat {update.message.chat_id}")
    if not update.message or update.message.chat_id != GROUP_ID:
        print(f"DEBUG: Ignoring photo from unmapped chat {update.message.chat_id}")
        return

    # Only handle photos sent as a reply (to the preview/reminder message) or standalone
    import json, time
    PENDING_FILE = "/tmp/pending_fb_post.json"
    if not os.path.exists(PENDING_FILE):
        print(f"DEBUG: No pending FB post file found at {PENDING_FILE}. Ignoring photo.")
        return  # No pending post, ignore this photo

    try:
        with open(PENDING_FILE) as f:
            pending = json.load(f)
        if time.time() > pending["expiry"]:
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
    os.remove(PENDING_FILE)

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
        
    chat_id = update.message.chat_id
    text = update.message.text or ""
    print(f"DEBUG: Message from {chat_id}: '{text}'", flush=True)

    if chat_id != GROUP_ID:
        print(f"DEBUG: Ignoring message from unauthorized chat {chat_id}", flush=True)
        return
    
    text_lower = text.lower().strip()

    # Booking/check commands can intentionally reply to forwarded FB messages so we can
    # preserve the FB guest metadata in the local booking record.
    reply_source_context = {}
    if update.message.reply_to_message and is_booking_message(text):
        reply_source_context = extract_fb_guest_context(update.message.reply_to_message.text or "")

    # --- Facebook Reply Logic ---
    if update.message.reply_to_message:
        reply_to_text = update.message.reply_to_message.text or ""
        print(f"DEBUG: Reply-To Text Check: '{reply_to_text}'", flush=True)
        fb_guest_id = extract_fb_guest_id(reply_to_text)
        if fb_guest_id and not is_booking_message(text):
            response_text = update.message.text
            print(f"🔄 Forwarding reply to FB Guest {fb_guest_id}", flush=True)
            if send_fb_message(fb_guest_id, response_text):
                try:
                    await update.message.reply_text(f"✅ Sent to Facebook Guest {fb_guest_id}")
                except Exception as e:
                    print(f"DEBUG: Telegram confirm reply failed (FB send may still have worked): {e}", flush=True)
                
                # --- Learning Logic (Permanent & Real-time) ---
                try:
                    # 1. Permanent Memory (Few-Shot)
                    db.save_interaction(reply_to_text, response_text)
                    
                    # 2. Real-time Session Notification (Old Logic)
                    openclaw_bin = os.environ.get("OPENCLAW_BIN", "/home/andre/.npm-global/bin/openclaw")
                    agent_name = os.environ.get("AGENT_NAME", "facebook-guest-bot")
                    learning_msg = f"[Learning Context] Owner Answer: {response_text}"
                    subprocess.Popen(
                        [
                            openclaw_bin, "agent",
                            "--agent", agent_name,
                            "--message", learning_msg,
                            "--session-id", fb_guest_id,
                            "--user", "CK Owner",
                            "--non-interactive"
                        ],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                    print(f"📚 Joy notified & interaction saved for learning (Guest: {fb_guest_id})", flush=True)
                except Exception as e:
                    print(f"DEBUG: Failed to save learning context: {e}")
            else:
                try:
                    await update.message.reply_text("❌ Failed to send to Facebook.")
                except Exception as e:
                    print(f"DEBUG: Telegram failure reply failed: {e}", flush=True)
            return # Don't process further as a booking
        print(
            "DEBUG: Reply to forwarded FB message but no FB ID line matched; not sending to Messenger.",
            flush=True,
        )
        try:
            await update.message.reply_text(
                "⚠️ Could not find an FB ID in the message you replied to. "
                "Reply directly to the bot's forward (the one that shows FB ID: …) and try again."
            )
        except Exception as e:
            print(f"DEBUG: Telegram hint reply failed: {e}", flush=True)
        return

    # Auto-reply toggle logic
    # Match strings like "/bot on", "bot on", "/auto on", etc.
    if any(cmd in text_lower for cmd in ["/auto on", "auto on", "bot on", "/bot on", "ai on", "/ai on"]):
        try:
            with open(BASE_DIR / "auto_reply_state.txt", "w") as f:
                f.write("ON")
            await update.message.reply_text("✅ Facebook Auto-Reply is now ON.\nThe AI will automatically reply to incoming Facebook messages.")
            print("DEBUG: Auto-Reply set to ON", flush=True)
            return
        except Exception as e:
            print(f"ERROR: Failed to write state: {e}", flush=True)
        
    if any(cmd in text_lower for cmd in ["/auto off", "auto off", "bot off", "/bot off", "ai off", "/ai off"]):
        try:
            with open(BASE_DIR / "auto_reply_state.txt", "w") as f:
                f.write("OFF")
            await update.message.reply_text("🛑 Facebook Auto-Reply is now OFF.\nIncoming messages will still be forwarded here, but you must reply manually.")
            print("DEBUG: Auto-Reply set to OFF", flush=True)
            return
        except Exception as e:
            print(f"ERROR: Failed to write state: {e}", flush=True)
    
    # Check for keywords
    if not any(k in text_lower for k in ["pa book", "booking", "mag book", "pa check", "list booking", "summary"]):
        return

    
    # Skip if it's just the help command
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
    
    await update.message.reply_text("🔄 Processing booking...")
    
    try:
        env = os.environ.copy()
        env["CK_ROUTER_MACHINE_READABLE"] = "1"
        if reply_source_context:
            env["CK_FB_CONTEXT_JSON"] = json.dumps(reply_source_context, ensure_ascii=True)
        result = subprocess.run(
            [sys.executable, str(ROUTER), text],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        
        output = result.stdout + result.stderr
        router_payload, clean_output = parse_router_output(output)
        
        if result.returncode == 2 and router_payload and router_payload.get("status") == "conflict":
            await handle_router_conflict(update, context, router_payload)
            return

        if result.returncode == 0 and clean_output.strip():
            await update.message.reply_text(f"✅ {clean_output.strip()}")
            await send_generated_booking_assets(update.message)
        else:
            await update.message.reply_text(clean_output.strip() or "⚠️ Could not process.")
            
    except subprocess.TimeoutExpired:
        await update.message.reply_text("⚠️ Booking timed out.")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Error: {str(e)}")

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f"Error: {context.error}")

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

    # Listen for any text with booking keywords
    text_handler = MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_message
    )
    app.add_handler(text_handler)
    
    app.add_error_handler(error_handler)
    
    print("🤖 Bot started. Listening for 'pa book', 'booking', and photo replies...")
    app.run_polling()

if __name__ == "__main__":
    main()
