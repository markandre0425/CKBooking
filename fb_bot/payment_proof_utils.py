import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests


def _parse_amount_from_text(text: str) -> str:
    if not text:
        return ""
    # Prefer values with decimal/comma formatting first
    patterns = [
        r"(?:php|₱|amount|total)\s*[:=]?\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)",
        r"\b(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)\b",
        r"\b(\d{3,6})\b",
    ]
    low = text.lower()
    for pat in patterns:
        m = re.search(pat, low, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def _parse_ref_from_text(text: str) -> str:
    if not text:
        return ""
    pats = [
        r"(?:ref(?:erence)?|txn|transaction|trace|gcash)\s*[:#-]?\s*([A-Za-z0-9-]{6,})",
        r"\b([A-Z0-9]{8,16})\b",
    ]
    for pat in pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def _normalize_amount(v: str) -> str:
    return (v or "").replace(",", "").strip()


def _download_image(url: str) -> Path | None:
    try:
        parsed = urlparse(url)
        ext = Path(parsed.path).suffix or ".jpg"
        fd, name = tempfile.mkstemp(prefix="fb_receipt_", suffix=ext)
        Path(name).unlink(missing_ok=True)
        path = Path(name)

        with requests.get(url, timeout=15, stream=True) as r:
            if r.status_code != 200:
                return None
            with open(path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
        return path
    except Exception:
        return None


def _ocr_text_from_image(image_path: Path) -> str:
    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore

        img = Image.open(image_path)
        text = pytesseract.image_to_string(img)
        return text or ""
    except Exception:
        return ""


def extract_payment_proof_fields(image_url: str) -> tuple[str, str, str]:
    """Returns (amount, reference, ocr_status). No auto-approval decisions here."""
    image_path = _download_image(image_url)
    if not image_path:
        return "", "", "download_failed"

    try:
        text = _ocr_text_from_image(image_path)
        if not text.strip():
            return "", "", "ocr_unavailable_or_empty"

        amount = _parse_amount_from_text(text)
        ref = _parse_ref_from_text(text)
        return amount, ref, "ocr_ok"
    finally:
        try:
            image_path.unlink(missing_ok=True)
        except Exception:
            pass


def build_payment_check_result(
    expected_amount: str,
    expected_ref: str,
    extracted_amount: str,
    extracted_ref: str,
) -> tuple[int, list[str]]:
    """Return mismatch flag + notes; manual verification still required."""
    notes: list[str] = []
    mismatch = 0

    ea = _normalize_amount(expected_amount)
    xa = _normalize_amount(extracted_amount)

    if expected_amount and not extracted_amount:
        notes.append("amount_not_detected")
    if expected_ref and not extracted_ref:
        notes.append("ref_not_detected")

    if ea and xa and ea != xa:
        mismatch = 1
        notes.append("amount_mismatch")

    if expected_ref and extracted_ref and expected_ref.lower().strip() != extracted_ref.lower().strip():
        mismatch = 1
        notes.append("ref_mismatch")

    return mismatch, notes
