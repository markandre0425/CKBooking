from flask import Flask, request
import requests
import os
import json
import csv
from pathlib import Path
import google_calendar_utils as cal
from datetime import datetime, timedelta
import pytz

manila_tz = pytz.timezone('Asia/Manila')

# CONFIGURATION
# User needs to fill these from Facebook Developer Portal
FB_PAGE_ACCESS_TOKEN = os.getenv("FB_PAGE_ACCESS_TOKEN", "EAANrOEcnEzwBRJDyQmZCZAMgASu9XP9OPZC6XZBTf4VMiUBZCcCijUG09gjDssPHUapBbVhZCcR7hy1R23Tvo026BMasYgwQvviZASKsPu4LnmnwJux0m7Ewvs3rcAmIHDNyZBO6bfREVuPrXD5iEJRdkB9pZBWZCoAmvzdaiCGthcmgMDrB4sTxaerSIgM19c4sSLdQQ0CHovK94x7ZAiY4JWLZBiAZD")
FB_VERIFY_TOKEN = "my_custom_verify_token_123"
# The Telegram Bot Token we already use
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8283654864:AAEqybbruyDKx8KiTVGSWFz6WFZVmpZnN4s") 
# Owner's Telegram Chat ID to forward messages to (The Group ID)
OWNER_TELEGRAM_ID = os.getenv("OWNER_TELEGRAM_ID", "-1003596103567")

# OpenClaw Agent Config
OPENCLAW_BIN = "/home/andre/.npm-global/bin/openclaw"
AGENT_NAME = "facebook-guest-bot"
WEATHER_API_KEY = "8a3661adb4094f9697a91840a96c0199"

app = Flask(__name__)
print("🚀 FB Webhook Script Initialized!", flush=True)

# Memory to keep track of processed events (Deduplication)
processed_events = set()
# Memory to keep track of Dify conversation IDs per FB sender
conversation_ids = {}

def get_fb_user_name(user_id):
    """Fetches the guest's name from Facebook Graph API."""
    url = f"https://graph.facebook.com/v21.0/{user_id}?fields=name&access_token={FB_PAGE_ACCESS_TOKEN}"
    try:
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            return res.json().get("name", f"Guest {user_id}")
        return f"Guest {user_id}"
    except:
        return f"Guest {user_id}"

def get_baguio_weather():
    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?q=Baguio,PH&appid={WEATHER_API_KEY}&units=metric"
        res = requests.get(url, timeout=5)
        data = res.json()
        temp = round(data["main"]["temp"])
        desc = data["weather"][0]["description"]
        return f"{temp}°C, {desc}"
    except:
        return "Weather data unavailable"

def get_booking_context():
    # Note: The OpenClaw agent now uses its own 'guest-booking-skill'
    # which calls google_calendar_utils directly. This function
    # is now mainly for weather or high-level context if needed.
    weather = get_baguio_weather()
    return f"Current Baguio Weather: {weather}"

def get_static_response(query):
    """Answers common questions for FREE using keywords."""
    q = query.lower()
    
    # If they are asking about availability or booking specifically, let AI handle it
    if any(k in q for k in ["available", "book", "reserve", "date", "march", "april", "may", "june", "july", "aug", "sept", "oct", "nov", "dec", "jan", "feb"]):
        return None

    # 1. Price / Rates
    if any(k in query.lower() for k in ["magkano", "how much", "rate", "price", "hm"]):
        return "Our rates are:\n- ₱1,500 on regular weekdays\n- ₱1,800 on weekends, holidays, and peak season. \nThat's the base rate for 2 guests. 2 nights minimum stay required."
    
    # 2. Location
    if any(k in q for k in ["saan", "location", "address", "map", "nasaan", "papunta"]):
        return "We're over at The Courtyards Condominium, Unit 4-224, Leonilla Hill. It's in Baguio City, just about 3km from the city center. We're also very near Botanical Garden, Camp John Hay, and Bell Church!"
    
    # 3. Times
    if any(k in q for k in ["check in", "check out", "oras", "time"]):
        return "Normal check-in is at 2:00 PM. For check-out, we ask guests to be ready by 11:00 AM."
    
    # 4. Capacity / Pax
    if any(k in q for k in ["ilan", "pax", "capacity", "kasya", "person"]):
        return "The unit is perfect for 2 to 4 people. It's a 1-Bedroom setup with a nice bonding corner in the living area."
    
    # 5. Amenities & Smoking
    if any(k in q for k in ["amenities", "features", "mayroon", "gamit", "wifi", "cooking", "kitchen"]):
        return "You'll have everything you need: Hot/Cold Shower, fast Wi-Fi, and a fully equipped kitchen. We also have a bonding corner with games. Parking is inside the compound, too."

    if any(k in q for k in ["smoke", "smoking", "yosi", "sigarilyo", "hitit", "vape"]):
        return "Smoking and vaping are allowed only at a designated area at B2, right beside the motorcycle parking. Please keep the unit smoke-free and vape-free!"

    # 6. Booking Redirect
    if any(k in q for k in ["book", "reserve", "magpareserba", "pareserba", "confirm"]):
        return "Actually, you can book directly on our website to lock in your dates! 🏠✨\n👉 https://cktransientinn.tech\n\nI've also notified the owner so they can assist you right here in the chat if you prefer."

    return None # Fallback to AI

import subprocess
import re

# CLI output lines that should never be relayed to a guest
_OPENCLAW_NOISE = ('OpenClaw', '[plugins]', '[lcm] ')
_OPENCLAW_SPINNERS = ('🦞', '◇', '◑', '◓', '◐')

def _clean_openclaw_output(raw: str) -> str:
    """Strip ANSI codes and CLI noise from OpenClaw stdout."""
    clean = re.sub(r'\x1B\[[0-9;]*[mK]', '', raw)
    lines = [
        l for l in clean.split('\n')
        if not any(noise in l for noise in _OPENCLAW_NOISE)
        and not any(l.strip().startswith(s) for s in _OPENCLAW_SPINNERS)
    ]
    return '\n'.join(lines).strip()

def get_ai_response(sender_id, sender_name, query):
    """Calls the OpenClaw guest bot agent and returns the clean text reply."""
    try:
        cmd = [
            OPENCLAW_BIN, "agent",
            "--agent", AGENT_NAME,
            "--message", f"Facebook Guest Inquiry\nGuest: {sender_name}\nMessage: {query}",
            "--session-id", sender_id,
        ]

        print(f"DEBUG: Triggering OpenClaw for {sender_name}: {query}", flush=True)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)

        if result.returncode != 0:
            # OpenClaw sometimes exits with SIGABRT (-6) even after a successful reply.
            # Prioritize stdout: if there's content, use it. Only fail if stdout is empty.
            if not result.stdout.strip():
                print(f"OpenClaw Error (exit {result.returncode}): stderr={repr(result.stderr[:300])}", flush=True)
                return None
            print(f"DEBUG: OpenClaw exited {result.returncode} but stdout has content — using it.", flush=True)

        raw = result.stdout.strip()
        if not raw:
            print("OpenClaw returned empty output.", flush=True)
            return None

        text = _clean_openclaw_output(raw)
        print(f"DEBUG: Joy replied: {text[:120]}", flush=True)
        return text or "I'm sorry, I couldn't process that right now."

    except Exception as e:
        print(f"OpenClaw Exception: {e}", flush=True)
        return None

def send_fb_message(recipient_id, text):
    url = f"https://graph.facebook.com/v21.0/me/messages?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {"recipient": {"id": recipient_id}, "message": {"text": text}}
    try:
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            print(f"❌ FB Message Error (Status {res.status_code}): {res.text}", flush=True)
        else:
            print(f"✅ Successfully sent message to FB Guest {recipient_id}", flush=True)
    except Exception as e:
        print(f"❌ Error sending FB message: {e}", flush=True)

def send_fb_image(recipient_id, image_url):
    """Sends an image attachment to Facebook Messenger."""
    url = f"https://graph.facebook.com/v21.0/me/messages?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {
        "recipient": {"id": recipient_id},
        "message": {
            "attachment": {
                "type": "image",
                "payload": {"url": image_url, "is_reusable": True}
            }
        }
    }
    try:
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            print(f"❌ FB Image Error: {res.text}", flush=True)
    except Exception as e:
        print(f"❌ Error sending image: {e}", flush=True)

def reply_to_comment(comment_id, message_text):
    """Replies directly to a Facebook Page comment."""
    url = f"https://graph.facebook.com/v21.0/{comment_id}/comments?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {"message": message_text}
    try:
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            print(f"❌ FB Comment Reply Error: {res.text}", flush=True)
        else:
            print(f"✅ Replied to comment {comment_id}", flush=True)
    except Exception as e:
        print(f"❌ Error replying to comment: {e}", flush=True)

def private_reply_to_comment(comment_id, message_text):
    """Sends a private message reply to a Facebook Page comment."""
    url = f"https://graph.facebook.com/v21.0/me/messages?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {
        "recipient": {"comment_id": comment_id},
        "message": {"text": message_text}
    }
    try:
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            print(f"❌ FB Private Reply Error: {res.text}", flush=True)
        else:
            print(f"✅ Private replied to comment {comment_id}", flush=True)
    except Exception as e:
        print(f"❌ Error private replying to comment: {e}", flush=True)

@app.route('/webhook', methods=['GET'])
def verify():
    # Facebook Webhook verification
    if request.args.get("hub.mode") == "subscribe" and request.args.get("hub.challenge"):
        if not request.args.get("hub.verify_token") == FB_VERIFY_TOKEN:
            return "Verification token mismatch", 403
        return request.args["hub.challenge"], 200
    return "Hello FB Webhook", 200

@app.route('/webhook', methods=['POST'])
def webhook():
    data = request.json
    print(f"DEBUG: Received POST data: {json.dumps(data)}", flush=True) # Uncomment if debugging
    
    if data and data.get("object") == "page":
        for entry in data["entry"]:
            for messaging_event in entry.get("messaging", []):
                if messaging_event.get("message"):
                    # Check for unique Message ID (mid) for Deduplication
                    mid = messaging_event["message"].get("mid")
                    if mid and mid in processed_events:
                        continue
                    if mid:
                        processed_events.add(mid)
                        if len(processed_events) > 1000: processed_events.clear()

                    sender_id = messaging_event["sender"]["id"]
                    sender_name = get_fb_user_name(sender_id)
                    message_text = messaging_event["message"].get("text")
                    attachments = messaging_event["message"].get("attachments")
                    
                    # 1. Handle Text Messages
                    if message_text:
                        print(f"📩 FB message from {sender_name} ({sender_id}): {message_text}", flush=True)
                        
                        # Detect Booking Intent for Telegram Flagging
                        is_booking_intent = any(k in message_text.lower() for k in ["book", "reserve", "magpareserba", "confirm", "bayad", "payment"])
                        
                        # Check Auto-Reply State
                        auto_reply_enabled = False # Default is OFF
                        try:
                            with open("/home/andre/CKBOOKING/auto_reply_state.txt", "r") as f:
                                if "ON" in f.read().upper():
                                    auto_reply_enabled = True
                        except FileNotFoundError:
                            pass

                        answer = None
                        if auto_reply_enabled:
                            # A. Try Free Static Filter
                            answer = get_static_response(message_text)
                            source = "Static Filter"
                            
                            # B. If no static match, try Dify AI
                            if not answer:
                                answer = get_ai_response(sender_id, sender_name, message_text)
                                source = "OpenClaw AI"

                        
                        # C. Forward to Telegram
                        header = "🔥 BOOKING INTENT! 🔥\n" if is_booking_intent else ""
                        forward_text = f"{header}{message_text}"
                        if answer:
                            forward_text += f"\n\n🤖 [{source} Reply]:\n{answer}"
                        
                        forward_to_telegram(sender_id, forward_text, sender_name)
                        
                        # D. Send response back to Facebook
                        if answer:
                            send_fb_message(sender_id, answer)
                            
                            # E. If it's a payment query, send the QR Code
                            if any(k in message_text.lower() for k in ["bayad", "payment", "gcash", "qr code", "how to pay", "saan magbabayad"]):
                                qr_page_url = "https://www.cktransientinn.tech/payment.html"
                                qr_img_url = "https://www.cktransientinn.tech/payment_qr.jpeg"
                                send_fb_message(sender_id, f"You can view and scan our payment QR code here: {qr_page_url}")
                                send_fb_image(sender_id, qr_img_url)

                    # 2. Handle Attachments (Receipts/Images)
                    if attachments:
                        for attachment in attachments:
                            if attachment.get("type") == "image":
                                img_url = attachment.get("payload", {}).get("url")
                                if img_url:
                                    print(f"📸 FB Image from {sender_name} ({sender_id}): {img_url}", flush=True)
                                    forward_to_telegram(sender_id, f"📸 [RECEIPT/IMAGE ATTACHED]\n{img_url}", sender_name)

            # 3. Handle Feed Events (Comments)
            for changes_event in entry.get("changes", []):
                value = changes_event.get("value", {})
                item = value.get("item")
                verb = value.get("verb")
                field = changes_event.get("field")
                
                print(f"DEBUG: Change detected - Field: {field}, Item: {item}, Verb: {verb}", flush=True)
                if item == "comment" and verb == "add":
                    comment_id = value.get("comment_id")
                    message_text = value.get("message", "")
                    from_id = value.get("from", {}).get("id")
                    from_name = value.get("from", {}).get("name", "Unknown")
                    post_id = value.get("post_id")
                    
                    # Prevent endless loop (DON'T reply to the page's own comments)
                    # We can use the Page ID to stop it. We don't have the explicit Page ID here,
                    # but usually, if 'from_id' is the Page ID, we should skip.
                    # As a shortcut, if we assume the user asks questions, we proceed.
                    if from_name.lower() == "ck transient inn":
                        continue
                        
                    print(f"💬 FB Comment from {from_name}: {message_text}", flush=True)
                    
                    # Store deduplication to prevent double replying
                    if comment_id in processed_events:
                        continue
                    processed_events.add(comment_id)
                    
                    # Check for keywords
                    qs = message_text.lower()
                    
                    if any(k in qs for k in ["taho", "coffee", "market", "cafe", "hot chocolate", "strawberry"]):
                        # Engagement Prompt Auto-Reply (Promo Code)
                        forward_to_telegram(from_id, f"💬 **ENGAGEMENT COMMENT from {from_name}**:\n\"{message_text}\"", from_name)
                        
                        public_reply = f"Great choice, {from_name}! 😉 We just sent you a secret surprise in your private messages. Check your Message Requests! 🎁"
                        reply_to_comment(comment_id, public_reply)
                        
                        private_reply = "Hi there! 👋 Thanks for joining our fun poll on the Page!\n\nAs a thank you, here is a secret 10% discount promo code just for you: *SECRET10* 🎁\n\nYou can use it when you book directly on our website: https://cktransientinn.tech\n\nHope to host you in Baguio soon! 🌲"
                        private_reply_to_comment(comment_id, private_reply)
                        
                    elif any(k in qs for k in ["how much", "hm", "price", "magkano", "available", "rates", "kano", "details"]):
                        # Standard Pricing Auto-Reply
                        forward_to_telegram(from_id, f"💬 **INQUIRY COMMENT from {from_name}**:\n\"{message_text}\"", from_name)
                        
                        public_reply = f"Hi {from_name}! We've sent you a private message containing our rates and availability. Please check your Message Requests! 🏠✨"
                        reply_to_comment(comment_id, public_reply)
                        
                        private_reply = "Hi there! 👋 Thanks for commenting on our post.\n\nYou can view our rates, check live date availability, and book directly here: https://cktransientinn.tech or message me here\n\nHow can I help you today?"
                        private_reply_to_comment(comment_id, private_reply)
                        
    else:
        print(f"DEBUG: Received unknown POST object: {data.get('object') if data else 'No Data'}", flush=True)
                        
    return "OK", 200

def forward_to_telegram(fb_id, text, name="Guest"):
    """Forwards the FB message to the owner's Telegram with a Reply-To hint."""
    if not TELEGRAM_BOT_TOKEN or not OWNER_TELEGRAM_ID:
        print("❌ Error: Telegram env vars not set for FB forwarding.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": OWNER_TELEGRAM_ID,
        "text": f"👤 [Facebook Guest: {name} ({fb_id})]:\n\n{text}\n\n---\n💡 Reply to this message to send back to Facebook."
    }
    try:
        requests.post(url, json=payload)
    except Exception as e:
        print(f"Error forwarding to Telegram: {e}")

if __name__ == '__main__':
    # Run on port 5000 or whatever is open
    app.run(port=5001, host='0.0.0.0')
