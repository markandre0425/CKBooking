import subprocess
import json
import uuid
import os
import time

# Configuration
OPENCLAW_BIN = os.getenv("OPENCLAW_BIN", "/home/andre/.npm-global/bin/openclaw")
AGENT_NAME = os.getenv("AGENT_NAME", "main")

def run_openclaw_agent(prompt: str, session_id: str = None):
    """Executes the OpenClaw agent with Exponential Backoff for 503 errors."""
    if not session_id:
        session_id = f"news-utils-{uuid.uuid4().hex[:8]}"
    
    cmd = [
        OPENCLAW_BIN, "agent", 
        "--agent", AGENT_NAME,
        "--session-id", session_id, 
        "--message", prompt,
        "--json"
    ]
    
    retries = 0
    backoff_times = [30, 60]
    
    while retries <= len(backoff_times):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            if "503" in result.stdout or "503" in result.stderr or "rate limit" in result.stdout.lower():
                if retries < len(backoff_times):
                    sleep_time = backoff_times[retries]
                    print(f"⚠️ Rate limit hit (503). Retrying in {sleep_time}s... (Attempt {retries + 1})")
                    time.sleep(sleep_time)
                    retries += 1
                    continue
                else:
                    return None

            if result.returncode == 0 and result.stdout:
                try:
                    data = json.loads(result.stdout)
                    return data.get("message", "").strip()
                except json.JSONDecodeError:
                    return result.stdout.strip()
            
            return None
        except Exception as e:
            print(f"⚠️ OpenClaw Error: {e}")
            return None
    
    return None

def fetch_baguio_news():
    """
    Managed Skills Strategy: Instead of manual Firecrawl API, use the agent's 
    built-in Web Search and Web Fetch skills to gather news context.
    """
    prompt = (
        "Use your built-in Web Search and Web Fetch skills to gather data for 5 distinct Highland Narrative Clusters "
        "(Baguio/La Trinidad) for late March/April 2026. "
        "Prioritize: 1. Panagbenga wrap-up, 2. Strawberry Triplet Cake (March 29), "
        "3. Trading Post Referendum (March 28), 4. Mt. Pulag Holy Week alerts, 5. CAR FMR Budget ($P939.7M). "
        "Scrape the full text of relevant articles to analyze regional context. "
        "Return each cluster as a standalone story (1-2 sentences) in a bulleted list."
    )
    
    print("🦞 Highland News: Triggering Managed Web Search & Fetch skills...")
    news = run_openclaw_agent(prompt)
    if not news:
        return "Local Highland Vibes for the week."
    return news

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
