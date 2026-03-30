import sqlite3
import os
import re
from db_paths import get_db_path

DB_PATH = get_db_path()
FAQ_OUTPUT = "/home/andre/CKBOOKING/fb_bot/FAQ_RANKING.md"

# Categorization Keywords
CATEGORIES = {
    "💰 Rates & Pricing": ["how much", "hm", "rate", "price", "magkano", "promo", "discount"],
    "📍 Location & Directions": ["saan", "location", "address", "map", "nasaan", "papunta", "malayo", "distance"],
    "🏠 Amenities & Facilities": ["amenities", "wifi", "veranda", "terrace", "parking", "kitchen", "lutuan", "hot water"],
    "📅 Booking & Availability": ["available", "dates", "book", "reserve", "pax", "capacity", "slot"],
    "🕒 Policies & Times": ["checkin", "checkout", "oras", "time", "policy", "rules", "deposit"]
}

def generate_faq_ranking():
    if not os.path.exists(DB_PATH):
        print(f"❌ Error: Database not found at {DB_PATH}")
        return

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 1. Fetch all guest queries
        cursor.execute("SELECT guest_query FROM successful_interactions")
        rows = cursor.fetchall()
        total_inquiries = len(rows)
        
        counts = {cat: 0 for cat in CATEGORIES.keys()}
        counts["❓ General Inquiries"] = 0
        
        # 2. Categorize (Very basic keyword matching)
        for row in rows:
            query = row['guest_query'].lower()
            found = False
            for cat, keywords in CATEGORIES.items():
                if any(k in query for k in keywords):
                    counts[cat] += 1
                    found = True
                    break
            if not found:
                counts["❓ General Inquiries"] += 1
        
        # 3. Sort by Frequency
        sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        
        # 4. Generate Markdown
        with open(FAQ_OUTPUT, "w") as f:
            f.write(f"# 📊 Joy's Guest Insight: FAQ Rankings\n\n")
            f.write(f"Analyzed **{total_inquiries}** human-verified interactions across your booking history.\n\n")
            f.write(f"| Rank | Category | Inquiry Count | Frequency |\n")
            f.write(f"| :--- | :--- | :--- | :--- |\n")
            
            for i, (cat, count) in enumerate(sorted_counts, 1):
                pct = (count / total_inquiries * 100) if total_inquiries > 0 else 0
                bar = "█" * int(pct/5) if count > 0 else ""
                f.write(f"| {i} | {cat} | {count} | {pct:.1f}% {bar} |\n")
            
            f.write(f"\n\n*Updated: {os.popen('date').read().strip()}*\n")
            f.write(f"\n> [!TIP]\n")
            f.write(f"> Joy uses these top concerns to automatically improve her sales pitch po! 🌸\n")
            
        print(f"✅ FAQ Ranking updated at {FAQ_OUTPUT}")
        conn.close()
        
    except Exception as e:
        print(f"❌ Error generating FAQ: {e}")

if __name__ == "__main__":
    generate_faq_ranking()
