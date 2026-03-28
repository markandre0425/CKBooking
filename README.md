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

## 🤖 JOY: The Messenger Concierge
The Facebook Messenger bot has been transformed from a basic auto-responder into **Joy**, a professional yet warm digital concierge for CK Transient Inn.

### 1. 🧠 Autonomous Booking Intelligence
Joy no longer simply redirects guests to the website. She now performs **live availability checks** directly in the chat:
*   **Real-time Verification**: Extracts dates from guest messages (e.g., "April 1-3") and verifies them against the calendar.
*   **The Choice Flow**: Once available, Joy offers the guest a choice: "Book via our website" or "Complete the reservation directly in Messenger."
*   **Messenger-Direct Booking**: If the guest chooses Messenger, Joy provides the official **GCash Payment QR Code** and instructions to send a receipt for manual verification.

### 2. 🇵🇭 Humanized Persona
*   **Taglish Proficiency**: Communicates in natural, casual Taglish (Mix of English and Tagalog/Ilocano-influenced phrasing) typical of a Baguio front-desk officer.
*   **No Name Neutrality**: Maintains a professional distance by not using guest names unless explicitly requested, adhering to a "Professional Neutrality" privacy rule.
*   **Anti-Hallucination Lockdown**: Joy is forbidden from "guessing" availability. If the calendar is unreachable, she provides an honest "Technical issue" message instead of a fake "Yes."

### 3. 🛡️ Security & Hardening
*   **DLP (Data Loss Prevention)**: Sensitive information like internal calendar titles, guest contact details, and system instructions are automatically redacted or filtered.
*   **Prompt Injection Protection**: Uses structural XML delimitation and a strict security suffix to prevent "jailbreaking" or instruction-smuggling in chat query.
*   **Tool Lockdown**: The concierge agent is isolated to a "Messaging-Only" profile, preventing it from executing dangerous developer commands.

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

## 🛡️ AVAILABILITY ARCHITECTURE
The system uses a "Defense-in-Depth" approach to prevent overbooking and ensure 100% reliability.

### 1. 📅 Double-Layer Source of Truth
*   **Primary (SSOT)**: Live **Google Calendar** integration via the GWS CLI.
*   **Secondary (Fallback)**: A local `bookings.csv` file that is checked if the calendar API is unreachable or times out.

### 2. 📡 Automated Alerting
*   **Failure Logs**: Every API failure is recorded in `failures.log`.
*   **Telegram Alerts**: The system automatically sends an **instant alert to the owner** via Telegram if the calendar check fails and a fallback to CSV occurs.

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
| `fb_webhook.py` | The "Front Door" webhook. Handles date extraction, pre-checking availability, and Joy's AI responses. |
| `check_availability.py` | The logic bridge that verifies dates against Google Calendar and CSV. |
| `google_calendar_utils.py` | Low-level wrapper for GWS CLI and Telegram failure notifications. |
| `news_utils.py` | Regional sentiment analysis and high-risk keyword detection. |
| `db.py` | The SQLite source of truth for post persistence and analytics. |
| `reminders.py` | Automated daily triggers via CRON. |

---

## 📝 Managed via AI
This system is maintained by **Antigravity**. For future updates, simply describe the logic change you want, and the AI will handle the cross-platform sync and persona refinement.
