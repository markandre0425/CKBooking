# 🏨 CK Transient Inn - Supercharged Booking System

A state-of-the-art, automated booking ecosystem connecting **Facebook Messenger**, **Website Chat**, and **Telegram** with a live **Google Calendar** engine.

---

## 📡 Modern ARCHITECTURE
The system is now a unified communication hub:
1. **Facebook Messenger**: Handled by `fb_webhook.py` (Port 5001).
2. **AI Brain**: Integrated with **Dify AI** for natural, direct guest interaction.
3. **Owner Command Center**: All guest inquiries are forwarded to your **Telegram Group**.
4. **Live Sync**: **Google Calendar** is the absolute source of truth for availability.

---

## ⚡️ Key Features

### 1. 🔥 Booking Intent Detection
If a guest mentions "book", "pay", or "reserve" on Facebook, the Telegram alert is automatically flagged with a **🔥 BOOKING INTENT! 🔥** banner. This tells you to pay immediate attention.

### 2. 👋 Manual Intervention (Reply to Facebook)
You can directly reply to a Facebook guest from your Telegram group!
*   **Name Detection**: The bot now fetches the **Real Guest Name** from Facebook so you know exactly who you are talking to in Telegram.
*   **How to Reply**: Just **Reply** to any forwarded guest message in Telegram.
*   **Result**: The bot immediately sends your text back to the guest on Facebook Messenger.

### 3. 🗓️ Live Booking & Global Pricing
No more manual CSV updates. Both the Facebook bot and the Website chat now fetch real-time "Booked" dates from your **Google Calendar** (the Single Source of Truth) with a robust fallback to `bookings.csv`.
*   **Logical Workflow**: The bot checks your Primary Calendar first. If it's free there, it double-checks the internal `bookings.csv`.
*   **Refined Pricing**: 
    - **Standard Rate**: **₱1,500/night** (Regular weekdays).
    - **Premium Rate**: **₱1,800/night** (Weekends, Holidays, and Peak Season).
*   **Sync**: Adding an event to your calendar locks the dates in Joy's brain instantly.

### 4. 🧠 Joy: High-Intelligence Agent
The system is now powered by **Joy**, an OpenClaw guest assistant who is platform-aware and strictly data-driven.
*   **No Bluffing**: Joy is programmed to call her `guest-booking-skill` tool *immediately* when dates are mentioned. She never "guesses"—she gives you real status.
*   **Platform-Aware Pay**:
    - **🌐 Website**: She prioritizes the **Credit/Debit Card** button on the site for automated checkout.
    - **📘 Facebook**: She proactively sends your **Payment QR code** (`@[payment_qr.jpeg]`) and instructs guests to send a receipt for manual owner confirmation.
*   **Intelligent Documentation**: She now uses **OpenClaw** to extract structured guest data and generate high-fidelity receipts and authorization forms with perfect auto-fit logic.
*   **Learning from You**: Every time you reply to a guest via the Telegram group, Joy listens! She distills your expert answers into her memory to handle future inquiries even better.

### 5. 💬 Smart Comment Auto-Replies
The bot monitors your Facebook Page comments for keywords (pricing, "how much") AND engagement (taho, coffee).
*   **Surprise**: If someone answers a poll, it privately sends them a secret **10% Promo Code (SECRET10)**!
*   **Dual Response**: Public reply + Private message automation.

### 6. 📅 Persistence-Driven Content Calendar
The system has moved from a stateless daily poster to a **SQLite-backed content calendar** (`ck_booking.db`):
- **Batch Generation**: `--generate-week` mode creates a full week of posts in one click.
- **AI Feedback Loop**: The AI automatically learns from your **top 3 most engaging past posts** (Few-Shot Prompting).
- **Holiday Context**: Automatically injects urgency messaging when Philippine long weekends are detected.
- **Daily Scheduling**: `--daily-check` ensures scheduled posts trigger the Telegram preview flow at 9:00 AM.
- **Analytics Monitoring**: `--fetch-analytics` pulls performance data from Facebook Graph API to inform future posts.

---

## 🤖 "Humanizer" Intelligence
We've removed all "AI fluff" and now use direct, human-sounding templates for social media and chatbot replies to maximize trust and conversions.

---

## 📂 CORE TOOLS

| `fb_webhook.py` | The "Front Door" for Facebook Messenger messages & comments (PM2: `fb-bot`). |
| `fb_poster.py` | The automated "Social Media Manager" with batch generation and scheduling modes. |
| `db.py` | The SQLite interface for posts, analytics, and context tracking. |
| `holiday_context.py` | PH holiday detection engine for tourism-driven urgency. |
| `refactored-group-bot-enhanced.py` | The "Telegram Brain" (Handles replies-to-FB and Telegram commands). |
| `telegram_router.py` | The "Command Center" for Telegram (AI parsing, cancellations, and financial reports). |
| `reminders.py` | Automated guest follow-ups and daily social media posting triggers. |
| `google_calendar_utils.py` | The unified engine for live calendar sync. |
| `image_utils.py` | OpenClaw-powered parsing, Pydantic validation, and dynamic auto-fit image generation. |
| `CKBookingModal.tsx` | The website frontend booking modal (React/Vite). |
| `bookings.csv` | The critical audit log and fallback for guest bookings. |

## 🌐 Network & PORTS
The system uses the following ports. Ensure these are open on your firewall:

| Port | Service | Description |
| :--- | :--- | :--- |
| **5005** | `ckinn-backend` | Main Website Backend (cktransientinn.tech) |
| **5001** | `fb-bot` | Facebook Webhook Bridge (Comments & Messages) |
| **8090** | `Dify AI` | The "Brain" of the operation (AI Reasoning) |

---

## 🛠️ Maintenance & RESTART

The entire system is managed by **PM2**. If you make changes or things seem stuck, run:
```bash
pm2 restart all
```

**Logs can be viewed with:**
```bash
pm2 logs fb-bot
# OR for the Telegram side:
tail -f /home/andre/CKBOOKING/bot.log
```

---

## 📝 Managed via AI
This system is maintained by **Antigravity**. For future updates, simply describe the logic change you want, and the AI will handle the cross-platform sync.
