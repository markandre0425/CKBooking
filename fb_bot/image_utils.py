from PIL import Image, ImageDraw, ImageFont
import os
import re
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator, computed_field
from pydantic import ConfigDict
import pytz
from botpkg import config as app_config

manila_tz = pytz.timezone('Asia/Manila')

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
TEMP_DIR = app_config.WORKFLOW_DIR
TEMP_DIR.mkdir(parents=True, exist_ok=True)  # Ensure temp dir always exists

def _resolve_template(filename):
    """Prefer the current assets location, but support legacy root-level paths."""
    asset_path = ASSETS_DIR / filename
    if asset_path.exists():
        return asset_path
    return BASE_DIR / filename

AUTH_TEMPLATE = _resolve_template("authorization.png")
RECEIPT_TEMPLATE = _resolve_template("Receipt.png")

# ── CONFIGURATION TABLES ────────────────────────────────────────────────────
RECEIPT_CONFIG = {
    "fonts": {"default": 25, "header": 30},
    "fields": {
        "checkin": {"pos": (200, 327), "type": "date"},
        "checkout": {"pos": (200, 370), "type": "date"},
        "total_guests": {"pos": (200, 415), "type": "text"},
        "vehicle": {"pos": (200, 458), "type": "text"},
        "amount": {"pos": (610, 863), "type": "text"},
        "dp": {"pos": (610, 1008), "type": "text"},
        "balance": {"pos": (610, 1118), "type": "text"},
    },
    "visitor_list": {
        "start_pos": (80, 623),
        "y_step": 30,
        "max_rows": 5,
        "columns": {
            "name": {"offset": 0, "max_width": 500},
            "age": {"offset": 535, "max_width": 60}
        }
    }
}

AUTH_CONFIG = {
    "fonts": {"default": 25},
    "fields": {
        "current_date": {"pos": (140, 250), "type": "current_date"},
        "guest_header": {"pos": (400, 368), "type": "text", "max_width": 400},
        "vehicle_model": {"pos": (210, 393), "type": "text", "max_width": 450},
        "vehicle_plate": {"pos": (690, 393), "type": "text", "max_width": 200},
        "stay_duration": {"pos": (400, 422), "type": "text"},
        "checkin": {"pos": (620, 422), "type": "date"},
        "checkout": {"pos": (865, 422), "type": "date"},
    },
    "visitor_list": {
        "start_pos": (150, 513),
        "y_step": 30,
        "max_rows": 3,
        "columns": {
            "name": {"offset": 0, "max_width": 380},
            "age": {"offset": 405, "max_width": 60},
            "id": {"offset": 620, "max_width": 200}
        }
    }
}

# ── DATA MODELS ─────────────────────────────────────────────────────────────
class VisitorModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)  # Allow both 'id' and 'id_type'

    name: str = "N/A"
    age: str = "N/A"
    id_type: str = Field("N/A", alias="id")

    @field_validator('name')
    @classmethod
    def title_case_name(cls, v: str) -> str:
        return v.strip().title()

class ImageDataBaseModel(BaseModel):
    guest: str = ""
    visitors: str = ""
    checkin: str = ""
    checkout: str = ""
    vehicle: str = "N/A"

    @computed_field
    @property
    def all_visitor_names(self) -> List[str]:
        return split_names(self.guest) + split_names(self.visitors)

class ReceiptDataModel(ImageDataBaseModel):
    amount: int = Field(0, description="Total amount")
    dp: int = Field(0, description="Downpayment")

    @computed_field
    @property
    def balance(self) -> int:
        return self.amount - self.dp

class AuthDataModel(ImageDataBaseModel):
    @computed_field
    @property
    def duration_days(self) -> str:
        try:
            in_date = datetime.strptime(self.checkin, "%Y-%m-%d")
            out_date = datetime.strptime(self.checkout, "%Y-%m-%d")
            return str((out_date - in_date).days)
        except:
            return "N/A"

# ── HELPERS ─────────────────────────────────────────────────────────────────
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
    if not text: return []
    if ';' in text:
        temp = text.replace('&', ';')
    else:
        temp = text.replace('&', ';').replace(',', ';')
    temp = re.sub(r'\band\b', ';', temp, flags=re.IGNORECASE)
    return [n.strip() for n in temp.split(';') if n.strip()]

def draw_text_autofit(draw, pos, text, fill, font_size, max_width=None):
    """Draws text, reducing font size if it exceeds max_width."""
    text = str(text)
    current_size = font_size
    font = get_font(current_size)
    
    if max_width:
        while current_size > 10:
            bbox = draw.textbbox(pos, text, font=font)
            width = bbox[2] - bbox[0]
            if width <= max_width:
                break
            current_size -= 2
            font = get_font(current_size)
            
    draw.text(pos, text, fill=fill, font=font)

# ── PARSING LOGIC ───────────────────────────────────────────────────────────
def parse_visitor_info_regex(text):
    """Regex parser to quickly extract Name, Age, and ID."""
    if not text:
        return {"name": "N/A", "age": "N/A", "id": "N/A"}
    
    match = re.search(r'^(.*?)\s*\((\d+)\)\s*(.*)$', text)
    if match:
        return {"name": match.group(1).strip().title(), "age": match.group(2).strip(), "id": match.group(3).strip().title() or "N/A"}

    match = re.search(r'^(.*?)\s+(\d+)\s*(.*)$', text)
    if match:
        return {"name": match.group(1).strip().title(), "age": match.group(2).strip(), "id": match.group(3).strip().title() or "N/A"}
        
    return {"name": text.strip().title(), "age": "N/A", "id": "N/A"}

# def parse_visitor_info_ai(text):
#     """Intelligent parser via OpenClaw."""
#     try:
#         prompt = (
#             "You are a structured data extractor for a booking system. "
#             "Extract Name, Age, and ID Type from the following text. "
#             "If a field is missing, use 'N/A'. "
#             "Return ONLY a JSON object like {'name': '...', 'age': '...', 'id': '...'}. "
#             f"Input text: '{text}'"
#         )
#         cmd = ["openclaw", "agent", "--session-id", "parser-production", "--message", prompt]
#         result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
#         
#         if result.returncode == 0:
#             # Extract JSON from potential CLI fluff
#             match = re.search(r'\{.*\}', result.stdout, re.DOTALL)
#             if match:
#                 data = json.loads(match.group(0))
#                 return data
#     except Exception as e:
#         print(f"⚠️ OpenClaw parsing failed: {e}")
#     
#     return None

def parse_visitor_info(text):
    """Main parsing entrypoint. Tries AI first (currently disabled), falls back to regex."""
    # ai_data = parse_visitor_info_ai(text)
    # if ai_data:
    #     return ai_data
    return parse_visitor_info_regex(text)

def parse_vehicle(vehicle_text):
    if not vehicle_text or vehicle_text.lower() == "not provided":
        return {"model": "N/A", "plate": "N/A"}
    if " - " in vehicle_text:
        parts = vehicle_text.split(" - ", 1)
        return {"model": parts[0].strip(), "plate": parts[1].strip()}
    elif "-" in vehicle_text:
        parts = vehicle_text.split("-", 1)
        return {"model": parts[0].strip(), "plate": parts[1].strip()}
    return {"model": vehicle_text.strip(), "plate": "N/A"}

# ── MAIN FILLERS ────────────────────────────────────────────────────────────
def fill_receipt(data_dict):
    """Fills the Receipt.png template using configuration and Pydantic models."""
    try:
        data = ReceiptDataModel(**data_dict)
    except Exception as e:
        print(f"⚠️ Receipt Data Validation Error: {e}")
        data = ReceiptDataModel.model_construct(**data_dict)

    if not RECEIPT_TEMPLATE.exists(): return None
    img = Image.open(RECEIPT_TEMPLATE)
    draw = ImageDraw.Draw(img)
    cfg = RECEIPT_CONFIG
    
    # 1. Fill individual fields
    for field, field_cfg in cfg["fields"].items():
        val = getattr(data, field, "N/A")
        if field_cfg["type"] == "date":
            val = format_date(str(val))
        
        draw_text_autofit(
            draw, field_cfg["pos"], str(val), 
            fill="black", font_size=cfg["fonts"]["default"],
            max_width=field_cfg.get("max_width")
        )

    # 2. Fill visitor list
    v_cfg = cfg["visitor_list"]
    all_visitors = [VisitorModel(**parse_visitor_info(n)) for n in data.all_visitor_names]
    
    for i, visitor in enumerate(all_visitors[:v_cfg["max_rows"]]):
        y = v_cfg["start_pos"][1] + (i * v_cfg["y_step"])
        # Draw Name
        name_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["name"]["offset"], y)
        draw_text_autofit(draw, name_pos, visitor.name, "black", cfg["fonts"]["default"], v_cfg["columns"]["name"]["max_width"])
        # Draw Age
        age_pos = (v_cfg["start_pos"][0] + v_cfg["columns"]["age"]["offset"], y)
        draw_text_autofit(draw, age_pos, visitor.age, "black", cfg["fonts"]["default"], v_cfg["columns"]["age"]["max_width"])

    out_path = TEMP_DIR / "temp_receipt.png"
    img.save(out_path)
    return out_path

def fill_authorization(data_dict):
    """Fills the authorization.png template using configuration and Pydantic models."""
    try:
        data = AuthDataModel(**data_dict)
    except Exception as e:
        print(f"⚠️ Auth Data Validation Error: {e}")
        data = AuthDataModel.model_construct(**data_dict)

    if not AUTH_TEMPLATE.exists(): return None
    img = Image.open(AUTH_TEMPLATE)
    draw = ImageDraw.Draw(img)
    cfg = AUTH_CONFIG

    # 1. Prepare derived data
    v_info = parse_vehicle(data.vehicle)
    guests = data.all_visitor_names
    main_guest = VisitorModel(**parse_visitor_info(guests[0])).name if guests else "N/A"
    
    # 2. Map data to configuration fields
    field_data = {
        "current_date": datetime.now(manila_tz).strftime("%B/%d/%Y"),
        "guest_header": main_guest,
        "vehicle_model": v_info["model"],
        "vehicle_plate": v_info["plate"],
        "stay_duration": data.duration_days,
        "checkin": format_date(data.checkin),
        "checkout": format_date(data.checkout),
    }

    # 3. Draw fields
    for field, field_cfg in cfg["fields"].items():
        draw_text_autofit(
            draw, field_cfg["pos"], field_data.get(field, "N/A"), 
            fill="black", font_size=cfg["fonts"]["default"],
            max_width=field_cfg.get("max_width")
        )

    # 4. Draw visitors (excluding main guest)
    v_cfg = cfg["visitor_list"]
    extra_guests = guests[1:] if len(guests) > 1 else []
    raw_visitors = extra_guests + split_names(data.visitors)
    all_visitors = [VisitorModel(**parse_visitor_info(n)) for n in raw_visitors]
    
    for i, visitor in enumerate(all_visitors[:v_cfg["max_rows"]]):
        y = v_cfg["start_pos"][1] + (i * v_cfg["y_step"])
        for col_name, col_cfg in v_cfg["columns"].items():
            pos = (v_cfg["start_pos"][0] + col_cfg["offset"], y)
            val = getattr(visitor, col_name if col_name != "id" else "id_type", "N/A")
            draw_text_autofit(draw, pos, str(val), "black", cfg["fonts"]["default"], col_cfg["max_width"])

    out_path = TEMP_DIR / "temp_authorization.png"
    img.save(out_path)
    return out_path
