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
from typing import List, Dict, Any, Optional, Tuple, Union
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    manila_tz = ZoneInfo('Asia/Manila')
except Exception:
    try:
        import pytz  # type: ignore
        manila_tz = pytz.timezone('Asia/Manila')
    except Exception:
        manila_tz = timezone(timedelta(hours=8))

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
    "fonts": {
        "default": 32,
        "bold": 32,
        "checkbox": 28,
    },
    # ── Section 1: Lead Guest Information ──
    "section_1_lead_guest": {
        "date_of_application": {"pos": (580, 450), "type": "current_date"},
        "bldg_unit_no": {"pos": (1780, 450), "type": "text"},
        "lead_guest_name": {"pos": (580, 540), "type": "text", "max_width": 800},
        "lead_guest_contact": {"pos": (1880, 540), "type": "text", "max_width": 450},
        "arrival_date": {"pos": (360, 710), "type": "date"},
        "departure_date": {"pos": (1100, 710), "type": "date"},
    },
    # ── Section 2: Guest List (Visitors / Companions Table) ──
    "section_2_guest_list": {
        "start_pos": (310, 945),
        "y_step": 60,
        "max_rows": 6,
        "columns": {
            "full_name_of_guest": {"offset": 0, "max_width": 850},
            "age": {"offset": 1020, "max_width": 100},
            "type_of_valid_id": {"offset": 1210, "max_width": 800}
        }
    },
    # ── Section 3: Vehicle and Pet Information ──
    "section_3_vehicle_and_pet": {
        # Vehicle Checkboxes & Details
        "vehicle_entering_yes": {"pos": (675, 1414), "type": "checkbox"},
        "vehicle_entering_no": {"pos": (575, 1414), "type": "checkbox"},
        "vehicle_type_model": {"pos": (560, 1515), "type": "text", "max_width": 800},
        "plate_no": {"pos": (400, 1600), "type": "text", "max_width": 450},
        
        # Pet Checkboxes & Details (Default: No Pets)
        "pet_accompanying_yes": {"pos": (1921, 1414), "type": "checkbox"},
        "pet_accompanying_no": {"pos": (1821, 1414), "type": "checkbox"},
        "pet_type_cat": {"pos": (1728, 1530), "type": "checkbox"},
        "pet_type_dog": {"pos": (1828, 1530), "type": "checkbox"},
        "no_of_pets": {"pos": (2160, 1530), "type": "text"}
    },
    # ── Section 5: Acknowledgment and Signatures ──
    "section_5_signatures": {
        "unit_owner_printed_name": {"pos": (440, 3465), "type": "text"},
        "visitor_lead_guest_printed_name": {"pos": (1600, 3465), "type": "text"}
    }
}

# ── FONT RESOLUTION ─────────────────────────────────────────────────────────
def get_font(size: int, bold: bool = False) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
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
    date_str = date_str.strip()
    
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
    date_str = date_str.strip()
    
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
    result: Dict[str, Any] = {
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
    visitor_entries: List[Dict[str, str]] = []
    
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
    guest_name = str(result["guest"] or "").strip()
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
    amt = int(result["amount"]) if isinstance(result["amount"], (int, float, str)) and str(result["amount"]).isdigit() else 0
    dp = int(result["dp"]) if isinstance(result["dp"], (int, float, str)) and str(result["dp"]).isdigit() else 0
    if result["checkin"] and result["checkout"]:
        calc = calculate_stay_details(str(result["checkin"]), str(result["checkout"]), dp)
        if amt == 0:
            amt = int(calc["total_amount"])
            result["amount"] = amt
        result["balance"] = max(0, amt - dp)
    else:
        result["balance"] = max(0, amt - dp)
        
    # 5. Contact / Phone parsing
    phone_match = re.search(r'(?:contact|phone|mobile|cell|cel|number|no\.?|cp)[\s:]*([+\d\s\-()]{7,20})', raw_text, re.IGNORECASE)
    if not phone_match:
        phone_match = re.search(r'(\+?63[\s\-]?9\d{2}[\s\-]?\d{3}[\s\-]?\d{4}|09\d{2}[\s\-]?\d{3}[\s\-]?\d{4})', raw_text)
    if phone_match:
        result["contact_info"] = phone_match.group(1).strip()
        result["contact"] = result["contact_info"]

    return result

# ── DRAWING UTILITIES ───────────────────────────────────────────────────────
def draw_text_autofit(draw: ImageDraw.ImageDraw, pos: Tuple[int, int], text: str, 
                       fill: str = "black", font_size: int = 25, 
                       max_width: Optional[int] = None, bold: bool = False,
                       bg_color: Optional[str] = None, bg_padding: int = 2):
    """Draws text on PIL image with autofit and optional background plate."""
    if not text:
        return
    text = text.strip()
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
    tmpl_path = get_template_path(str(NEW_RECEIPT_CONFIG["template"]))
    if not tmpl_path:
        raise FileNotFoundError(f"Could not find {NEW_RECEIPT_CONFIG['template']} in assets directory.")
        
    img = Image.open(tmpl_path).convert("RGBA")
    draw = ImageDraw.Draw(img)
    cfg: Dict[str, Any] = NEW_RECEIPT_CONFIG
    fonts_cfg: Dict[str, int] = cfg["fonts"]
    default_font_sz: int = fonts_cfg.get("default", 16)
    
    # 1. Prepare values
    amount_val = int(data.get("amount", 0) or 0)
    dp_val = int(data.get("dp", 0) or 0)
    balance_val = int(data.get("balance", max(0, amount_val - dp_val)) or 0)
    
    dt_in = parse_iso_date(str(data.get("checkin", "")))
    dt_out = parse_iso_date(str(data.get("checkout", "")))
    nights = (dt_out - dt_in).days if (dt_in and dt_out and dt_out > dt_in) else int(data.get("nights", data.get("duration_days", 1)) or 1)
    
    visitors = data.get("visitors", [])
    active_visitors = [v for v in visitors if isinstance(v, dict) and v.get("name", "").strip()]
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
    date_issued_str = format_date(str(data.get("date_issued", ""))) or f"{now_m.strftime('%B')} {now_m.day}, {now_m.year}"
    
    # Average nightly rate
    rate_val = int(amount_val / nights) if nights > 0 and amount_val > 0 else 1800
    
    amount_in_words_str = str(data.get("amount_words") or number_to_words_pesos(balance_val if balance_val > 0 else amount_val))

    fields_map: Dict[str, str] = {
        "guest_name": str(data.get("guest", "") or (visitors[0].get("name") if visitors else "N/A")),
        "date_issued": date_issued_str,
        "checkin": format_date(str(data.get("checkin", ""))),
        "checkout": format_date(str(data.get("checkout", ""))),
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
    fields_dict: Dict[str, Any] = cfg["fields"]
    sorted_fields = sorted(fields_dict.items(), key=lambda item: int(item[1].get("z_index", 0)))
    for field_name, field_cfg in sorted_fields:
        field_value = fields_map.get(field_name, "")
        if not field_value:
            continue
        f_type = str(field_cfg.get("font", "default"))
        f_size = int(fonts_cfg.get(f_type, default_font_sz))
        f_bold = (f_type == "bold" or f_type == "large")
        f_color = str(field_cfg.get("fill", "black"))
        bg_col = str(field_cfg["bg_color"]) if "bg_color" in field_cfg and field_cfg["bg_color"] is not None else None
        max_w = int(field_cfg["max_width"]) if "max_width" in field_cfg and field_cfg["max_width"] is not None else None
        
        pos_xy: Tuple[int, int] = (int(field_cfg["pos"][0]), int(field_cfg["pos"][1]))
        draw_text_autofit(
            draw, pos_xy, field_value,
            fill=f_color, font_size=f_size,
            max_width=max_w,
            bold=f_bold,
            bg_color=bg_col
        )
        
    # Draw Visitors table (up to 5 rows)
    v_cfg: Dict[str, Any] = cfg["visitor_list"]
    display_visitors = active_visitors if active_visitors else ([{"name": data.get("guest"), "age": ""}] if data.get("guest") else [])
    
    v_start_x = int(v_cfg["start_pos"][0])
    v_start_y = int(v_cfg["start_pos"][1])
    v_y_step = int(v_cfg["y_step"])
    v_max_rows = int(v_cfg["max_rows"])
    name_offset = int(v_cfg["columns"]["name"]["offset"])
    name_max_w = int(v_cfg["columns"]["name"]["max_width"])
    age_offset = int(v_cfg["columns"]["age"]["offset"])
    age_max_w = int(v_cfg["columns"]["age"]["max_width"])
    small_font_sz = int(fonts_cfg.get("small", 13))

    for i, visitor in enumerate(display_visitors[:v_max_rows]):
        row_y_pos = v_start_y + (i * v_y_step)
        v_name = str(visitor.get("name", "") or "")
        v_age = str(visitor.get("age", "") or "")
        
        name_pos = (v_start_x + name_offset, row_y_pos)
        draw_text_autofit(draw, name_pos, v_name, "black", small_font_sz, name_max_w)
        
        if v_age:
            age_pos = (v_start_x + age_offset, row_y_pos)
            draw_text_autofit(draw, age_pos, v_age, "black", small_font_sz, age_max_w)
            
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
    tmpl_path = get_template_path("Courtyards new Authorization_pages-to-jpg-0001.jpg")
    if not tmpl_path:
        tmpl_path = get_template_path("authorization.png")
    if not tmpl_path:
        raise FileNotFoundError("Could not find authorization template in assets directory.")
        
    img = Image.open(tmpl_path).convert("RGBA")
    draw = ImageDraw.Draw(img)
    cfg: Dict[str, Any] = AUTH_CONFIG
    fonts_cfg: Dict[str, int] = cfg.get("fonts", {})
    default_font_sz: int = fonts_cfg.get("default", 32)
    bold_font_sz: int = fonts_cfg.get("bold", 32)
    check_font_sz: int = fonts_cfg.get("checkbox", 28)
    check_font = get_font(check_font_sz, bold=True)
    bold_font = get_font(bold_font_sz, bold=True)
    
    # ── Section 1: Lead Guest Information ──
    visitors = data.get("visitors", [])
    main_guest = str(data.get("guest") or (visitors[0].get("name") if visitors else "N/A"))
    now_m = datetime.now(manila_tz)
    
    sec1_cfg = cfg["section_1_lead_guest"]
    sec1_data = {
        "date_of_application": f"{now_m.strftime('%B')} {now_m.day}, {now_m.year}",
        "bldg_unit_no": str(data.get("bldg_unit_no") or data.get("unit_no") or data.get("unit") or "4-224"),
        "lead_guest_name": main_guest,
        "lead_guest_contact": str(data.get("lead_guest_contact") or data.get("contact_info") or data.get("contact") or data.get("phone") or ""),
        "arrival_date": format_date(str(data.get("checkin") or data.get("arrival_date") or "")),
        "departure_date": format_date(str(data.get("checkout") or data.get("departure_date") or "")),
    }

    for field_name, field_cfg in sec1_cfg.items():
        val = sec1_data.get(field_name, "")
        if not val or (val == "N/A" and field_name == "lead_guest_contact"):
            continue
        pos = (int(field_cfg["pos"][0]), int(field_cfg["pos"][1]))
        max_w = int(field_cfg["max_width"]) if "max_width" in field_cfg and field_cfg["max_width"] is not None else None
        draw_text_autofit(draw, pos, val, fill="black", font_size=default_font_sz, max_width=max_w)

    # ── Section 2: Guest List (Visitors / Companions Table) ──
    sec2_cfg = cfg["section_2_guest_list"]
    extra_visitors = []
    if visitors:
        if len(visitors) > 1 and str(visitors[0].get("name", "")).lower() == main_guest.lower():
            extra_visitors = visitors[1:]
        elif len(visitors) > 1:
            extra_visitors = visitors
        elif str(visitors[0].get("name", "")).lower() != main_guest.lower():
            extra_visitors = visitors

    v_start_x = int(sec2_cfg["start_pos"][0])
    v_start_y = int(sec2_cfg["start_pos"][1])
    v_y_step = int(sec2_cfg["y_step"])
    v_max_rows = int(sec2_cfg["max_rows"])
    name_col = sec2_cfg["columns"]["full_name_of_guest"]
    age_col = sec2_cfg["columns"]["age"]
    id_col = sec2_cfg["columns"]["type_of_valid_id"]

    for i, visitor in enumerate(extra_visitors[:v_max_rows]):
        row_y = v_start_y + (i * v_y_step)
        v_name = str(visitor.get("name", "") or "")
        v_age = str(visitor.get("age", "") or "")
        v_id = str(visitor.get("id") or visitor.get("id_type", "N/A"))
        
        draw_text_autofit(draw, (v_start_x + int(name_col["offset"]), row_y), v_name, "black", default_font_sz, int(name_col["max_width"]))
        if v_age:
            draw_text_autofit(draw, (v_start_x + int(age_col["offset"]), row_y), v_age, "black", default_font_sz, int(age_col["max_width"]))
        draw_text_autofit(draw, (v_start_x + int(id_col["offset"]), row_y), v_id, "black", default_font_sz, int(id_col["max_width"]))

    # ── Section 3: Vehicle and Pet Information ──
    sec3_cfg = cfg["section_3_vehicle_and_pet"]
    v_model = str(data.get("vehicle_model") or data.get("vehicle_type_model") or data.get("vehicle") or "")
    v_plate = str(data.get("vehicle_plate") or data.get("plate_no") or "")
    if v_model and " - " in v_model and not v_plate:
        parts = v_model.split(" - ", 1)
        v_model, v_plate = parts[0].strip(), parts[1].strip()

    # Vehicle entering check (Yes / No)
    veh_entering_opt = str(data.get("vehicle_entering") or "").lower().strip()
    if veh_entering_opt == "yes":
        has_vehicle = True
    elif veh_entering_opt == "no":
        has_vehicle = False
    else:
        has_vehicle = bool(v_model and v_model.lower() not in ["n/a", "none", "no", ""] and v_model.strip())

    if has_vehicle:
        draw.text(sec3_cfg["vehicle_entering_yes"]["pos"], "X", fill="black", font=check_font)
        if v_model and v_model.lower() not in ["n/a", "none"]:
            draw_text_autofit(draw, sec3_cfg["vehicle_type_model"]["pos"], v_model, "black", default_font_sz, int(sec3_cfg["vehicle_type_model"]["max_width"]))
        if v_plate and v_plate.lower() not in ["n/a", "none"]:
            draw_text_autofit(draw, sec3_cfg["plate_no"]["pos"], v_plate, "black", bold_font_sz, int(sec3_cfg["plate_no"]["max_width"]))
    else:
        draw.text(sec3_cfg["vehicle_entering_no"]["pos"], "X", fill="black", font=check_font)

    # Pet accompanying check (Default: NO pets, nothing drawn on pet type/count)
    pet_opt = str(data.get("pet_accompanying") or data.get("has_pet") or "").lower().strip()
    has_pet = pet_opt in ["yes", "true", "1"]
    if has_pet:
        draw.text(sec3_cfg["pet_accompanying_yes"]["pos"], "X", fill="black", font=check_font)
        pet_type = str(data.get("pet_type") or "").lower().strip()
        if "cat" in pet_type or pet_type == "both":
            draw.text(sec3_cfg["pet_type_cat"]["pos"], "X", fill="black", font=check_font)
        if "dog" in pet_type or pet_type == "both":
            draw.text(sec3_cfg["pet_type_dog"]["pos"], "X", fill="black", font=check_font)
        pet_count = str(data.get("pet_count") or data.get("no_of_pets") or "1")
        draw.text(sec3_cfg["no_of_pets"]["pos"], pet_count, fill="black", font=get_font(default_font_sz))
    else:
        # Default: check "No" and leave Cat, Dog, No. Of Pet empty!
        draw.text(sec3_cfg["pet_accompanying_no"]["pos"], "X", fill="black", font=check_font)

    # ── Section 5: Acknowledgment and Signatures ──
    sec5_cfg = cfg["section_5_signatures"]
    owner_name = str(data.get("owner_name") or data.get("unit_owner_printed_name") or "KRISTINE JOY VALDEZ")
    draw.text(sec5_cfg["unit_owner_printed_name"]["pos"], owner_name, fill="black", font=bold_font)
    draw_text_autofit(draw, sec5_cfg["visitor_lead_guest_printed_name"]["pos"], main_guest, "black", bold_font_sz, 600)

    return img

def image_to_bytes(img: Image.Image, format: str = "PNG") -> bytes:
    """Converts a PIL Image object into bytes buffer."""
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    return buf.getvalue()
