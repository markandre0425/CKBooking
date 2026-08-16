"""
local_image_engine.py
Core rendering and parsing engine for CK Transient Inn local image generator.
Supports macOS and Linux font fallbacks, smart chat extraction, and rate calculations.
"""

from PIL import Image, ImageDraw, ImageFont
import os
import re
import io
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import pytz

manila_tz = pytz.timezone('Asia/Manila')

ROOT_DIR = Path(__file__).resolve().parent
POSSIBLE_TEMPLATE_DIRS = [
    ROOT_DIR / "assets",
    ROOT_DIR
]

# ── TEMPLATE RESOLUTION ──────────────────────────────────────────────────────
def get_template_path(filename: str) -> Optional[Path]:
    for directory in POSSIBLE_TEMPLATE_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return candidate
    return None

# ── CONFIGURATION TABLES ────────────────────────────────────────────────────
NEW_RECEIPT_CONFIG = {
    "template": "New Receipt.jpeg",
    "fonts": {
        "default": 16,
        "bold": 16,
        "large": 20,
        "small": 13
    },
    "fields": {
        "guest_name": {"pos": (200, 300), "font": "bold", "max_width": 320},
        "date_issued": {"pos": (200, 315), "font": "default", "max_width": 320},
        "checkin": {"pos": (200, 347), "font": "default", "max_width": 320},
        "checkout": {"pos": (560, 283), "font": "default", "max_width": 180},
        "pax": {"pos": (560, 315), "font": "default", "max_width": 180},
        "qty": {"pos": (330, 448), "font": "default", "max_width": 100},
        "rate": {"pos": (455, 448), "font": "default", "max_width": 120},
        "amount": {"pos": (615, 448), "font": "default", "max_width": 120},
        "dp": {"pos": (615, 498), "font": "default", "max_width": 120},
        "security_deposit": {"pos": (615, 548), "font": "default", "max_width": 120},
        "amount_words": {"pos": (215, 616), "font": "small", "max_width": 450, "fill": "#333333"},
        "balance_total": {"pos": (565, 588), "font": "large", "max_width": 160}
    },
    "visitor_list": {
        "start_pos": (200, 700),
        "y_step": 22,
        "max_rows": 5,
        "columns": {
            "name": {"offset": 0, "max_width": 340},
            "age": {"offset": 410, "max_width": 60}
        }
    }
}

# ── CLASSIC RECEIPT CONFIGURATION (Temporarily commented out) ───────────────
# RECEIPT_CONFIG = {
#     "fonts": {"default": 25, "header": 30},
#     "fields": {
#         "checkin": {"pos": (200, 327), "type": "date"},
#         "checkout": {"pos": (200, 370), "type": "date"},
#         "total_guests": {"pos": (200, 415), "type": "text"},
#         "vehicle": {"pos": (200, 458), "type": "text"},
#         "amount": {"pos": (610, 863), "type": "currency"},
#         "dp": {"pos": (610, 1008), "type": "currency"},
#         "balance": {"pos": (610, 1118), "type": "currency"},
#     },
#     "visitor_list": {
#         "start_pos": (80, 623),
#         "y_step": 30,
#         "max_rows": 5,
#         "columns": {
#             "name": {"offset": 0, "max_width": 500},
#             "age": {"offset": 535, "max_width": 60}
#         }
#     }
# }

def number_to_words_pesos(num: int) -> str:
    """Converts a number into English words with Pesos suffix."""
    if num <= 0:
        return "Zero Pesos Only"
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
            "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    
    def helper(n: int) -> str:
        if n >= 1000000:
            rem = helper(n % 1000000)
            return helper(n // 1000000) + " Million" + (" " + rem if rem else "")
        elif n >= 1000:
            rem = helper(n % 1000)
            return helper(n // 1000) + " Thousand" + (" " + rem if rem else "")
        elif n >= 100:
            rem = helper(n % 100)
            return helper(n // 100) + " Hundred" + (" " + rem if rem else "")
        elif n >= 20:
            return tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")
        else:
            return ones[n]
            
    words = helper(num).strip()
    words = " ".join(words.split())
    return f"{words} Pesos Only"

AUTH_CONFIG = {
    "fonts": {"default": 25},
    "fields": {
        "current_date": {"pos": (140, 250), "type": "current_date"},
        "guest_header": {"pos": (400, 368), "type": "text", "max_width": 400},
        "vehicle_model": {"pos": (210, 393), "type": "text", "max_width": 450},
        "vehicle_plate": {"pos": (710, 393), "type": "text", "max_width": 200},
        "stay_duration": {"pos": (415, 422), "type": "text"},
        "checkin": {"pos": (605, 422), "type": "date"},
        "checkout": {"pos": (842, 422), "type": "date"},
    },
    "visitor_list": {
        "start_pos": (150, 513),
        "y_step": 30,
        "max_rows": 3,
        "columns": {
            "name": {"offset": 0, "max_width": 380},
            "age": {"offset": 400, "max_width": 60},
            "id": {"offset": 580, "max_width": 200}
        }
    }
}

# ── FONT RESOLUTION ─────────────────────────────────────────────────────────
def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Finds available high-res TrueType font across macOS, Linux, and Windows."""
    candidates = [
        # macOS paths
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        # Linux paths
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        # Windows paths
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\arial.ttf"
    ]
    
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()

# ── DATE FORMATTING ─────────────────────────────────────────────────────────
def format_date(date_str: str) -> str:
    """Formats date to Month Day, Year (e.g. May 10, 2026) to match CK Transient template standard."""
    if not date_str:
        return ""
    date_str = str(date_str).strip()
    
    # Try ISO substring match
    iso_match = re.search(r'(\d{4})-(\d{2})-(\d{2})', date_str)
    if iso_match:
        try:
            dt = datetime.strptime(iso_match.group(0), "%Y-%m-%d")
            return f"{dt.strftime('%B')} {dt.day}, {dt.year}"
        except ValueError:
            pass

    patterns = [
        ("%Y-%m-%d", "%B %d, %Y"),
        ("%Y/%m/%d", "%B %d, %Y"),
        ("%m/%d/%Y", "%B %d, %Y"),
        ("%d/%m/%Y", "%B %d, %Y"),
        ("%B %d, %Y", "%B %d, %Y"),
        ("%b %d, %Y", "%B %d, %Y"),
        ("%B %d %Y", "%B %d, %Y"),
        ("%b %d %Y", "%B %d, %Y"),
        ("%B/%d/%Y", "%B %d, %Y"),
    ]
    
    for in_fmt, _ in patterns:
        try:
            dt = datetime.strptime(date_str, in_fmt)
            return f"{dt.strftime('%B')} {dt.day}, {dt.year}"
        except ValueError:
            continue
            
    return date_str

def parse_iso_date(date_str: str) -> Optional[datetime]:
    """Helper to parse a string into a standard datetime."""
    if not date_str:
        return None
    date_str = str(date_str).strip()
    
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%B/%d/%Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    iso_match = re.search(r'(\d{4})-(\d{2})-(\d{2})', date_str)
    if iso_match:
        try:
            return datetime.strptime(iso_match.group(0), "%Y-%m-%d")
        except ValueError:
            pass
    return None

# ── PRICING & RATE CALCULATOR ───────────────────────────────────────────────
PH_HOLIDAYS_2026 = {
    "2026-01-01", "2026-01-02", "2026-02-17", "2026-04-02", "2026-04-03",
    "2026-04-04", "2026-04-09", "2026-05-01", "2026-06-12", "2026-08-31",
    "2026-11-01", "2026-11-02", "2026-11-30", "2026-12-08", "2026-12-24",
    "2026-12-25", "2026-12-30", "2026-12-31"
}

def is_peak_season(date_obj: datetime) -> bool:
    """Peak season: Dec 1 - Jan 15, Holy Week, Panagbenga (Feb)."""
    m, d = date_obj.month, date_obj.day
    if m == 12:
        return True
    if m == 1 and d <= 15:
        return True
    if m == 2:  # Panagbenga Festival Month
        return True
    return False

def calculate_stay_details(checkin_str: str, checkout_str: str, dp: int = 0) -> Dict[str, Any]:
    """Calculates stay duration (nights), total pricing, and remaining balance."""
    dt_in = parse_iso_date(checkin_str)
    dt_out = parse_iso_date(checkout_str)
    
    if not dt_in or not dt_out or dt_out <= dt_in:
        return {
            "nights": 1,
            "duration_days": 1,
            "rate_breakdown": [],
            "total_amount": 1500,
            "dp": dp,
            "balance": max(0, 1500 - dp)
        }
    
    nights = (dt_out - dt_in).days
    total_amount = 0
    breakdown = []
    
    curr = dt_in
    while curr < dt_out:
        d_str = curr.strftime("%Y-%m-%d")
        is_weekend = curr.weekday() in [4, 5, 6]  # Fri, Sat, Sun
        is_holiday = d_str in PH_HOLIDAYS_2026
        peak = is_peak_season(curr)
        
        if peak or is_weekend or is_holiday:
            nightly_rate = 1800
            tag = "Peak/Weekend"
        else:
            nightly_rate = 1500
            tag = "Regular Weekday"
            
        total_amount += nightly_rate
        breakdown.append({"date": d_str, "rate": nightly_rate, "type": tag})
        curr += timedelta(days=1)
        
    return {
        "nights": nights,
        "duration_days": nights,
        "rate_breakdown": breakdown,
        "total_amount": total_amount,
        "dp": dp,
        "balance": max(0, total_amount - dp)
    }

# ── SMART TEXT PARSER ───────────────────────────────────────────────────────
def split_raw_names(text: str) -> List[str]:
    if not text:
        return []
    cleaned = text.replace('&', ';').replace('\n', ';').replace(',', ';')
    cleaned = re.sub(r'\band\b', ';', cleaned, flags=re.IGNORECASE)
    parts = [p.strip() for p in cleaned.split(';') if p.strip()]
    return parts

def parse_single_visitor(entry: str) -> Dict[str, str]:
    """Parses visitor name, age, and ID from string like 'Mark Andre Steup (32) Driver License'."""
    entry = entry.strip()
    if not entry:
        return {"name": "", "age": "", "id": ""}
    
    # 1. Format: Name (Age) ID
    m1 = re.search(r'^(.*?)\s*\((\d+)\)\s*(.*)$', entry)
    if m1:
        return {
            "name": m1.group(1).strip().title(),
            "age": m1.group(2).strip(),
            "id": m1.group(3).strip().title() or "N/A"
        }
    
    # 2. Format: Name Age ID (space delimited)
    m2 = re.search(r'^(.*?)\s+(\d{1,3})\s+(.*)$', entry)
    if m2:
        return {
            "name": m2.group(1).strip().title(),
            "age": m2.group(2).strip(),
            "id": m2.group(3).strip().title() or "N/A"
        }

    # 3. Format: Name (Age)
    m3 = re.search(r'^(.*?)\s*\((\d+)\)$', entry)
    if m3:
        return {
            "name": m3.group(1).strip().title(),
            "age": m3.group(2).strip(),
            "id": "N/A"
        }
        
    return {"name": entry.title(), "age": "", "id": "N/A"}

def parse_vehicle_text(vehicle_text: str) -> Tuple[str, str]:
    """Extracts vehicle model and plate number."""
    if not vehicle_text or vehicle_text.lower() in ["not provided", "n/a", "none", "no vehicle"]:
        return "N/A", "N/A"
    
    if " - " in vehicle_text:
        parts = vehicle_text.split(" - ", 1)
        return parts[0].strip(), parts[1].strip()
    elif "-" in vehicle_text:
        parts = vehicle_text.split("-", 1)
        return parts[0].strip(), parts[1].strip()
    
    # Plate regex like ABC 1234 or ABC-1234
    plate_match = re.search(r'([A-Za-z]{2,3}[\s-]?\d{3,4})', vehicle_text)
    if plate_match:
        plate = plate_match.group(1).upper()
        model = vehicle_text.replace(plate_match.group(0), '').strip(" -:,\t")
        return model or "Vehicle", plate
        
    return vehicle_text.strip(), "N/A"

def parse_chat_booking_text(raw_text: str) -> Dict[str, Any]:
    """Intelligently parses unstructured booking message / chat conversation."""
    result = {
        "guest": "",
        "checkin": "",
        "checkout": "",
        "total_guests": "",
        "vehicle_model": "N/A",
        "vehicle_plate": "N/A",
        "amount": 0,
        "dp": 0,
        "balance": 0,
        "visitors": []
    }
    
    lines = [l.strip() for l in raw_text.split('\n') if l.strip()]
    full_text = " " + raw_text + " "

    # 1. Dates Extraction (YYYY-MM-DD or Month DD, YYYY)
    date_matches = re.findall(r'(\d{4}-\d{2}-\d{2})', raw_text)
    if len(date_matches) >= 2:
        result["checkin"] = date_matches[0]
        result["checkout"] = date_matches[1]
    else:
        date_range_match = re.search(r'(\d{4}-\d{2}-\d{2})\s*(?:to|until|-)\s*(\d{4}-\d{2}-\d{2})', raw_text, re.IGNORECASE)
        if date_range_match:
            result["checkin"] = date_range_match.group(1)
            result["checkout"] = date_range_match.group(2)
        else:
            # Check for words like "March 15 to March 17, 2026"
            text_date_range = re.findall(r'([A-Za-z]+\s+\d{1,2}(?:,\s*\d{4})?)', raw_text)
            if len(text_date_range) >= 2:
                d1 = parse_iso_date(text_date_range[0])
                d2 = parse_iso_date(text_date_range[1])
                if d1: result["checkin"] = d1.strftime("%Y-%m-%d")
                if d2: result["checkout"] = d2.strftime("%Y-%m-%d")

    # 2. Amounts & Downpayment
    amt_match = re.search(r'(?:total|amount|price|rent)[\s:]*(?:php|p|₱)?\s*([\d,]+)', full_text, re.IGNORECASE)
    if amt_match:
        try:
            result["amount"] = int(amt_match.group(1).replace(',', ''))
        except ValueError:
            pass
            
    dp_match = re.search(r'(?:downpayment|deposit|dp|paid)[\s:]*(?:php|p|₱)?\s*([\d,]+)', full_text, re.IGNORECASE)
    if dp_match:
        try:
            result["dp"] = int(dp_match.group(1).replace(',', ''))
        except ValueError:
            pass

    # 3. Vehicle parsing
    veh_match = re.search(r'(?:vehicle|car|van|motorcycle|auto)[\s:]*([^\n\r,;]+)', raw_text, re.IGNORECASE)
    if veh_match:
        model, plate = parse_vehicle_text(veh_match.group(1))
        result["vehicle_model"] = model
        result["vehicle_plate"] = plate

    # 4. Guest / Visitors parsing
    # Look for explicitly labeled sections or lists
    visitor_entries = []
    
    # Try finding lines with names & ages or visitors label
    in_visitor_block = False
    for line in lines:
        if re.search(r'^(?:guest|name|primary guest)[\s:]+(.*)$', line, re.IGNORECASE):
            guest_raw_text = re.sub(r'^(?:guest|name|primary guest)[\s:]+', '', line, flags=re.IGNORECASE).strip()
            if guest_raw_text and not result["guest"]:
                parsed = parse_single_visitor(guest_raw_text)
                result["guest"] = parsed["name"]
                if parsed["age"] or parsed["id"] != "N/A":
                    visitor_entries.append(parsed)
            continue
            
        if re.search(r'^(?:visitors|companion|guests|additional guests)[\s:]*', line, re.IGNORECASE):
            in_visitor_block = True
            after = re.sub(r'^(?:visitors|companion|guests|additional guests)[\s:]*', '', line, flags=re.IGNORECASE).strip()
            if after:
                for sub in split_raw_names(after):
                    visitor_entries.append(parse_single_visitor(sub))
            continue
            
        if in_visitor_block:
            # Stop if encountering another labeled field
            if re.search(r'^(?:dates|date|checkin|check-in|checkout|check-out|vehicle|car|van|amount|dp|total|downpayment|balance|deposit|payment):', line, re.IGNORECASE):
                in_visitor_block = False
            else:
                for sub in split_raw_names(line):
                    parsed = parse_single_visitor(sub)
                    if parsed["name"] and ":" not in parsed["name"] and not re.search(r'\b(?:total|php|amount|deposit|vehicle|checkin|checkout)\b', parsed["name"], re.IGNORECASE):
                        visitor_entries.append(parsed)
                        
    # If no visitor entries found from labeled lines, search for bulleted / comma separated lines
    if not visitor_entries:
        for line in lines:
            if re.search(r'\((\d+)\)', line) or re.search(r'\b(?:id|license|passport|umid|tin|sss|national id)\b', line, re.IGNORECASE):
                for sub in split_raw_names(line):
                    parsed = parse_single_visitor(sub)
                    if parsed["name"] and parsed["name"].lower() not in ["visitors", "guest", "details"]:
                        visitor_entries.append(parsed)
                        
    # If primary guest is still blank, take the first visitor entry
    if not result["guest"] and visitor_entries:
        result["guest"] = visitor_entries[0]["name"]
        
    result["visitors"] = visitor_entries
    
    active_companions = [v for v in visitor_entries if v.get("name", "").strip()]
    guest_name = (result["guest"] or "").strip()
    count = 0
    if guest_name and guest_name != "N/A":
        count += 1
    for v in active_companions:
        if guest_name and v.get("name", "").strip().lower() == guest_name.lower():
            continue
        count += 1
    if count == 0:
        count = 1
    result["total_guests"] = str(count)
    
    # Auto-calculate rates if checkin/checkout present
    if result["checkin"] and result["checkout"]:
        calc = calculate_stay_details(result["checkin"], result["checkout"], result["dp"])
        if result["amount"] == 0:
            result["amount"] = calc["total_amount"]
        result["balance"] = max(0, result["amount"] - result["dp"])
    else:
        result["balance"] = max(0, result["amount"] - result["dp"])
        
    return result

# ── DRAWING UTILITIES ───────────────────────────────────────────────────────
def draw_text_autofit(draw: ImageDraw.ImageDraw, pos: Tuple[int, int], text: str, 
                       fill: str = "black", font_size: int = 25, 
                       max_width: Optional[int] = None, bold: bool = False,
                       bg_color: Optional[str] = None, bg_padding: int = 2):
    """Draws text on PIL image with autofit and optional background plate."""
    text = str(text or "")
    if not text:
        return
    current_size = font_size
    font = get_font(current_size, bold=bold)
    
    if max_width:
        while current_size > 9:
            bbox = draw.textbbox(pos, text, font=font)
            width = bbox[2] - bbox[0]
            if width <= max_width:
                break
            current_size -= 1
            font = get_font(current_size, bold=bold)
            
    if bg_color:
        bbox = draw.textbbox(pos, text, font=font)
        draw.rectangle((bbox[0] - bg_padding, bbox[1] - bg_padding, bbox[2] + bg_padding, bbox[3] + bg_padding), fill=bg_color)
        
    draw.text(pos, text, fill=fill, font=font)

# ── IMAGE GENERATION ────────────────────────────────────────────────────────
def generate_new_receipt_image(data: Dict[str, Any]) -> Image.Image:
    """Generates the modern Receipt image using the New Receipt.jpeg template."""
    tmpl_path = get_template_path(NEW_RECEIPT_CONFIG["template"])
    if not tmpl_path:
        raise FileNotFoundError(f"Could not find {NEW_RECEIPT_CONFIG['template']} in assets directory.")
        
    img = Image.open(tmpl_path).convert("RGBA")
    draw = ImageDraw.Draw(img)
    cfg = NEW_RECEIPT_CONFIG
    
    # 1. Prepare values
    amount_val = int(data.get("amount", 0) or 0)
    dp_val = int(data.get("dp", 0) or 0)
    balance_val = int(data.get("balance", max(0, amount_val - dp_val)) or 0)
    
    dt_in = parse_iso_date(data.get("checkin", ""))
    dt_out = parse_iso_date(data.get("checkout", ""))
    nights = (dt_out - dt_in).days if (dt_in and dt_out and dt_out > dt_in) else int(data.get("nights", data.get("duration_days", 1)) or 1)
    
    visitors = data.get("visitors", [])
    active_visitors = [v for v in visitors if v.get("name", "").strip()]
    guest_name = str(data.get("guest", "")).strip()
    
    count = 0
    if guest_name and guest_name != "N/A":
        count += 1
    for v in active_visitors:
        if guest_name and v.get("name", "").strip().lower() == guest_name.lower():
            continue
        count += 1
    if count == 0:
        count = 1
        
    pax_count = str(data.get("total_guests") or count)
    
    now_m = datetime.now(manila_tz)
    date_issued_str = format_date(data.get("date_issued", "")) or f"{now_m.strftime('%B')} {now_m.day}, {now_m.year}"
    
    # Average nightly rate
    rate_val = int(amount_val / nights) if nights > 0 and amount_val > 0 else 1800
    
    amount_in_words_str = data.get("amount_words") or number_to_words_pesos(balance_val if balance_val > 0 else amount_val)

    fields_map = {
        "guest_name": str(data.get("guest", "") or (visitors[0].get("name") if visitors else "N/A")),
        "date_issued": date_issued_str,
        "checkin": format_date(data.get("checkin", "")),
        "checkout": format_date(data.get("checkout", "")),
        "pax": f"{pax_count} Pax",
        "qty": f"{nights} Nights" if nights > 1 else f"{nights} Night",
        "rate": f"PHP {rate_val:,}",
        "amount": f"PHP {amount_val:,}",
        "dp": f"PHP {dp_val:,}",
        "security_deposit": str(data.get("security_deposit", "N/A")),
        "amount_words": amount_in_words_str,
        "balance_total": f"{balance_val:,}"
    }
    
    # Draw configured fields sorted by z_index (lower numbers drawn first, higher numbers drawn on top)
    sorted_fields = sorted(cfg["fields"].items(), key=lambda item: item[1].get("z_index", 0))
    for field_name, field_cfg in sorted_fields:
        field_value = fields_map.get(field_name, "")
        if not field_value:
            continue
        f_type = field_cfg.get("font", "default")
        f_size = cfg["fonts"].get(f_type, cfg["fonts"]["default"])
        f_bold = (f_type == "bold" or f_type == "large")
        f_color = field_cfg.get("fill", "black")
        bg_col = field_cfg.get("bg_color")
        
        draw_text_autofit(
            draw, field_cfg["pos"], field_value,
            fill=f_color, font_size=f_size,
            max_width=field_cfg.get("max_width"),
            bold=f_bold,
            bg_color=bg_col
        )
        
    # Draw Visitors table (up to 5 rows)
    v_cfg = cfg["visitor_list"]
    display_visitors = active_visitors if active_visitors else ([{"name": data.get("guest"), "age": ""}] if data.get("guest") else [])
    
    for i, visitor in enumerate(display_visitors[:v_cfg["max_rows"]]):
        row_y_pos = v_cfg["start_pos"][1] + (i * v_cfg["y_step"])
        v_name = visitor.get("name", "")
        v_age = str(visitor.get("age", ""))
        
        name_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["name"]["offset"], row_y_pos)
        draw_text_autofit(draw, name_pos, v_name, "black", cfg["fonts"]["small"], v_cfg["columns"]["name"]["max_width"])
        
        if v_age:
            age_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["age"]["offset"], row_y_pos)
            draw_text_autofit(draw, age_pos, v_age, "black", cfg["fonts"]["small"], v_cfg["columns"]["age"]["max_width"])
            
    return img

def generate_receipt_image(data: Dict[str, Any]) -> Image.Image:
    """Generates Receipt image using the primary New Receipt.jpeg template."""
    return generate_new_receipt_image(data)

# ── CLASSIC RECEIPT RENDERER (Temporarily commented out) ────────────────────
# def generate_classic_receipt_image(data: Dict[str, Any]) -> Image.Image:
#     tmpl_path = get_template_path("Receipt.png")
#     if not tmpl_path:
#         raise FileNotFoundError("Could not find Receipt.png template in assets directory.")
#         
#     img = Image.open(tmpl_path).convert("RGBA")
#     draw = ImageDraw.Draw(img)
#     cfg = RECEIPT_CONFIG
#     
#     fields_map = {
#         "checkin": format_date(data.get("checkin", "")),
#         "checkout": format_date(data.get("checkout", "")),
#         "total_guests": str(data.get("total_guests", "")),
#         "vehicle": str(data.get("vehicle", "N/A")),
#         "amount": f"PHP {int(data.get('amount', 0)):,}",
#         "dp": f"PHP {int(data.get('dp', 0)):,}",
#         "balance": f"PHP {int(data.get('balance', max(0, int(data.get('amount', 0)) - int(data.get('dp', 0))))):,}"
#     }
#     
#     for field_name, field_cfg in cfg["fields"].items():
#         field_value = fields_map.get(field_name, "N/A")
#         draw_text_autofit(
#             draw, field_cfg["pos"], field_value,
#             fill="black", font_size=cfg["fonts"]["default"],
#             max_width=field_cfg.get("max_width")
#         )
#         
#     v_cfg = cfg["visitor_list"]
#     visitors = data.get("visitors", [])
#     if not visitors and data.get("guest"):
#         visitors = [{"name": data.get("guest"), "age": "", "id": "N/A"}]
#         
#     for i, visitor in enumerate(visitors[:v_cfg["max_rows"]]):
#         row_y_pos = v_cfg["start_pos"][1] + (i * v_cfg["y_step"])
#         v_name = visitor.get("name", "")
#         v_age = str(visitor.get("age", ""))
#         
#         name_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["name"]["offset"], row_y_pos)
#         draw_text_autofit(draw, name_pos, v_name, "black", cfg["fonts"]["default"], v_cfg["columns"]["name"]["max_width"])
#         
#         if v_age:
#             age_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["age"]["offset"], row_y_pos)
#             draw_text_autofit(draw, age_pos, v_age, "black", cfg["fonts"]["default"], v_cfg["columns"]["age"]["max_width"])
#             
#     return img

def generate_auth_image(data: Dict[str, Any]) -> Image.Image:
    """Generates the Authorization image using the standard template."""
    tmpl_path = get_template_path("authorization.png")
    if not tmpl_path:
        raise FileNotFoundError("Could not find authorization.png template in assets directory.")
        
    img = Image.open(tmpl_path).convert("RGBA")
    draw = ImageDraw.Draw(img)
    cfg = AUTH_CONFIG
    
    # 1. Stay duration calculation
    dt_in = parse_iso_date(data.get("checkin", ""))
    dt_out = parse_iso_date(data.get("checkout", ""))
    duration_str = str((dt_out - dt_in).days) if (dt_in and dt_out and dt_out > dt_in) else str(data.get("duration_days", "1"))
    
    # 2. Vehicle info
    v_model = data.get("vehicle_model") or data.get("vehicle", "N/A")
    v_plate = data.get("vehicle_plate") or "N/A"
    
    # If vehicle has combined "Model - Plate", parse it
    if v_model and " - " in v_model and v_plate in ["N/A", ""]:
        parts = v_model.split(" - ", 1)
        v_model, v_plate = parts[0].strip(), parts[1].strip()

    # 3. Main Guest Header
    visitors = data.get("visitors", [])
    main_guest = data.get("guest") or (visitors[0].get("name") if visitors else "N/A")
    
    now_m = datetime.now(manila_tz)
    field_data = {
        "current_date": f"{now_m.strftime('%B')} {now_m.day}, {now_m.year}",
        "guest_header": main_guest,
        "vehicle_model": v_model,
        "vehicle_plate": v_plate,
        "stay_duration": duration_str,
        "checkin": format_date(data.get("checkin", "")),
        "checkout": format_date(data.get("checkout", "")),
    }
    
    for field_name, field_cfg in cfg["fields"].items():
        field_value = field_data.get(field_name, "N/A")
        draw_text_autofit(
            draw, field_cfg["pos"], field_value,
            fill="black", font_size=cfg["fonts"]["default"],
            max_width=field_cfg.get("max_width")
        )
        
    # 4. Fill extra visitors table (excluding primary guest, up to 3 extra visitors)
    v_cfg = cfg["visitor_list"]
    
    # Check if primary guest is index 0 in visitors list
    extra_visitors = []
    if visitors:
        if len(visitors) > 1 and visitors[0].get("name", "").lower() == main_guest.lower():
            extra_visitors = visitors[1:]
        elif len(visitors) > 1:
            extra_visitors = visitors
        elif visitors[0].get("name", "").lower() != main_guest.lower():
            extra_visitors = visitors

    for i, visitor in enumerate(extra_visitors[:v_cfg["max_rows"]]):
        row_y_pos = v_cfg["start_pos"][1] + (i * v_cfg["y_step"])
        v_name = visitor.get("name", "")
        v_age = str(visitor.get("age", ""))
        v_id = str(visitor.get("id") or visitor.get("id_type", "N/A"))
        
        name_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["name"]["offset"], row_y_pos)
        draw_text_autofit(draw, name_pos, v_name, "black", cfg["fonts"]["default"], v_cfg["columns"]["name"]["max_width"])
        
        if v_age:
            age_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["age"]["offset"], row_y_pos)
            draw_text_autofit(draw, age_pos, v_age, "black", cfg["fonts"]["default"], v_cfg["columns"]["age"]["max_width"])
            
        id_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["id"]["offset"], row_y_pos)
        draw_text_autofit(draw, id_pos, v_id, "black", cfg["fonts"]["default"], v_cfg["columns"]["id"]["max_width"])

    return img

def image_to_bytes(img: Image.Image, format: str = "PNG") -> bytes:
    """Converts a PIL Image object into bytes buffer."""
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    return buf.getvalue()
