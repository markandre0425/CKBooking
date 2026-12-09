# Agoda & Airbnb → Google Calendar Automation

Runs free 24/7 inside Google Apps Script under `cktransientinn@gmail.com` (no servers or API keys required).

> [!NOTE]
> `cktransientinn@gmail.com` currently has no Agoda or Airbnb booking confirmation emails yet. If your Agoda and Airbnb confirmations arrive in another inbox, add an auto-forward rule from that inbox to `cktransientinn@gmail.com` (or run this script in that Gmail and grant it write access to `cktransientinn@gmail.com`).

## 5-Step Setup

1. Open [script.google.com](https://script.google.com) signed in as **`cktransientinn@gmail.com`** and click **New project**.
2. Paste the contents of [`agoda_to_calendar.gs`](./agoda_to_calendar.gs) into `Code.gs` and save.
3. Click **Run** → select **`syncOtaBookingsToCalendar`** → grant Gmail + Google Calendar permissions once.
4. Click **Triggers** (clock icon on the left) → **+ Add Trigger**:
   - **Function:** `syncOtaBookingsToCalendar`
   - **Event source:** Time-driven
   - **Type:** Minutes timer → **Every 10 minutes**
5. **Subscribe & 2-way block Agoda + Airbnb:**
   - **Read Airbnb iCal in Google Calendar:** In Google Calendar (`cktransientinn@gmail.com`), click **Other calendars → + → From URL** and paste your Airbnb **Export calendar** `.ics` URL. With `INCLUDE_ALL_IMPORTED_ICALS: true` in `agoda_to_calendar.gs`, any subscribed `@import.calendar.google.com` feed (both Agoda calendars + Airbnb) is checked automatically for conflicts.
   - **Auto-block Agoda & Airbnb from direct bookings:** In Google Calendar settings for `cktransientinn@gmail.com`, copy the **Secret address in iCal format** and import it into:
     - **Agoda YCS** → **Calendar Sync → Import Calendar**
     - **Airbnb** → **Calendar → Availability → Connect calendars**
     So Messenger/Viber bookings created via CK Generator automatically block dates on both Agoda and Airbnb.

## Conflict Logic

All subscribed OTA feeds (`58855721 Agoda`, `63428814 Agoda`, plus any imported Airbnb iCal) and `cktransientinn@gmail.com` represent **Unit 4-224**:
- Existing bookings with the same Booking ID are skipped (no duplicates).
- An exact-date iCal block matching an incoming Agoda or Airbnb email is ignored (same reservation).
- Cross-channel overlaps (e.g., an Airbnb booking overlapping an Agoda iCal block) or partial overlaps prefix `[CONFLICT]` onto the calendar event title and list the conflicting event in the description.
