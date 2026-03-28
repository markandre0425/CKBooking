# 🏨 CK Transient Inn - Industry Leader Automation System

A state-of-the-art, automated booking and marketing ecosystem for the Baguio Highlands. Connecting **Facebook**, **Google Workspace**, and **Telegram** with a live **Highland Concierge** engine.

---

## ⛰️ The HIGHLAND CONCIERGE Strategy
The system has evolved from a basic social media poster into an **Industry Leader Highland Travel Concierge**. 

### 1. 🧠 Actionable Utility Engine
Every post is now mandated to provide value beyond simple news:
*   **Actionable Tips**: Local guidance based on real-time events (e.g., "Traffic detour via Puguis due to the referendum").
*   **Hyper-Local Details**: Real-time prices (e.g., P20 taho) and weather (e.g., 8°C summit temps).
*   **Persona Hook Variance**: Structured distribution to prevent AI-fatigue (50% News, 25% Question, 25% Weather hooks).

### 2. 🛡️ Crisis Ethos & Regional Intelligence
The system now functions as a proactive risk manager for the Baguio/La Trinidad region:
*   **Crisis Detection**: Automated sentiment analysis for "Displacement", "Referendum", and "Utility Crimes" (Water/Power).
*   **Ethos Drafting**: If a high-risk event (like the Trading Post referendum) is detected, the AI automatically drafts a **Community Ethos Position Paper** in Google Docs for your review.
*   **Brand Value Alignment**: Prioritizes local farmers and traders in high-sensitivity scenarios.

---

## 📡 Google Workspace (GWS) SYNCHRONIZATION
The system is fully integrated with your Google Workspace to manage the internal content pipeline.

### 1. 📅 Cloud Content Calendar (GSheets)
*   **Dynamic Sync**: Every generated post is automatically appended to the `CK_Booking_2026_Calendar` spreadsheet.
*   **Fields**: Tracks **Post Date**, **Caption**, **Visual Assignment**, and **Review Status**.

### 2. 📂 Field Asset Management (GDrive)
*   **Weekly Folders**: The system creates dedicated GDrive folders (e.g., `CK_Booking_April_W1`) for on-site media collection.
*   **B-Roll Assignments**: For every post, the AI provides a specific "Field Assignment" (e.g., *"Film a 5-second cinematic pan of the lobby flowers"*) to ensure your content goes viral.

### 3. 📝 Crisis Drafting (GDocs)
*   **Draft-to-Review**: Crises trigger a `gws-docs +write` command, generating a detailed position paper and providing an instant edit link for owner approval.

---

## 🛠️ SETUP & MAINTENANCE

### 1. 🔑 Environment Variables (.env)
The following keys are required for the GWS Synchronization:
*   `GOOGLE_WORKSPACE_CLI_CLIENT_ID`: Your OAuth 2.0 Client ID.
*   `GOOGLE_WORKSPACE_CLI_CLIENT_SECRET`: Your OAuth 2.0 Client Secret.
*   `GEMINI_API_KEY`: Powering the Highland Travel Concierge persona.
*   `FB_PAGE_ACCESS_TOKEN`: For direct posting to the CK Transient Inn page.

### 2. 🔄 Authentication (GWS CLI)
To re-authenticate or initialize the Google Workspace connection:
1.  Run the Following command in your terminal:
    ```bash
    gws auth login --client-id YOUR_CLIENT_ID
    ```
2.  Follow the browser prompt to authorize Drive, Sheets, and Docs permissions.

### 3. 🚀 Daily Operations
*   **Batch Create**: `python3 fb_poster.py --generate-week` (Generates 5 posts, syncs to GSheets, and drafts crises).
*   **Daily Check**: `python3 fb_poster.py --daily-check` (Triggers the 9:00 AM Telegram preview for scheduled posts).

---

## 📂 CORE ARCHITECTURE

| Component | Responsibility |
| :--- | :--- |
| `fb_poster.py` | The "Concierge" engine and GWS synchronization logic. |
| `news_utils.py` | Regional sentiment analysis and high-risk keyword detection. |
| `db.py` | The SQLite source of truth for post persistence and analytics. |
| `fb_webhook.py` | The "Front Door" for guest interaction and comment automation. |
| `reminders.py` | Automated daily triggers via CRON. |

---

## 📝 Managed via AI
This system is maintained by **Antigravity**. For future updates, simply describe the logic change you want, and the AI will handle the cross-platform sync and persona refinement.
