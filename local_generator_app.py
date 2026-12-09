"""
local_generator_app.py
Flask server for CK Transient Inn local Receipt & Authorization Image Generator.
Provides instant live preview, smart parsing, and clipboard copy capabilities.
"""

from flask import Flask, request, jsonify, send_from_directory, Response
import os
import webbrowser
import threading
from pathlib import Path

from local_image_engine import (
    parse_chat_booking_text,
    calculate_stay_details,
    generate_receipt_image,
    generate_auth_image,
    image_to_bytes,
    get_template_path
)

ROOT_DIR = Path(__file__).resolve().parent
app = Flask(__name__)

@app.after_request
def add_header(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

@app.route("/index.html")
@app.route("/")
def index():
    return send_from_directory(ROOT_DIR, "index.html")

@app.route("/assets/<path:filename>")
def serve_assets(filename):
    return send_from_directory(ROOT_DIR / "assets", filename)

@app.route("/manifest.json")
def serve_manifest():
    return send_from_directory(ROOT_DIR, "manifest.json", mimetype="application/manifest+json")

@app.route("/sw.js")
def serve_sw():
    return send_from_directory(ROOT_DIR, "sw.js", mimetype="application/javascript")

@app.route("/api/health")
def health():
    new_receipt_found = get_template_path("New Receipt.jpeg") is not None
    receipt_found = get_template_path("Receipt.png") is not None
    auth_found = get_template_path("Courtyards new Authorization_pages-to-jpg-0001.jpg") is not None
    return jsonify({
        "status": "ok" if ((new_receipt_found or receipt_found) and auth_found) else "warning",
        "new_receipt_template": bool(new_receipt_found),
        "receipt_template": bool(receipt_found or new_receipt_found),
        "auth_template": bool(auth_found)
    })

@app.route("/api/parse", methods=["POST"])
def parse_text():
    payload = request.get_json(force=True, silent=True) or {}
    raw_text = payload.get("raw_text", "")
    if not raw_text:
        return jsonify({"error": "No text provided"}), 400
    
    parsed = parse_chat_booking_text(raw_text)
    return jsonify(parsed)

@app.route("/api/calculate", methods=["POST"])
def calculate():
    payload = request.get_json(force=True, silent=True) or {}
    checkin = payload.get("checkin", "")
    checkout = payload.get("checkout", "")
    dp = int(payload.get("dp", 0) or 0)
    
    calc = calculate_stay_details(checkin, checkout, dp)
    return jsonify(calc)

@app.route("/api/render/receipt", methods=["POST"])
def render_receipt():
    try:
        payload = request.get_json(force=True, silent=True) or {}
        img = generate_receipt_image(payload)
        img_bytes = image_to_bytes(img, format="PNG")
        return Response(img_bytes, mimetype="image/png")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/render/authorization", methods=["POST"])
def render_authorization():
    try:
        payload = request.get_json(force=True, silent=True) or {}
        img = generate_auth_image(payload)
        img_bytes = image_to_bytes(img, format="PNG")
        return Response(img_bytes, mimetype="image/png")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def open_browser(port):
    webbrowser.open(f"http://127.0.0.1:{port}")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5055))
    print(f"🏠 CK Transient Inn Local Generator starting on http://127.0.0.1:{port}")
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(1.2, open_browser, args=(port,)).start()
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
