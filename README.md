# CK Transient Inn - Local Image Generator

Local web app and rendering engine for generating guest **Receipts** and **Gate Authorization Forms** for CK Transient Inn (Baguio City).

## 🌐 Live GitHub Pages App (Mobile & Web)
You can open and use this directly on any phone or desktop without installing Python:
👉 **`https://markandre0425.github.io/CKBooking/`**

### Enable GitHub Pages on your repository:
1. Go to your GitHub Repository: **Settings** $\rightarrow$ **Pages**.
2. Under **Build and deployment** $\rightarrow$ **Source**: select **Deploy from a branch**.
3. Select Branch: **`main`** and folder: **`/ (root)`**.
4. Click **Save**.

---

## Features
- 🚀 **100% Client-Side**: Generates images right in the browser using HTML5 Canvas—no servers, zero setup.
- 📱 **Mobile PWA & Offline Support**: Works offline and can be installed via "Add to Home Screen" on iOS & Android.
- 📤 **Native Mobile Sharing**: Tap "Share" to send images directly into Facebook Messenger or Viber.
- 💬 **Smart Chat Parser**: Paste raw chat text from guests to instantly auto-fill all form fields.
- 🧮 **Automatic Rate Engine**: Automatic Baguio season, weekend, and holiday rate calculations.

---

## Alternative: Local Python Server

If you prefer running locally via Python/Flask:
```bash
./booking
# or
bash start_generator.sh
```
The app will automatically initialize the local Python virtual environment, install dependencies, and open `http://127.0.0.1:5055` in your default browser.

### 2. Run Tests
```bash
.venv/bin/python -m unittest test_local_generator.py
```

## Directory Structure
- `index.html`: Offline-capable PWA & HTML5 Canvas image generator (`New Receipt` and `Gate Authorization`).
- `sw.js` / `manifest.json`: Service Worker cache and PWA manifest.
- `automation/agoda_to_calendar.gs` & `automation/README.md`: Google Apps Script for Agoda & Airbnb email → Google Calendar sync.
- `local_generator_app.py`: Local Flask web server and `/api/*` endpoints.
- `local_image_engine.py`: Python Pillow image rendering, date math, and chat parser.
- `assets/`: Active templates (`New Receipt.jpeg`, `Courtyards new Authorization_pages-to-jpg-0001.jpg`) and brand logos.
- `start_generator.sh` / `booking`: One-click local server startup scripts.
