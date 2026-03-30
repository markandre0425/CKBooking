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
from pathlib import Path
from dotenv import load_dotenv

# Colocated env for fb_post (explicit path; avoids depending on cwd).
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

import requests
import pytz
import google_calendar_utils as cal
import db
import holiday_context
import news_utils

# ── CONFIG ──────────────────────────────────────────────────────────────────
# REQUIRED Environment Variables
_REQUIRED_VARS = [
    "FB_PAGE_ACCESS_TOKEN", 
    "WEATHER_API_KEY", 
    "BOT_TOKEN", 
    "GROUP_ID", 
    "GEMINI_API_KEY"
]

missing_vars = [v for v in _REQUIRED_VARS if not os.environ.get(v)]
if missing_vars:
    raise RuntimeError(f"Missing required environment variables: {', '.join(missing_vars)}")

FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN")
WEATHER_API_KEY = os.environ.get("WEATHER_API_KEY")
BOT_TOKEN = os.environ.get("BOT_TOKEN")
GROUP_ID = int(os.environ.get("GROUP_ID"))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

# Canva & Zapier Config
CANVA_ENTERPRISE = os.environ.get("CANVA_ENTERPRISE", "False").lower() == "true"
ZAPIER_G_SHEET_WEBHOOK = os.environ.get("ZAPIER_G_SHEET_WEBHOOK")
CANVA_TEMPLATE_ID = os.environ.get("CANVA_TEMPLATE_ID")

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


def organize_broll_request(task_description):
    """
    Uses gws-drive to create a dedicated weekly folder for B-roll assets.
    """
    week_str = datetime.now(MANILA_TZ).strftime("%B_W%U")
    folder_name = f"CK_Booking_{week_str}"
    print(f"📂 Asset Management: Instructing agent to create GDrive folder '{folder_name}'...")
    
    prompt = (
        f"Use your @gws-drive skill to create a new folder named '{folder_name}' "
        f"in the root directory for CK Booking B-roll assets. "
        f"Context: {task_description}"
    )
    return run_openclaw_agent(prompt)


# ── AI HELPER ────────────────────────────────────────────────────────────────
def sync_batch_to_gdoc(start_date, batch_data):
    """Creates a weekly preview document in Google Docs with checkboxes."""
    doc_date_str = start_date.strftime('%m/%d/%Y')
    doc_title = f"Content_Draft_{doc_date_str}"
    
    body_lines = [
        f"# Weekly Content Draft Review: {doc_date_str}",
        "Persona: Kristine (Social Media Manager)",
        "Review each post below. Use the checkboxes to track your approval.",
        "---",
        ""
    ]
    
    for item in batch_data:
        body_lines.extend([
            f"[ ] **{item['date']}**",
            f"**Caption:** {item['content']}",
            f"**Visual B-roll Task:** {item['visual']}",
            "---",
            ""
        ])
    
    doc_body = "\n".join(body_lines)
    print(f"📝 GDoc Sync: Creating draft review '{doc_title}'...")
    run_gws_command(["docs", "+write", "--title", doc_title, "--body", doc_body])


def run_openclaw_agent(prompt: str, session_id: str = None):
    """Executes the OpenClaw agent with automatic fallbacks and Snag 2x logic."""
    if not session_id:
        session_id = f"openclaw-{uuid.uuid4().hex[:8]}"
    
    env = {
        "NODE_OPTIONS": "--max-old-space-size=1536",
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/home/andre")
    }
    for key in ["OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS"]:
        if key in os.environ: env[key] = os.environ[key]

    agent_name = os.environ.get("AGENT_NAME", "main")
    openclaw_bin = os.environ.get("OPENCLAW_BIN", "/home/andre/.npm-global/bin/openclaw")
    
    cmd = [
        openclaw_bin, "agent", 
        "--agent", agent_name,
        "--session-id", session_id, 
        "--message", prompt,
        "--json"
    ]
    
    try:
        print(f"🤖 Calling OpenClaw Agent...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90, env=env)
        
        output_all = (result.stdout + result.stderr).lower()
        if "503" in output_all or "exhausted" in output_all:
            return None

        if result.returncode == 0 and result.stdout:
            try:
                data = json.loads(result.stdout)
                payloads = data.get("result", {}).get("payloads", [])
                if payloads and payloads[0].get("text", "").strip():
                    return payloads[0]["text"].strip()
                if data.get("message", "").strip():
                    return data["message"].strip()
            except json.JSONDecodeError:
                if result.stdout.strip():
                    return result.stdout.strip()
    except Exception as e:
        print(f"⚠️ OpenClaw Exception: {e}")

    return None

def run_gws_command(command_args):
    """Executes the 'gws' CLI directly using subprocess."""
    env = os.environ.copy()
    # Ensure credentials from .env are available
    env["GOOGLE_WORKSPACE_CLI_CLIENT_ID"] = os.getenv("GOOGLE_WORKSPACE_CLI_CLIENT_ID")
    env["GOOGLE_WORKSPACE_CLI_CLIENT_SECRET"] = os.getenv("GOOGLE_WORKSPACE_CLI_CLIENT_SECRET")
    env["GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND"] = "file"
    
    cmd = ["gws"] + command_args
    try:
        print(f"🛠️ GWS CLI: Executing {' '.join(cmd[:3])}...")
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)
        if result.returncode == 0:
            print(f"✅ GWS CLI Success: {result.stdout.strip()[:100]}...")
            return result.stdout.strip()
        else:
            print(f"❌ GWS CLI Error: {result.stderr}")
            print(f"DEBUG STDOUT: {result.stdout}")
            return None
    except Exception as e:
        print(f"⚠️ GWS CLI Exception: {e}")
        return None


# ── FACEBOOK POSTING ─────────────────────────────────────────────────────────
def post_to_facebook_with_url(message, media_url):
    """Posts a photo/video to Facebook using a hosted URL."""
    is_video = any(media_url.lower().endswith(v) for v in [".mov", ".mp4"])
    subdomain = "graph-video" if is_video else "graph"
    endpoint = "me/videos" if is_video else "me/photos"
    payload = {"description": message, "file_url": media_url} if is_video else {"caption": message, "url": media_url}
    
    url = f"https://{subdomain}.facebook.com/v21.0/{endpoint}?access_token={FB_PAGE_ACCESS_TOKEN}"
    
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


# ── DESIGN WORKFLOW ───────────────────────────────────────────────────────────
def trigger_design_workflow(news_item: str):
    """
    Handles the news-to-design logic with Strict SQLite Caching.
    Guarantees zero network traffic if the asset exists in SQLite.
    """
    # 1. Immediate Return on Cache Hit (Strict)
    existing_id = db.get_design_id_by_headline(news_item)
    if existing_id:
        print(f"♻️ Cache Hit: Reusing existing design_id ({existing_id})")
        return existing_id, "pending"
    else:
        # 2. External Generation Logic (Nested in Else)
        # Apply Sentiment Gate with full context and category
        score, status, category = news_utils.apply_sentiment_gate(news_item)
        
        if status == "flagged":
            print(f"🚫 Sentiment Gate: News flagged (Score: {score}, Category: {category}).")
            
            # Industry Leader: Ethos Drafting for Crises
            if category == "displacement_crisis":
                print("📝 Ethos Drafting: Generating detailed position paper in GDocs...")
                # Use GWS CLI directly
                doc_title = f"Crisis_Ethos_Baguio_{datetime.now().strftime('%Y_%m_%d')}"
                doc_body = f"Community Ethos Statement regarding: {news_item}\n\nCK Transient Inn stands with local farmers and traders."
                
                # gws docs +write --title ... --body ...
                gdoc_res = run_gws_command(["docs", "+write", "--title", doc_title, "--body", doc_body])
                if gdoc_res:
                    # Capture the URL if gws returns it (it usually does in +write)
                    design_id = f"gdoc-review:{gdoc_res}" 
            
            db.save_news_event(news_item, None, score, "flagged")
            return design_id, "flagged"

        payload = {
            "HEADLINE_TEXT": news_item,
            "BODY_STAT": f"Sentiment: {score:.2f} | Highland Context: Active",
            "template_id": CANVA_TEMPLATE_ID
        }

        design_id = None
        if CANVA_ENTERPRISE:
            print("🎨 Canva API: Calling Enterprise Autofill...")
            # Mocking the Canva Enterprise API call
            design_id = f"canva-{uuid.uuid4().hex[:8]}"
        else:
            if ZAPIER_G_SHEET_WEBHOOK:
                print("📊 GSheet Fallback: Routing to Zapier Webhook for manual Bulk Create...")
                try:
                    requests.post(ZAPIER_G_SHEET_WEBHOOK, json=payload, timeout=10)
                    design_id = "gsheet-row-appended"
                except Exception as e:
                    print(f"❌ Zapier Error: {e}")
        
        # 3. Store in SQLite (Always save metadata for caching)
        db.save_news_event(news_item, design_id, score, "pending")
        
        return design_id, "pending"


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

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent?key={GEMINI_API_KEY}"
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


def generate_initial_post_ai(availability, weather, news_item=None, session_id: str = None):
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
        "You are Kristine, the Social Media Manager for CK Transient Inn, Baguio. "
        "Stop acting as a news reporter. "
        "Use the @marketing-psychology skill to identify a compelling hook (Scarcity, Social Proof, or Reciprocity). "
        "Use the @facebook-content-manager skill to generate a short, high-energy Facebook post (2-3 sentences). "
        "Apply the Humanizer skill: make it sound 100% human. "
        "STRICT CONSTRAINT: Do not use any emojis in the output. "
        "HOOK VARIANCE DIRECTIVE: Randomly pivot starting angles. 50% must start with a News Hook, 25% with a Question, and 25% with Weather. "
        "For every post: "
        "1. Identify one Actionable Tip based on the provided news (e.g., 'Traffic will be heavy near the Trading Post due to the referendum, take the backroad via Puguis'). "
        "2. Include a Hyper-Local Detail (like the P20 slice price or the 8°C summit temp). "
        "3. Provide one specific 'Visual B-Roll Assignment' for the owner (return this in 'visual_assignment'). "
        "4. Focus on the Content Pillar: {selected_pillar}. "
        "Return a JSON with keys: 'post_text' and 'visual_assignment'."
        f"\n\nContext: Weather is {weather}. Availability: {availability}. "
        f"Real-time News Truth: {news_item if news_item else 'No specific news found.'}\n"
        f"{few_shot_block}{h_block}"
        "End 'post_text' with the link: https://cktransientinn.tech."
    )
    
    ai_json = run_openclaw_agent(prompt, session_id=session_id)
    if ai_json:
        try:
            data = json.loads(ai_json)
            print(f"AI Concierge Response: {data.get('post_text', '')[:50]}...")
            return data
        except json.JSONDecodeError:
            return {"post_text": ai_json, "visual_assignment": "Record a cinematic walkthrough of the lobby."}

    return None


# ── MODES ────────────────────────────────────────────────────────────────────
def main_preview():
    """Generates today's post, sends to Telegram for human review, and starts the 2hr window."""
    weather = get_baguio_weather()
    availability = get_availability_summary()

    # ── NEWS INTEGRATION ──
    print("📰 Fetching live Baguio news headlines for preview...")
    news_headlines = news_utils.fetch_baguio_news()
    # Take just the first item for the daily preview if it's a list
    news_item = news_headlines.split("\n")[0].strip("- ").strip() if news_headlines else None
    
    post_content = generate_initial_post_ai(availability, weather, news_item=news_item)
    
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
    crisis_docs = [] # To capture GDoc URLs for summary
    # Share a single session ID for the whole batch to enforce structural variance
    batch_session_id = f"fb-batch-{uuid.uuid4().hex[:8]}"
    gsheet_rows = [] # Fix 1: Initialize batch list

    # ── NEWS INTEGRATION ──
    week_start_str = start_monday.strftime('%Y-%m-%d')
    print(f"--- 📅 STARTING WEEKLY GENERATION FOR {week_start_str} (Persona: Kristine) ---")
    
    weather = get_baguio_weather()
    availability = get_availability_summary()
    
    # 🗞️ Fetch news once per day (cached in SQLite)
    news_headlines = news_utils.fetch_baguio_news()
    news_list = news_headlines.split("\n") if news_headlines else []
    
    batch_session_id = f"week-gen-{week_start_str}"
    gdoc_content_list = [] # Store full data for Google Doc draft
    gsheet_rows = []        # Dashboard rows

    for i in range(5): # Mon-Fri
        post_date = start_monday + timedelta(days=i)
        scheduled_time = post_date.replace(hour=9, minute=0, second=0, microsecond=0)
        date_str = scheduled_time.strftime('%Y-%m-%d')
        
        # Explicit news item for this iteration
        news_item = news_list[i % len(news_list)] if news_list else "Local Baguio Highland Vibes"

        # --- PURE FUNCTION PATTERN (LEGB FIX) ---
        def process_iteration(item=news_item, s_time=scheduled_time):
            # Skip if a pending post already exists for this date
            conn = db.get_db_connection()
            existing = conn.execute(
                "SELECT id FROM posts WHERE status='pending' AND scheduled_for LIKE ?",
                (f"{date_str}%",)
            ).fetchone()
            conn.close()
            if existing:
                print(f"⏭️  Skipping {date_str} — pending post already exists.")
                return False

            print(f"Generating post for {date_str}...")
            
            # 1. Trigger Design Workflow
            design_id, design_status = trigger_design_workflow(item)
            
            # 2. Generate Caption
            full_context = f"{availability}\nNarrative Cluster: {item}"
            ai_data = generate_initial_post_ai(full_context, weather, session_id=batch_session_id)
            
            content = ai_data.get("post_text") if ai_data else None
            visual_task = ai_data.get("visual_assignment", "Record a cinematic B-roll.") if ai_data else "None"
            
            if not content:
                template = random.choice(TEMPLATES)
                content = template.format(weather=weather, availability=availability)
            
            # Status check
            save_status = "pending"
            if design_status == "flagged":
                content = f"[FLAGGED - MANUAL REVIEW REQUIRED]\n{content}"
            
            # Save to Database
            db.save_post(
                platform="facebook",
                content=content,
                scheduled_for=s_time.isoformat(),
                status=save_status,
                media_path=design_id
            )
            
            # 3. Add to GDoc Draft List (Full content)
            gdoc_content_list.append({
                "date": date_str,
                "content": content,
                "visual": visual_task
            })
            
            # 4. Sync to Dashboard (GSheet summary)
            headline = content.split('.')[0][:60]
            gsheet_rows.append([
                date_str, headline, visual_task[:50].replace(',',' '), save_status
            ])
            return True

        if process_iteration():
            time.sleep(12) # Cadence

    # 📝 Final Step: Create Google Doc Draft Review
    if gdoc_content_list:
        sync_batch_to_gdoc(start_monday, gdoc_content_list)
        
    # 🗒️ Dashboard Sync
    if gsheet_rows:
        print(f"🗒️ GSheet Sync: Updating dashboard rows...")
        run_gws_command([
            "sheets", "+append",
            "--spreadsheet", "11kr3suLo8zZimRX58Is7mZD4KKm3AHT7s1hr25xCO7A",
            "--json-values", json.dumps(gsheet_rows)
        ])

    print(f"Week generated: {len(gdoc_content_list)} posts saved to DB and GDoc.")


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
