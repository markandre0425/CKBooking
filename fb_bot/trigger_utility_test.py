import os
import requests
import json
from dotenv import load_dotenv

load_dotenv()

FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN")
RECIPIENT_ID = "6170619766304520"  # Latest guest ID from DB po

def trigger_test_call():
    """Sends a message with messaging_type='UTILITY' to satisfy Facebook App Review requirements."""
    url = f"https://graph.facebook.com/v21.0/me/messages?access_token={FB_PAGE_ACCESS_TOKEN}"
    
    # Payload specifically using 'UTILITY' to trigger the 1/1 requirement
    payload = {
        "recipient": {"id": RECIPIENT_ID},
        "message": {"text": "This is an automated Utility Test Message for CK Transient Inn App Review. 🙏"},
        "messaging_type": "UTILITY"
    }
    
    print(f"🚀 Triggering Utility API call for {RECIPIENT_ID}...")
    res = requests.post(url, json=payload)
    
    if res.status_code == 200:
        print("✅ SUCCESS: Utility API test call completed!")
        print(f"Response: {res.text}")
    else:
        print(f"❌ FAILED: Status {res.status_code}")
        print(f"Error: {res.text}")

if __name__ == "__main__":
    trigger_test_call()
