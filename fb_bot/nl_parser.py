import subprocess
import json
import sys
import re

# Path to the openclaw binary
OPENCLAW_BIN = "/home/andre/.npm-global/bin/openclaw"

from datetime import datetime, timedelta
import pytz

manila_tz = pytz.timezone("Asia/Manila")

def preprocess_dates(nl, now=None):
    # Keep user text intact; rely on prompt context (Today's date) for relative-date resolution.
    # This avoids corrupting proper names like "Tomorrow Manalo".
    return nl


def parse_booking(text):
    """
    Parses a natural language booking request using OpenClaw Agent.
    """
    # Use real current date in Asia/Manila for relative words like today/tomorrow
    today = datetime.now(manila_tz)
    text_processed = preprocess_dates(text, today)
    prompt = f"""
    Return ONLY a JSON object (no markdown, no extra text) with the following keys for this booking request.
    
    Today's date is: {today.strftime("%Y-%m-%d")}
    
    Keys:
    - intent: "book" (add booking), "check" (list dates), "cancel" (remove booking), or "report" (financial summary)
    - guest: Primary guest name(s). Use "Name (Age)" format if age is known. Separate multiple people with semicolons (;).
    - checkin: Check-in date (MUST be YYYY-MM-DD)
    - checkout: Check-out date (MUST be YYYY-MM-DD)
    - amount: Total amount
    - vehicle: Vehicle info
    - visitors: Extra names. Use "Name (Age)" format. Separate with semicolons (;).
    - dp: Downpayment
    
    If specific year isn't mentioned, assume {today.year}. If only a month is mentioned (e.g., "March"), 
    set checkin to the 1st of that month and checkout to the last day of that month.
    
    IMPORTANT: For 'guest' and 'visitors', DO NOT uses commas to separate people; use semicolons ONLY. Example: "John Doe (25); Jane Smith".
    
    Request: "{text_processed}"
    """
    
    try:
        print("\n[DEBUG] Incoming booking text:")
        print(text)
        print("[DEBUG] Preprocessed text:")
        print(text_processed)
        print("[DEBUG] Prompt to agent:")
        print(prompt)
        cmd = [OPENCLAW_BIN, "agent", "--agent", "main", "--message", prompt]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        print(f"[DEBUG] Subprocess return code: {result.returncode}")
        print(f"[DEBUG] Agent stdout:")
        print(result.stdout)
        print(f"[DEBUG] Agent stderr:")
        print(result.stderr)
        # Extract JSON from output (OpenClaw might have some spinner chars or text before JSON)
        output = result.stdout.strip()
        # Find the first { and last }
        match = re.search(r'\{.*\}', output, re.DOTALL)
        if match:
            json_str = match.group(0)
            print("[DEBUG] JSON extracted:")
            print(json_str)
            return json.loads(json_str)
        if result.returncode != 0:
            return {"error": f"OpenClaw error: {result.stderr}"}
        else:
            print("[DEBUG] NO JSON FOUND! Output was:")
            print(output)
            return {"error": "No JSON found in response", "raw": output}
    except Exception as e:
        print("[DEBUG] Exception in parser:")
        print(str(e))
        return {"error": f"Exception: {str(e)}"}

if __name__ == "__main__":
    import sys
    result = parse_booking(sys.argv[1]) if len(sys.argv) > 1 else {"error": "No text provided"}
    if isinstance(result, dict):
        # force ONLY a pure JSON as output, no extraneous lines
        sys.stdout.write(json.dumps(result, ensure_ascii=False))
    else:
        # if got multi-line output, try to extract JSON lines
        import re, json
        match = re.search(r'\{.*\}', str(result), re.DOTALL)
        if match:
            sys.stdout.write(match.group(0))
        else:
            sys.stdout.write(json.dumps({"error": "No valid JSON extracted", "debug": str(result)}))
