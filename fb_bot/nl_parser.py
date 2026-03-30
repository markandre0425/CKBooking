import subprocess
import json
import sys
import re

# Path to the openclaw binary
OPENCLAW_BIN = "/home/andre/.npm-global/bin/openclaw"

def parse_booking(text):
    """
    Parses a natural language booking request using OpenClaw Agent.
    """
    prompt = f"""
    Return ONLY a JSON object (no markdown, no extra text) with the following keys for this booking request.
    
    Today's date is: 2026-03-16
    
    Keys:
    - intent: "book" (add booking), "check" (list dates), "cancel" (remove booking), or "report" (financial summary)
    - guest: Primary guest name(s). Use "Name (Age)" format if age is known. Separate multiple people with semicolons (;).
    - checkin: Check-in date (MUST be YYYY-MM-DD)
    - checkout: Check-out date (MUST be YYYY-MM-DD)
    - amount: Total amount
    - vehicle: Vehicle info
    - visitors: Extra names. Use "Name (Age)" format. Separate with semicolons (;).
    - dp: Downpayment
    
    If specific year isn't mentioned, assume 2026. If only a month is mentioned (e.g., "March"), 
    set checkin to the 1st of that month and checkout to the last day of that month.
    
    IMPORTANT: For 'guest' and 'visitors', DO NOT uses commas to separate people; use semicolons ONLY. Example: "John Doe (25); Jane Smith".
    
    Request: "{text}"
    """
    
    try:
        cmd = [OPENCLAW_BIN, "agent", "--agent", "main", "--message", prompt]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode != 0:
            return {"error": f"OpenClaw error: {result.stderr}"}
            
        # Extract JSON from output (OpenClaw might have some spinner chars or text before JSON)
        output = result.stdout.strip()
        # Find the first { and last }
        match = re.search(r'\{.*\}', output, re.DOTALL)
        if match:
            json_str = match.group(0)
            return json.loads(json_str)
        else:
            return {"error": "No JSON found in response", "raw": output}
            
    except Exception as e:
        return {"error": f"Exception: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(parse_booking(sys.argv[1])))
    else:
        print(json.dumps({"error": "No text provided"}))
