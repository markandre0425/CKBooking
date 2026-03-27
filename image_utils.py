from PIL import Image, ImageDraw, ImageFont
import os
import re
from pathlib import Path
from datetime import datetime
import pytz

manila_tz = pytz.timezone('Asia/Manila')

BASE_DIR = Path(__file__).resolve().parent
TEMP_DIR = BASE_DIR / "temp"
AUTH_TEMPLATE = BASE_DIR / "authorization.png"
RECEIPT_TEMPLATE = BASE_DIR / "Receipt.png"

# Font Setup (Linux fallbacks)
def get_font(size):
    fonts = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf"
    ]
    for f in fonts:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()

def format_date(date_str):
    if not date_str: return ''
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%B/%d/%Y")
    except:
        return date_str

def split_names(text):
    """Splits a string by ; and 'and' into a list of trimmed names. Only uses commas if no semicolon is present."""
    if not text:
        return []
    
    # If there's a semicolon, split only by semicolon and 'and'
    # This prevents splitting names like "Lastname, Firstname" if a semicolon is used for separation
    if ';' in text:
        temp = text.replace('&', ';')
    else:
        # Fallback to commas if no semicolon is present
        temp = text.replace('&', ';').replace(',', ';')
        
    temp = re.sub(r'\band\b', ';', temp, flags=re.IGNORECASE)
    names = [n.strip() for n in temp.split(';') if n.strip()]
    return names

def parse_visitor_info(text):
    """
    Parses an entry like 'Janela nieva 21 passport' or 'Janela nieva (21)' into Name, Age, ID.
    Returns: {'name': str, 'age': str, 'id': str}
    """
    if not text:
        return {"name": "N/A", "age": "N/A", "id": "N/A"}
    
    # 1. Try to match with parentheses: 'Name (21) ID' or 'Name (21)'
    match = re.search(r'^(.*?)\s*\((\d+)\)\s*(.*)$', text)
    if match:
        name = match.group(1).strip().title()
        age = match.group(2).strip()
        id_type = match.group(3).strip().title() or "N/A"
        return {"name": name, "age": age, "id": id_type}

    # 2. Try to match with space before age: 'Name 21 ID'
    match = re.search(r'^(.*?)\s+(\d+)\s*(.*)$', text)
    if match:
        name = match.group(1).strip().title()
        age = match.group(2).strip()
        id_type = match.group(3).strip().title() or "N/A"
        return {"name": name, "age": age, "id": id_type}
        
    # 3. No age found, treat everything as name
    name = text.strip().title()
    age = "N/A"
    id_type = "N/A"
        
    return {"name": name, "age": age, "id": id_type}

def categorize_vehicle(vehicle_text):
    """Categorizes vehicle into Car, Motor, or N/A."""
    if not vehicle_text or vehicle_text.lower() == "not provided":
        return "N/A"
    v_lower = vehicle_text.lower()
    if "car" in v_lower:
        return "Car"
    if "motor" in v_lower:
        return "Motor"
    return "N/A"

def parse_vehicle(vehicle_text):
    """Parses 'Model - Plate' or 'Model' into {'model': str, 'plate': str}."""
    if not vehicle_text or vehicle_text.lower() == "not provided":
        return {"model": "N/A", "plate": "N/A"}
    
    # Try splitting by " - " or "-"
    if " - " in vehicle_text:
        parts = vehicle_text.split(" - ", 1)
        return {"model": parts[0].strip(), "plate": parts[1].strip()}
    elif "-" in vehicle_text:
        parts = vehicle_text.split("-", 1)
        return {"model": parts[0].strip(), "plate": parts[1].strip()}
    
    return {"model": vehicle_text.strip(), "plate": "N/A"}

def fill_receipt(data):
    """Fills the Receipt.png template."""
    if not RECEIPT_TEMPLATE.exists():
        print(f"DEBUG: Receipt template not found at {RECEIPT_TEMPLATE}")
        return None

    img = Image.open(RECEIPT_TEMPLATE)
    draw = ImageDraw.Draw(img)
    font = get_font(25)

    # Header
    draw.text((200, 327), format_date(data.get('checkin', '')), fill="black", font=font)
    draw.text((200, 370), format_date(data.get('checkout', '')), fill="black", font=font)
    
    # Visitors count (Total names in both guest and visitors fields)
    all_names = split_names(data.get('guest', '')) + split_names(data.get('visitors', ''))
    total_guests = len(all_names)
    draw.text((200, 415), str(total_guests), fill="black", font=font)
    
    # Vehicle
    draw.text((200, 458), data.get('vehicle', 'N/A'), fill="black", font=font)

    # Visitor List (Receipt)
    base_guest = data.get('guest', '')
    visitors_str = data.get('visitors', '')
    
    # Split and Parse each visitor
    raw_names = split_names(base_guest) + split_names(visitors_str)
    all_visitors = [parse_visitor_info(n) for n in raw_names]
    
    y_coords = [623, 652, 681, 710, 740]
    for i, visitor in enumerate(all_visitors[:5]):
        draw.text((80, y_coords[i]), visitor['name'], fill="black", font=font)
        draw.text((615, y_coords[i]), visitor['age'], fill="black", font=font)

    # Money
    draw.text((610, 863), str(data.get('amount', '0')), fill="black", font=font)
    draw.text((610, 1008), str(data.get('dp', '0')), fill="black", font=font)
    
    # Calculate Total (Amount - DP)
    try:
        total = int(data.get('amount', 0)) - int(data.get('dp', 0))
    except:
        total = data.get('amount', '0')
    draw.text((610, 1118), str(total), fill="black", font=font)

    out_path = TEMP_DIR / "temp_receipt.png"
    img.save(out_path)
    return out_path

def fill_authorization(data):
    """Fills the authorization.png template."""
    if not AUTH_TEMPLATE.exists():
        print(f"DEBUG: Auth template not found at {AUTH_TEMPLATE}")
        return None

    img = Image.open(AUTH_TEMPLATE)
    draw = ImageDraw.Draw(img)
    font = get_font(25)

    # Date (Top Left)
    draw.text((140, 250), datetime.now(manila_tz).strftime("%B/%d/%Y"), fill="black", font=font)

    # Guest Name (Header - only one name, title cased)
    guests = split_names(data.get('guest', ''))
    header_name = parse_visitor_info(guests[0])['name'] if guests else ''
    draw.text((400, 368), header_name, fill="black", font=font)

    # Vehicle Row (Parse Model and Plate)
    vehicle_raw = data.get('vehicle', 'N/A')
    v_info = parse_vehicle(vehicle_raw)
    draw.text((210, 393), v_info['model'], fill="black", font=font)
    draw.text((690, 393), v_info['plate'], fill="black", font=font)

    # Duration
    try:
        in_date = datetime.strptime(data.get('checkin'), "%Y-%m-%d")
        out_date = datetime.strptime(data.get('checkout'), "%Y-%m-%d")
        days = (out_date - in_date).days
    except:
        days = "N/A"
    
    draw.text((400, 422), str(days), fill="black", font=font)
    draw.text((620, 422), format_date(data.get('checkin', '')), fill="black", font=font)
    draw.text((865, 422), format_date(data.get('checkout', '')), fill="black", font=font)

    # Visitor List (Auth)
    guests = split_names(data.get('guest', ''))
    visitors_str = data.get('visitors', '')
    
    # Split and Parse each visitor, excluding the main authorizer (the first guest)
    # as they are already listed in the 'header_name' above.
    extra_guests = guests[1:] if len(guests) > 1 else []
    raw_names = extra_guests + split_names(visitors_str)
    all_visitors = [parse_visitor_info(n) for n in raw_names]
    
    y_coords = [513, 542, 572] # Only 3 rows?
    for i, visitor in enumerate(all_visitors[:3]):
        draw.text((150, y_coords[i]), visitor['name'], fill="black", font=font)
        draw.text((555, y_coords[i]), visitor['age'], fill="black", font=font) # Age
        draw.text((770, y_coords[i]), visitor['id'], fill="black", font=font) # ID Type

    out_path = TEMP_DIR / "temp_authorization.png"
    img.save(out_path)
    return out_path
