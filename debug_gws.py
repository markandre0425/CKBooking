import json
import uuid
from fb_poster import run_openclaw_agent

def debug_gws():
    print("🦞 Debug: Running GWS Sanity Check...")
    prompt = (
        "Use the @persona-content-creator skill to create a new Google Sheet named 'CK_BOOKING_SANITY_TEST'. "
        "If you encounter an error, explain it in detail. If successful, give me the Web URL."
    )
    result = run_openclaw_agent(prompt)
    print("--- RAW AGENT OUTPUT ---")
    print(result)
    print("--- END ---")

if __name__ == "__main__":
    debug_gws()
