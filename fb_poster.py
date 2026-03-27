#!/usr/bin/env python3
"""
fb_poster.py — Smart Facebook Poster with Telegram Preview & AI Vision Captioning
"""

import os
import sys
import json
import time
import base64
import random
import subprocess
import uuid
from datetime import datetime, timedelta

import requests
import pytz
import google_calendar_utils as cal
import db
import holiday_context

# ── CONFIG ──────────────────────────────────────────────────────────────────
# ⚠️ SECRETS: Never hardcode these! Pass them via environment variables or a .env file.
FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN", "EAANrOEcnEzwBRJDyQmZCZAMgASu9XP9OPZC6XZBTf4VMiUBZCcCijUG09gjDssPHUapBbVhZCcR7hy1R23Tvo026BMasYgwQvviZASKsPu4LnmnwJux0m7Ewvs3rcAmIHDNyZBO6bfREVuPrXD5iEJRdkB9pZBWZCoAmvzdaiCGthcmgMDrB4sTxaerSIgM19c4sSLdQQ0CHovK94x7ZAiY4JWLZBiAZD")
WEATHER_API_KEY = os.environ.get("WEATHER_API_KEY", "8a3661adb4094f9697a91840a96c0199")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8283654864:AAEqybbruyDKx8KiTVGSWFz6WFZVmpZnN4s")
GROUP_ID = int(os.environ.get("GROUP_ID", "-1003596103567"))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyCs6ayfiXUUTBU2R01aReQe5hc4-oUkZS8")

# App Constants
IMAGE_DIR = os.environ.get("IMAGE_DIR", "/home/andre/CKINN/apps/web/public/images")
BASE_IMAGE_URL = os.environ.get("BASE_IMAGE_URL", "https://www.cktransientinn.tech/images/")
PENDING_FILE = "/tmp/pending_fb_post.json"
WINDOW_HOURS = 2   # total wait window before fallback
MANILA_TZ = pytz.timezone('Asia/Manila')

# ── TEMPLATES ───────────────────────────────────────────────────────────────
TEMPLATES = [
    "What's your first stop in Baguio? The market for fresh veggies or a cozy cafe for hot chocolate? Let us know below! \n\n(P.S. It's currently {weather}. {availability})",
    "Baguio weather check: {weather}. Are you Team Hot Chocolate or Team Strawberry Taho today? Drop your vote below! \n\n🏠 {availability}",
    "Chilly morning here in Baguio! Tag the person who owes you a staycation this weekend! (We have slots just for you!)\n\nCurrent temp is {weather}. {availability}",
    "Baguio vibes today: {weather}. If you could only bring ONE jacket, what color would it be? Let us know!\n\n🏠 {availability}"
]

# ── HELPERS ─────────────────────────────────────────────────────────────────
def get_random_media_url():
    try:
        valid_exts = (".jpg", ".jpeg", ".png", ".webp", ".mov", ".mp4")
        files = [f for f in os.listdir(IMAGE_DIR) if f.lower().endswith(valid_exts)]
        if not files:
            return f"{BASE_IMAGE_URL}condo.jpeg"
        choice = random.choice(files)
        return f"{BASE_IMAGE_URL}{choice}"
    except Exception as e:
        print(f"Error scanning media: {e}")
        return f"{BASE_IMAGE_URL}condo.jpeg"


def get_baguio_weather():
    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?q=Baguio,PH&appid={WEATHER_API_KEY}&units=metric"
        res = requests.get(url, timeout=5)
        res.raise_for_status()
        data = res.json()
        temp = round(data["main"]["temp"])
        desc = data["weather"][0]["description"]
        return f"{temp}°C and {desc}"
    except Exception as e:
        print(f"Weather fetch error: {e}")
        return "perfect for a staycation"


def get_availability_summary():
    now = datetime.now(MANILA_TZ)
    days_to_fri = (4 - now.weekday()) % 7
    if days_to_fri == 0:
        days_to_fri = 7
        
    fri_date = now + timedelta(days=days_to_fri)
    sun_date = now + timedelta(days=days_to_fri + 2)
    
    fri_str = fri_date.strftime("%Y-%m-%d")
    sun_str = sun_date.strftime("%Y-%m-%d")
    
    if cal.check_availability(fri_str, sun_str):
        fri_name = fri_date.strftime("%B %d")
        sun_name = sun_date.strftime("%B %d")
        return f"Hurry! We still have a vacancy for this coming weekend ({fri_name} to {sun_name})! Tap to book: https://cktransientinn.tech"
    
    return "Our weekends are selling out fast! Check our site for mid-week staycation slots: https://cktransientinn.tech"


def send_telegram_message(text):
    """Sends a text message to the Telegram group."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": GROUP_ID, "text": text, "parse_mode": "HTML"}
    try:
        res = requests.post(url, json=payload, timeout=10)
        data = res.json()
        if data.get("ok"):
            return data["result"]["message_id"]
        print(f"Telegram error: {data}")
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
        with open(PENDING_FILE, "r") as f:
            data = json.load(f)
        if time.time() > data["expiry"]:
            print("⏰ Pending post has expired.")
            return None
        return data
    except Exception as e:
        print(f"Error loading pending post: {e}")
        return None


def delete_pending_post():
    if os.path.exists(PENDING_FILE):
        os.remove(PENDING_FILE)


# ── AI HELPER ────────────────────────────────────────────────────────────────
def run_openclaw_agent(prompt: str, session_id: str = None):
    """Executes the OpenClaw agent and cleans the CLI output."""
    # Use dynamic session ID if none provided
    if not session_id:
        session_id = f"fb-manager-{uuid.uuid4().hex[:8]}"
    
    cmd = [
        "openclaw", "agent", 
        "--agent", "main",
        "--session-id", session_id, 
        "--message", prompt
    ]
    try:
        print("🤖 Calling OpenClaw Agent...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        
        if result.returncode == 0 and result.stdout:
            clean_lines = []
            for line in result.stdout.splitlines():
                lstrip = line.strip()
                if not lstrip: continue
                
                # Filter out CLI formatting, spinners, and logs
                ignore_keywords = ["[plugins]", "[lcm]", "🦞", "OpenClaw", "Waiting for agent", "│", "◇"]
                if any(keyword in lstrip for keyword in ignore_keywords):
                    continue
                
                clean_lines.append(line)
            
            output = "\n".join(clean_lines).strip()
            if output:
                return output
    except Exception as e:
        print(f"⚠️ OpenClaw Error: {e}")
    
    return None


# ── FACEBOOK POSTING ─────────────────────────────────────────────────────────
def post_to_facebook_with_url(message, media_url):
    """Posts a photo/video to Facebook using a hosted URL."""
    is_video = any(media_url.lower().endswith(v) for v in [".mov", ".mp4"])
    endpoint = "me/videos" if is_video else "me/photos"
    payload = {"description": message, "file_url": media_url} if is_video else {"caption": message, "url": media_url}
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
            res = requests.post(url, files={"source": img_file}, data={"caption": message})
            
        if res.status_code == 200:
            print("✅ Posted custom photo to Facebook!")
            return True
        else:
            print(f"❌ FB Upload Error: {res.text}")
            return False
    except Exception as e:
        print(f"❌ Error uploading photo: {e}")
        return False


def post_text_to_facebook(message):
    url = f"https://graph.facebook.com/v21.0/me/feed?access_token={FB_PAGE_ACCESS_TOKEN}"
    try:
        res = requests.post(url, json={"message": message})
        if res.status_code == 200:
            print("✅ Posted TEXT to Facebook.")
            return True
        else:
            print(f"❌ FB Text Error: {res.text}")
            return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


# ── AI CAPTIONING ─────────────────────────────────────────────────────────────
def generate_caption_from_image(image_path, availability, weather):
    # Fetch top posts for few-shot prompting
    top = db.get_top_posts(limit=3)
    few_shot_block = ""
    if top:
        examples = "\n\n".join(f"---\n{row['content']}" for row in top)
        few_shot_block = (
            "\n\nHere are our top 3 most engaging past posts. "
            "Match their tone, formatting, and energy:\n\n" + examples
        )

    # Fetch holiday context
    h_context = holiday_context.get_holiday_context()
    h_block = f"\n\nHoliday/Urgency Context: {h_context}" if h_context else ""

    # 1. Try OpenClaw first
    system_instruction = (
        "You are the Social Media Manager for CK Transient Inn, Baguio. "
        "Use the @facebook-content-manager skill to write a warm, direct Facebook caption. "
        "Use Taglish or English. Reference the image content. "
        "systematically enforced high structural variance. Do not reuse syntactic structures, "
        "transition phrases, or paragraph pacing from any previous posts. "
        "IMPORTANT: Do not use geographical labels like 'Mga ka-Manila' or 'City dwellers'. "
        "Instead, hook the audience by speaking to their desire to travel, relax, or escape the heat "
        "(e.g., 'Need a break from the city?', 'Tara, akyat ng Baguio!'). "
        "STRICT CONSTRAINT: Do not use any emojis in the output. "
        "Include the booking link: https://cktransientinn.tech. "
        "Return ONLY the caption text."
    )
    prompt = f"{system_instruction}{few_shot_block}{h_block}\n\nImage Path: {image_path}\nWeather: {weather}\nAvailability: {availability}"
    
    caption = run_openclaw_agent(prompt)
    if caption:
        print(f"✅ OpenClaw generated caption:\n{caption}")
        return caption

    print("⚠️ OpenClaw failed or returned empty, falling back to Gemini...")

    # 2. Fallback to Gemini Vision
    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_KEY":
        return None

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
        res.raise_for_status()
        data = res.json()
        
        if "candidates" in data:
            gemini_caption = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"🤖 Gemini (Fallback) generated caption:\n{gemini_caption}")
            return gemini_caption
    except Exception as e:
        print(f"❌ Gemini Fallback error: {e}")
    
    return None


def generate_initial_post_ai(availability, weather, session_id: str = None):
    """Uses OpenClaw to generate the initial daily post text based on live context."""
    pillars = [
        "Baguio Vibes (Weather, fog, local atmosphere)",
        "Local Educational (Baguio travel tips, hidden gems, 'How to Baguio')",
        "Behind-the-Scenes (Room tours, inn maintenance, host stories)",
        "Promotional (Special offers, availability urgency, booking link focus)"
    ]
    selected_pillar = random.choice(pillars)
    
    # Fetch top posts for few-shot prompting
    top = db.get_top_posts(limit=3)
    few_shot_block = ""
    if top:
        examples = "\n\n".join(f"---\n{row['content']}" for row in top)
        few_shot_block = (
            "\n\nHere are our top 3 most engaging past posts. "
            "Match their tone, formatting, and energy:\n\n" + examples
        )

    # Fetch holiday context
    h_context = holiday_context.get_holiday_context()
    h_block = f"\n\nHoliday/Urgency Context: {h_context}" if h_context else ""

    prompt = (
        "You are the Social Media Manager for CK Transient Inn, Baguio. "
        "Use the @facebook-content-manager skill to generate a highly engaging Facebook post. "
        f"Focus on the following Content Pillar: {selected_pillar}. "
        "Apply the Humanizer skill: make it sound 100% human. "
        "VARIANCE DIRECTIVE: You MUST systematically enforce high structural variance across all continuous outputs. "
        "You are strictly prohibited from reusing the syntactic structure, transition phrases, "
        "or paragraph pacing of any previous outputs provided in the few-shot examples or current context. "
        "Calculate and pivot between distinct angles for this post. "
        "IMPORTANT: Do not use geographical labels like 'Mga ka-Manila' or 'City dwellers'. "
        "Instead, hook the audience by speaking to their desire to travel, relax, or escape the heat "
        "(e.g., 'Need a break from the city?', 'Tara, akyat ng Baguio!'). "
        "STRICT CONSTRAINT: Do not use any emojis in the output. "
        "Incorporate the current weather and any interesting Baguio vibes. "
        "Ask a fun engagement question for the followers. "
        "Keep it short (2-3 sentences). "
        f"Context: Weather is {weather}. Availability: {availability}. "
        f"{few_shot_block}{h_block}"
        "End with the link: https://cktransientinn.tech. "
        "Return ONLY the post text."
    )
    
    ai_text = run_openclaw_agent(prompt, session_id=session_id)
    if ai_text:
        print(f"AI Preview Logic: {ai_text[:50]}...")
        return ai_text
        
    return None


# ── MODES ────────────────────────────────────────────────────────────────────
def main_preview():
    """Generates post preview and sends to Telegram. Saves pending state."""
    weather = get_baguio_weather()
    availability = get_availability_summary()
    
    post_content = generate_initial_post_ai(availability, weather)
    
    if not post_content:
        template = random.choice(TEMPLATES)
        post_content = template.format(weather=weather, availability=availability)

    save_pending_post(post_content)

    preview_msg = (
        "Facebook Post Preview\n\n"
        f"{post_content}\n\n"
        "──────────────────────\n"
        "Reply to this message with a photo to use your own image and get an AI-crafted caption!\n\n"
        "You have 2 hours. If no photo is received, I'll auto-post with a random saved photo.\n"
        "I'll remind you every 30 minutes."
    )

    msg_id = send_telegram_message(preview_msg)
    if msg_id:
        print(f"Preview sent to Telegram (message_id={msg_id})")
    else:
        print("Failed to send Telegram preview.")


def main_remind():
    """Sends a 30-min reminder if post is still pending."""
    pending = load_pending_post()
    if not pending:
        print("No pending post. Nothing to remind about.")
        return

    # Used global MANILA_TZ here to fix previous NameError
    expiry_str = datetime.fromtimestamp(pending["expiry"], MANILA_TZ).strftime("%I:%M %p")
    elapsed_min = int((time.time() - pending["created_at"]) / 60)

    reminder_msg = (
        f"Reminder! ({elapsed_min} min elapsed)\n\n"
        "Your Facebook post is still waiting for a photo!\n\n"
        "Reply to this message with a photo to customize it with an AI caption, "
        f"or I'll auto-post with a saved photo at <b>{expiry_str}</b>."
    )
    send_telegram_message(reminder_msg)
    print(f"Reminder sent ({elapsed_min} min elapsed).")


def main_post_pending():
    """Fallback: Post using a random saved photo if still pending after 2 hours."""
    pending = load_pending_post()
    if not pending:
        print("No expired pending post found. Nothing to do.")
        return

    if time.time() < pending["expiry"]:
        print("Post not yet expired. Still waiting for photo.")
        return

    print("2-hour window expired. Posting with random saved photo...")
    post_content = pending["message_text"]
    media_url = get_random_media_url()
    success = post_to_facebook_with_url(post_content, media_url)

    if success:
        # If this was a scheduled post from DB, update its status
        if "db_post_id" in pending:
            db.update_post_status(pending["db_post_id"], "posted")
            
        send_telegram_message("Auto-posted to Facebook using a saved photo (no custom photo was received).")
    else:
        send_telegram_message("Auto-post to Facebook failed. Please check the logs.")

    delete_pending_post()


def main_generate_week():
    """Generates 3-5 posts for the upcoming week and saves to DB."""
    weather = get_baguio_weather()
    availability = get_availability_summary()
    
    # Calculate dates for the upcoming Mon-Fri
    now = datetime.now(MANILA_TZ)
    days_to_monday = (0 - now.weekday()) % 7
    if days_to_monday == 0: days_to_monday = 7 # Start next Monday if today is Monday
    
    start_monday = now + timedelta(days=days_to_monday)
    
    post_count = 0
    # Share a single session ID for the whole batch to enforce structural variance
    batch_session_id = f"fb-batch-{uuid.uuid4().hex[:8]}"

    for i in range(5): # Mon-Fri
        post_date = start_monday + timedelta(days=i)
        scheduled_time = post_date.replace(hour=9, minute=0, second=0, microsecond=0)
        
        print(f"Generating post for {scheduled_time.strftime('%Y-%m-%d')}...")
        content = generate_initial_post_ai(availability, weather, session_id=batch_session_id)
        if not content:
            template = random.choice(TEMPLATES)
            content = template.format(weather=weather, availability=availability)
        
        db.save_post(platform="FB", content=content, media_path=None, scheduled_for=scheduled_time.isoformat())
        post_count += 1
        
    summary_msg = f"Week Generated!\n\n{post_count} posts have been queued for next Monday to Friday at 9:00 AM.\n\nYou can review them in the database."
    send_telegram_message(summary_msg)
    print(f"Week generated: {post_count} posts saved to DB.")


def main_daily_check():
    """Checks for today's scheduled post and triggers Telegram flow."""
    pending_posts = db.get_pending_posts_for_today()
    if not pending_posts:
        print("No scheduled posts found for today in DB.")
        return

    # Take the first one (usually only one per day)
    post = pending_posts[0]
    post_content = post["content"]
    post_id = post["id"]

    # Trigger the same flow as main_preview but with DB content
    expiry = time.time() + (WINDOW_HOURS * 3600)
    data = {
        "message_text": post_content,
        "expiry": expiry,
        "created_at": time.time(),
        "db_post_id": post_id
    }
    with open(PENDING_FILE, "w") as f:
        json.dump(data, f)

    preview_msg = (
        "Daily Post Ready! (From Calendar)\n\n"
        f"{post_content}\n\n"
        "──────────────────────\n"
        "Reply to this message with a photo to use your own image!\n\n"
        "You have 2 hours before auto-posting with a random photo."
    )
    send_telegram_message(preview_msg)
    print(f"Daily check triggered for post_id={post_id}")


def main_fetch_analytics():
    """Pulls mock insights and updates DB."""
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM posts WHERE status = 'posted'")
    posts = cursor.fetchall()
    conn.close()
    
    if not posts:
        print("No 'posted' entries found for analytics.")
        return

    updated_count = 0
    for row in posts:
        post_id = row["id"]
        # Mock analytics for demo
        likes = random.randint(5, 50)
        comments = random.randint(1, 10)
        shares = random.randint(0, 5)
        reach = random.randint(100, 1000)
        
        db.update_analytics(post_id, likes, comments, shares, reach)
        updated_count += 1
        
    print(f"Analytics updated for {updated_count} posts.")


# ── ENTRY POINT ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: fb_poster.py [--generate-week | --daily-check | --fetch-analytics | --remind | --post-pending | preview]")
        sys.exit(1)

    mode = sys.argv[1]

    if mode == "--generate-week":
        main_generate_week()
    elif mode == "--daily-check":
        main_daily_check()
    elif mode == "--fetch-analytics":
        main_fetch_analytics()
    elif mode == "--remind":
        main_remind()
    elif mode == "--post-pending":
        main_post_pending()
    else:
        main_preview()
