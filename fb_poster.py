#!/usr/bin/env python3
"""
fb_poster.py — Smart Facebook Poster with Telegram Preview & AI Vision Captioning

Flow:
  1. `python3 fb_poster.py`
     → Generates post text, sends a Telegram preview to the group
     → Saves pending post to /tmp/pending_fb_post.json with a 2-hour expiry
     → Cron also schedules --remind and --post-pending calls

  2. `python3 fb_poster.py --remind`
     → Sends a reminder to Telegram ("Still waiting for your photo...")
     → Only runs if a pending post exists and hasn't expired yet

  3. `python3 fb_poster.py --post-pending`
     → If no photo was provided and 2 hours have passed, posts with a random saved photo
"""

import requests
import random
import os
import sys
import json
import time
import subprocess
from datetime import datetime, timedelta
import google_calendar_utils as cal

# ── CONFIG ──────────────────────────────────────────────────────────────────
FB_PAGE_ACCESS_TOKEN = "EAANrOEcnEzwBRJDyQmZCZAMgASu9XP9OPZC6XZBTf4VMiUBZCcCijUG09gjDssPHUapBbVhZCcR7hy1R23Tvo026BMasYgwQvviZASKsPu4LnmnwJux0m7Ewvs3rcAmIHDNyZBO6bfREVuPrXD5iEJRdkB9pZBWZCoAmvzdaiCGthcmgMDrB4sTxaerSIgM19c4sSLdQQ0CHovK94x7ZAiY4JWLZBiAZD"
WEATHER_API_KEY = "8a3661adb4094f9697a91840a96c0199"
BOT_TOKEN = "8283654864:AAEqybbruyDKx8KiTVGSWFz6WFZVmpZnN4s"
GROUP_ID = -1003596103567
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyCs6ayfiXUUTBU2R01aReQe5hc4-oUkZS8")

IMAGE_DIR = "/home/andre/CKINN/apps/web/public/images"
BASE_IMAGE_URL = "https://www.cktransientinn.tech/images/"
PENDING_FILE = "/tmp/pending_fb_post.json"
WINDOW_HOURS = 2   # total wait window before fallback

# ── TEMPLATES ───────────────────────────────────────────────────────────────
TEMPLATES = [
    "🌲 What's your first stop in Baguio? The market for fresh veggies 🥦 or a cozy cafe for hot chocolate ☕? Let us know below! 👇\n\n(P.S. It's currently {weather}. {availability})",
    "☁️ Baguio weather check: {weather}. Are you Team Hot Chocolate ☕ or Team Strawberry Taho 🍓 today? Drop your vote below! 👇\n\n🏠 {availability}",
    "🧥 Chilly morning here in Baguio! Tag the person who owes you a staycation this weekend! 👇 (We have slots just for you!)\n\nCurrent temp is {weather}. {availability}",
    "🍓 Baguio vibes today: {weather}. If you could only bring ONE jacket, what color would it be? 🧥 Let us know!\n\n🏠 {availability}"
]


# ── HELPERS ─────────────────────────────────────────────────────────────────
def get_random_media_url():
    try:
        valid_exts = (".jpg", ".jpeg", ".png", ".webp", ".mov", ".mp4")
        files = [f for f in os.listdir(IMAGE_DIR) if f.lower().endswith(valid_exts)]
        if not files:
            return "https://www.cktransientinn.tech/images/condo.jpeg"
        choice = random.choice(files)
        return f"{BASE_IMAGE_URL}{choice}"
    except Exception as e:
        print(f"Error scanning media: {e}")
        return "https://www.cktransientinn.tech/images/condo.jpeg"


def get_baguio_weather():
    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?q=Baguio,PH&appid={WEATHER_API_KEY}&units=metric"
        res = requests.get(url, timeout=5)
        data = res.json()
        temp = round(data["main"]["temp"])
        desc = data["weather"][0]["description"]
        return f"{temp}°C and {desc}"
    except:
        return "perfect for a staycation"


def get_availability_summary():
    import pytz
    manila_tz = pytz.timezone('Asia/Manila')
    now = datetime.now(manila_tz)
    days_to_fri = (4 - now.weekday()) % 7
    if days_to_fri == 0:
        days_to_fri = 7
    fri = (now + timedelta(days=days_to_fri)).strftime("%Y-%m-%d")
    sun = (now + timedelta(days=days_to_fri + 2)).strftime("%Y-%m-%d")
    is_weekend_free = cal.check_availability(fri, sun)
    if is_weekend_free:
        fri_name = (now + timedelta(days=days_to_fri)).strftime("%B %d")
        sun_name = (now + timedelta(days=days_to_fri + 2)).strftime("%B %d")
        return f"🚨 Hurry! We still have a vacancy for this coming weekend ({fri_name} to {sun_name})! Tap to book: https://cktransientinn.tech"
    else:
        return "⚠️ Our weekends are selling out fast! Check our site for mid-week staycation slots: https://cktransientinn.tech"


def send_telegram_message(text):
    """Sends a text message to the Telegram group."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": GROUP_ID, "text": text, "parse_mode": "HTML"}
    try:
        res = requests.post(url, json=payload, timeout=10)
        data = res.json()
        if data.get("ok"):
            return data["result"]["message_id"]
        else:
            print(f"Telegram error: {data}")
            return None
    except Exception as e:
        print(f"Error sending Telegram message: {e}")
        return None


def save_pending_post(message_text):
    """Saves the pending post state to a temp file."""
    expiry = time.time() + (WINDOW_HOURS * 3600)
    data = {
        "message_text": message_text,
        "expiry": expiry,
        "created_at": time.time()
    }
    with open(PENDING_FILE, "w") as f:
        json.dump(data, f)
    print(f"💾 Pending post saved. Expires in {WINDOW_HOURS} hours.")


def load_pending_post():
    """Loads pending post state. Returns None if expired or missing."""
    if not os.path.exists(PENDING_FILE):
        return None
    try:
        with open(PENDING_FILE) as f:
            data = json.load(f)
        if time.time() > data["expiry"]:
            print("⏰ Pending post has expired.")
            return None
        return data
    except:
        return None


def delete_pending_post():
    if os.path.exists(PENDING_FILE):
        os.remove(PENDING_FILE)


# ── FACEBOOK POSTING ─────────────────────────────────────────────────────────
def post_to_facebook_with_url(message, media_url):
    """Posts a photo/video to Facebook using a hosted URL."""
    is_video = any(media_url.lower().endswith(v) for v in [".mov", ".mp4"])
    if is_video:
        endpoint = "me/videos"
        payload = {"file_url": media_url, "description": message}
    else:
        endpoint = "me/photos"
        payload = {"url": media_url, "caption": message}
    url = f"https://graph.facebook.com/v21.0/{endpoint}?access_token={FB_PAGE_ACCESS_TOKEN}"
    try:
        res = requests.post(url, json=payload)
        if res.status_code == 200:
            print(f"✅ Posted {'VIDEO' if is_video else 'PHOTO'} to Facebook: {media_url}")
            return True
        else:
            print(f"❌ FB Error: {res.text}")
            return post_text_to_facebook(message)
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def post_to_facebook_with_file(message, image_path):
    """Posts a photo to Facebook by uploading a local file."""
    url = f"https://graph.facebook.com/v21.0/me/photos?access_token={FB_PAGE_ACCESS_TOKEN}"
    try:
        with open(image_path, "rb") as img_file:
            files = {"source": img_file}
            data = {"caption": message}
            res = requests.post(url, files=files, data=data)
        if res.status_code == 200:
            print(f"✅ Posted custom photo to Facebook!")
            return True
        else:
            print(f"❌ FB Upload Error: {res.text}")
            return False
    except Exception as e:
        print(f"❌ Error uploading photo: {e}")
        return False


def post_text_to_facebook(message):
    url = f"https://graph.facebook.com/v21.0/me/feed?access_token={FB_PAGE_ACCESS_TOKEN}"
    payload = {"message": message}
    try:
        res = requests.post(url, json=payload)
        if res.status_code == 200:
            print("✅ Posted TEXT to Facebook.")
            return True
        else:
            print(f"❌ FB Text Error: {res.text}")
            return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


# ── AI CAPTIONING (OPENCLAW / GEMINI) ─────────────────────────────────────────
def generate_caption_from_image(image_path, availability, weather):
    """
    Uses OpenClaw (Martian Engineering) as the primary brain for captioning.
    Falls back to Gemini Vision if OpenClaw is unavailable.
    """
    # 1. Try OpenClaw first
    try:
        # We embed the instructions directly since OpenClaw CLI may not auto-discover new skills in one-shot
        system_instruction = (
            "You are the Social Media Manager for CK Transient Inn, Baguio. "
            "Use the @facebook-content-manager skill to write a warm, direct Facebook caption. "
            "Use Taglish or English. Reference the image content. "
            "Apply the Humanizer skill: be conversational, use contractions, "
            "and avoid AI-sounding listicles or formal greetings. "
            "Include the booking link: https://cktransientinn.tech. "
            "Return ONLY the caption text."
        )
        
        prompt = (
            f"{system_instruction}\n\n"
            f"Image Path: {image_path}\n"
            f"Weather: {weather}\n"
            f"Availability: {availability}"
        )
        
        # We use a specific session ID to maintain 'Social Media Manager' persona
        cmd = [
            "openclaw", "agent", 
            "--session-id", "fb-manager-production", 
            "--message", prompt
        ]
        
        print(f"🤖 Calling OpenClaw Agent for caption...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        
        if result.returncode == 0 and result.stdout:
            # Clean up OpenClaw output
            lines = result.stdout.splitlines()
            clean_lines = []
            for line in lines:
                lstrip = line.strip()
                # Skip branding, logs, and spinners (using 'in' to handle ANSI codes)
                if not lstrip: continue
                if "[plugins]" in lstrip or "[lcm]" in lstrip: continue 
                if "🦞" in lstrip or "OpenClaw" in lstrip: continue
                if "Waiting for agent" in lstrip: continue
                if lstrip in ["│", "◇"]: continue
                
                clean_lines.append(line)
            
            caption = "\n".join(clean_lines).strip()
            if caption:
                print(f"✅ OpenClaw generated caption:\n{caption}")
                return caption

        print("⚠️ OpenClaw failed or returned empty, falling back to Gemini...")
    except Exception as e:
        print(f"⚠️ OpenClaw Error: {e}")

    # 2. Fallback to Gemini Vision if OpenClaw fails
    if not GEMINI_API_KEY:
        return None

    import base64
    try:
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        ext = image_path.lower().split(".")[-1]
        mime_type = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}.get(ext, "image/jpeg")

        gemini_prompt = (
            "You are the Social Media Manager for CK Transient Inn, Baguio. "
            "Write a short, warm, and direct Facebook caption for this photo. "
            f"Local Weather: {weather}. Availability: {availability}. "
            "Include the booking link: https://cktransientinn.tech"
        )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{
                "parts": [
                    {"text": gemini_prompt},
                    {"inline_data": {"mime_type": mime_type, "data": image_data}}
                ]
            }]
        }
        res = requests.post(url, json=payload, timeout=30)
        data = res.json()
        if "candidates" in data:
            caption = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"🤖 Gemini (Fallback) generated caption:\n{caption}")
            return caption
    except Exception as e:
        print(f"❌ Gemini Fallback error: {e}")
    
    return None


# ── AI INITIAL POST GENERATION ───────────────────────────────────────────────
def generate_initial_post_ai(availability, weather):
    """Uses OpenClaw to generate the initial daily post text based on live context."""
    import random
    
    pillars = [
        "Baguio Vibes (Weather, fog, local atmosphere)",
        "Local Educational (Baguio travel tips, hidden gems, 'How to Baguio')",
        "Behind-the-Scenes (Room tours, inn maintenance, host stories)",
        "Promotional (Special offers, availability urgency, booking link focus)"
    ]
    selected_pillar = random.choice(pillars)
    
    try:
        # We explicitly ask for "intelligence" like events or vibes
        prompt = (
            "You are the Social Media Manager for CK Transient Inn, Baguio. "
            "Use the @facebook-content-manager skill to generate a highly engaging Facebook post. "
            f"Focus on the following Content Pillar: {selected_pillar}. "
            "Apply the Humanizer skill: make it sound 100% human, using natural "
            "local slang (like 'ukay-ukay' or 'chill') and conversational flow. "
            "Incorporate the current weather and any interesting Baguio vibes. "
            "Ask a fun engagement question for the followers. "
            "Keep it short (2-3 sentences). "
            f"Context: Weather is {weather}. Availability: {availability}. "
            "End with the link: https://cktransientinn.tech. "
            "Return ONLY the post text."
        )
        
        cmd = ["openclaw", "agent", "--session-id", "fb-manager-production", "--message", prompt]
        
        print("🤖 Asking GPT-4.1 for a creative daily insight...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        
        if result.returncode == 0 and result.stdout:
            lines = result.stdout.splitlines()
            clean_lines = []
            for line in lines:
                lstrip = line.strip()
                if not lstrip: continue
                if "[plugins]" in lstrip or "[lcm]" in lstrip: continue 
                if "🦞" in lstrip or "OpenClaw" in lstrip: continue
                if "Waiting for agent" in lstrip: continue
                if lstrip in ["│", "◇"]: continue
                clean_lines.append(line)
            
            ai_text = "\n".join(clean_lines).strip()
            if ai_text:
                print(f"✅ AI Preview Logic: {ai_text[:50]}...")
                return ai_text

    except Exception as e:
        print(f"⚠️ AI Preview Generation Error: {e}")
    
    return None


# ── MODES ────────────────────────────────────────────────────────────────────
def main_preview():
    """Generates post preview and sends to Telegram. Saves pending state."""
    weather = get_baguio_weather()
    availability = get_availability_summary()
    
    # NEW: Try GPT-4.1 Intelligence first
    post_content = generate_initial_post_ai(availability, weather)
    
    # Fallback to templates if AI fails
    if not post_content:
        template = random.choice(TEMPLATES)
        post_content = template.format(weather=weather, availability=availability)

    # Save pending post (bot will pick it up when you reply with a photo)
    save_pending_post(post_content)

    preview_msg = (
        "📸 <b>Facebook Post Preview</b>\n\n"
        f"{post_content}\n\n"
        "──────────────────────\n"
        "📷 <b>Reply to this message with a photo</b> to use your own image and get an AI-crafted caption!\n\n"
        "⏳ You have <b>2 hours</b>. If no photo is received, I'll auto-post with a random saved photo.\n"
        "🔔 I'll remind you every 30 minutes."
    )

    msg_id = send_telegram_message(preview_msg)
    if msg_id:
        print(f"✅ Preview sent to Telegram (message_id={msg_id})")
    else:
        print("❌ Failed to send Telegram preview.")


def main_remind():
    """Sends a 30-min reminder if post is still pending."""
    pending = load_pending_post()
    if not pending:
        print("No pending post. Nothing to remind about.")
        return

    expiry_str = datetime.fromtimestamp(pending["expiry"], manila_tz).strftime("%I:%M %p")
    elapsed_min = int((time.time() - pending["created_at"]) / 60)

    reminder_msg = (
        f"🔔 <b>Reminder!</b> ({elapsed_min} min elapsed)\n\n"
        "Your Facebook post is still waiting for a photo!\n\n"
        "📷 <b>Reply to this message with a photo</b> to customize it with an AI caption, "
        f"or I'll auto-post with a saved photo at <b>{expiry_str}</b>."
    )
    send_telegram_message(reminder_msg)
    print(f"✅ Reminder sent ({elapsed_min} min elapsed).")


def main_post_pending():
    """Fallback: Post using a random saved photo if still pending after 2 hours."""
    pending = load_pending_post()
    if not pending:
        print("No expired pending post found. Nothing to do.")
        return

    if time.time() < pending["expiry"]:
        print("Post not yet expired. Still waiting for photo.")
        return

    print("⏰ 2-hour window expired. Posting with random saved photo...")
    post_content = pending["message_text"]
    media_url = get_random_media_url()
    success = post_to_facebook_with_url(post_content, media_url)

    if success:
        send_telegram_message("✅ <b>Auto-posted to Facebook</b> using a saved photo (no custom photo was received).")
    else:
        send_telegram_message("❌ Auto-post to Facebook <b>failed</b>. Please check the logs.")

    delete_pending_post()


# ── ENTRY POINT ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "preview"

    if mode == "--remind":
        main_remind()
    elif mode == "--post-pending":
        main_post_pending()
    else:
        main_preview()
