import subprocess
import json
import uuid
import os
import time
from datetime import datetime
import db

# Configuration
OPENCLAW_BIN = os.getenv("OPENCLAW_BIN", "/home/andre/.npm-global/bin/openclaw")
AGENT_NAME = os.getenv("AGENT_NAME", "main")
AGENT_MODEL = os.getenv("AGENT_MODEL")

def run_openclaw_agent(prompt: str, session_id: str = None):
    """Executes the OpenClaw agent with automatic fallbacks and Snag 2x logic."""
    if not session_id:
        session_id = f"news-utils-{uuid.uuid4().hex[:8]}"
    
    backoff_times = [10]  # fail fast — callers have Highland fallback topics
    retries = 0

    while retries <= len(backoff_times):
        # The 3-Stage Truth Sequence is now handled by the caller (fetch_baguio_news)
        # This function is now a clean execution wrapper for the agent.
        current_prompt = prompt

        cmd = [
            OPENCLAW_BIN, "agent", 
            "--agent", AGENT_NAME,
            "--session-id", session_id, 
            "--message", current_prompt,
            "--json"
        ]
        
        try:
            print(f"🤖 Calling OpenClaw Agent (Attempt: 1)...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            
            output_all = (result.stdout + result.stderr).lower()
            
            # Hit quota once then cycle — let OpenClaw's internal chain handle it.
            if "503" in output_all or "exhausted" in output_all:
                return None

            if result.returncode == 0 and result.stdout:
                try:
                    data = json.loads(result.stdout)
                    payloads = data.get("result", {}).get("payloads", [])
                    if payloads and "text" in payloads[0]:
                        return payloads[0]["text"].strip()
                    return data.get("message", "").strip()
                except json.JSONDecodeError:
                    return result.stdout.strip()
            
            if result.returncode != 0:
                print(f"❌ Agent error: {result.stderr}")
                # For non-quota errors, we still retry to trigger the Snag 2x help
                retries += 1
                continue
                    
        except Exception as e:
            print(f"⚠️ OpenClaw Exception: {e}")
            retries += 1
            continue

    return None

def fetch_baguio_news():
    """
    Daily-cached 3-Stage Research Sequence.
    Scrapes at most 2x per day — all other calls reuse the SQLite cache.
    """
    today = datetime.now().strftime('%Y-%m-%d')
    db.init_db()  # ensure news_cache table exists

    # —— Cache Hit ——
    cached = db.get_cached_news(today)
    if cached:
        fetch_count = cached.get('fetch_count', 1)
        print(f"♻️ News cache hit for {today} (fetch #{fetch_count}). Reusing cached result.")
        return cached['news_text']
    print(f"🔎 No news cache for {today}. Fetching live...") 
    
    stages = [
        {
            "name": "API_SEARCH",
            "prompt": (
                "Use your built-in Web Search skill to find 5 distinct news items for Baguio City/La Trinidad "
                "for late March 2026. Prioritize official announcements and local journalism. "
                "Return each as a 1-2 sentence bullet point."
            )
        },
        {
            "name": "TARGETED_BROWSER_SCRAPE",
            "prompt": (
                "API search failed. Use your BROWSER tool to visit https://www.baguiomidlandcourier.com.ph "
                "and https://news.baguio.gov.ph. Navigate to the latest news sections, read the top "
                "3-5 headlines for March 2026, and summarize them. "
                "Do NOT rely on memory. Return real data only."
            )
        },
        {
            "name": "DISCOVERY_BROWSER_SEARCH",
            "prompt": (
                "Previous attempts failed. Use your BROWSER tool to go to google.com. "
                "Search for 'Baguio City news March 2026'. Click into 2-3 credible news articles. "
                "Extract and summarize the core facts. No generic content allowed. "
                "If no real news is found, respond with 'NO_NEWS_FOUND'."
            )
        }
    ]

    for stage in stages:
        print(f"🕵️ Highland News Stage: {stage['name']}...")
        news = run_openclaw_agent(stage['prompt'])
        
        if news and "NO_NEWS_FOUND" not in news.upper() and len(news) > 50:
            print(f"✅ Truth found via {stage['name']}!")
            db.save_news_cache(today, news)  # cache for the rest of the day
            return news
            
        print(f"⚠️ {stage['name']} yielded no reliable truth. Escalating...")

    print("⚠️ All research stages failed. Using Highland fallback topics.")
    return (
        "- Baguio City remains a top Philippine travel destination for its cool climate and fresh produce.\n"
        "- La Trinidad strawberry farms are in season — visitors flock for farm-fresh picks.\n"
        "- The Baguio City Public Market continues to be a must-visit for locally-grown vegetables and ukay-ukay finds.\n"
        "- Baguio's flower festival season brings increased tourism activity across the city.\n"
        "- Local accommodations in Baguio report high demand; early booking recommended for weekends."
    )

def apply_sentiment_gate(content: str):
    """
    Scores sentiment from -1 to +1. Threshold: -0.3.
    Returns: (score, status, category)
    Keywords include: displacement, referendum, water shortage, power outage, fuel surge, energy emergency.
    """
    high_risk_keywords = ["displacement", "referendum", "water shortage", "power outage", "fuel surge", "energy emergency", "eviction", "conversion"]
    text_lower = content.lower()
    
    category = "standard"
    score = 0.0
    status = "pending"

    # 1. Strict Context & Category Identification
    if any(word in text_lower for word in high_risk_keywords):
        if "referendum" in text_lower or "trading post" in text_lower:
            category = "displacement_crisis"
            score = -1.0
            status = "flagged"
            print(f"🚩 CRISIS DETECTED: {category} (Managed Skill analysis).")
        elif any(word in text_lower for word in ["water shortage", "power outage", "fuel surge", "energy emergency"]):
            category = "utility_crisis"
            score = -0.5
            status = "flagged"
            print(f"🚩 UTILITY CRISIS DETECTED: {category}.")
        else:
            category = "regional_dispute"
            score = -0.4
            status = "flagged"

    if status == "flagged":
        return score, status, category

    # 2. AI Scoring with Markdown Context
    prompt = (
        "Analyze the following full markdown content for sentiment and brand safety. "
        "Safety Threshold: -0.3. "
        "Return ONLY the numeric score (-1.0 to +1.0)."
        f"\n\nContent: {content[:3000]}"
    )
    
    score_str = run_openclaw_agent(prompt)
    try:
        score = float(score_str)
    except:
        score = 0.0
    
    if score < -0.3:
        status = "flagged"
    
    return score, status, category
