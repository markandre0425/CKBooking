/**
 * CK Transient Inn — Agoda & Airbnb (and Booking.com) Confirmation Email -> Google Calendar Sync
 * Paste into script.google.com under cktransientinn@gmail.com and set a 10-minute trigger
 * on syncOtaBookingsToCalendar().
 */

const CONFIG = {
  TARGET_CALENDAR_ID: 'cktransientinn@gmail.com',
  // All calendars here (plus any subscribed @import.calendar.google.com Agoda/Airbnb iCal feeds)
  // represent the same physical condo unit (4-224).
  CONFLICT_CALENDAR_IDS: [
    'cktransientinn@gmail.com',
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com', // 58855721 Agoda
    'ea6l679it10qpacr5p09jc6oahi75id4@import.calendar.google.com'  // 63428814 Agoda
  ],
  INCLUDE_ALL_IMPORTED_ICALS: true,
  GENERATOR_BASE_URL: 'https://markandre0425.github.io/CKBooking/',
  SYNCED_LABEL: 'CK-Synced',
  SEARCH_QUERY: '(from:(agoda.com OR airbnb.com OR booking.com) OR subject:(Agoda OR Airbnb OR Booking.com)) (confirmed OR confirmation OR reservation OR "new booking") -subject:(cancelled OR canceled) -label:CK-Synced newer_than:30d',
  TIMEZONE_OFFSET: '+08:00',
  LOCATION: 'The Courtyards Condominium, Unit 4-224, Baguio City'
};

const MONTHS = {
  jan: '01', january: '01',
  feb: '02', february: '02',
  mar: '03', march: '03',
  apr: '04', april: '04',
  may: '05',
  jun: '06', june: '06',
  jul: '07', july: '07',
  aug: '08', august: '08',
  sep: '09', sept: '09', september: '09',
  oct: '10', october: '10',
  nov: '11', november: '11',
  dec: '12', december: '12'
};

function detectSource(from, subject) {
  const haystack = `${from || ''} ${subject || ''}`.toLowerCase();
  if (haystack.includes('agoda')) return 'Agoda';
  if (haystack.includes('airbnb')) return 'Airbnb';
  if (haystack.includes('booking.com')) return 'Booking.com';
  return '';
}

function parseFlexibleDate(raw) {
  if (!raw) return '';
  const cleaned = String(raw)
    .replace(/^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+/i, '')
    .replace(/\s+/g, ' ')
    .trim();

  // YYYY-MM-DD or YYYY/MM/DD
  let m = cleaned.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
  if (m) {
    return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
  }

  // DD Month YYYY (e.g. "10 May 2026")
  m = cleaned.match(/^(\d{1,2})\s+([A-Za-z]+),?\s+(\d{4})/);
  if (m && MONTHS[m[2].toLowerCase()]) {
    return `${m[3]}-${MONTHS[m[2].toLowerCase()]}-${m[1].padStart(2, '0')}`;
  }

  // Month DD, YYYY (e.g. "May 10, 2026")
  m = cleaned.match(/^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})/);
  if (m && MONTHS[m[1].toLowerCase()]) {
    return `${m[3]}-${MONTHS[m[1].toLowerCase()]}-${m[2].padStart(2, '0')}`;
  }

  return '';
}

function extractFirstMatch(text, patterns) {
  for (let i = 0; i < patterns.length; i++) {
    const m = text.match(patterns[i]);
    if (m && m[1]) return m[1].trim();
  }
  return '';
}

function parseBookingEmail(email) {
  const from = email.from || '';
  const subject = email.subject || '';
  const body = String(email.body || '').replace(/\r/g, '');
  const source = detectSource(from, subject);
  if (!source) return null;
  if (/\b(?:cancel(?:led|ed|lation)|declined|expired)\b/i.test(subject)) return null;

  const combined = `${subject}\n${body}`;

  const bookingId = extractFirstMatch(combined, [
    /(?:Booking\s*(?:ID|Reference|Ref\.?|No\.?)|Confirmation\s*code|Reservation\s*number)[ \t]*(?:[:#\-][ \t\n]*|\n[ \t]*)([A-Z0-9-]{5,24})/i
  ]);

  const rawCheckin = extractFirstMatch(body, [
    /(?:Check[\s-]?in(?:\s*date)?|Arrival(?:\s*date)?)[ \t]*(?:[:\-][ \t\n]*|\n[ \t]*)([^\n(|]+)/i
  ]);
  const rawCheckout = extractFirstMatch(body, [
    /(?:Check[\s-]?out(?:\s*date)?|Departure(?:\s*date)?)[ \t]*(?:[:\-][ \t\n]*|\n[ \t]*)([^\n(|]+)/i
  ]);

  const checkin = parseFlexibleDate(rawCheckin);
  const checkout = parseFlexibleDate(rawCheckout);
  if (!checkin || !checkout || checkout <= checkin) return null;

  const guest = extractFirstMatch(body, [
    /(?:Customer\s*Name|Lead\s*Guest(?:\s*Name)?|Guest\s*Name|Primary\s*Guest)[ \t]*(?:[:\-][ \t\n]*|\n[ \t]*)([^\n]+)/i
  ]) || 'Guest';

  const contact = extractFirstMatch(body, [
    /(?:Phone|Contact(?:\s*Number)?|Mobile|Guest\s*Phone)[ \t]*(?:[:\-][ \t\n]*|\n[ \t]*)([+\d \t\-()]{7,20})/i
  ]);

  const paxRaw = extractFirstMatch(body, [
    /(?:No\.?\s*of\s*Guests|Guests|Adults|Occupancy|Pax)[ \t]*(?:[:\-][ \t\n]*|\n[ \t]*)(\d+)/i
  ]);
  const pax = paxRaw ? parseInt(paxRaw, 10) : 1;

  const amountRaw = extractFirstMatch(body, [
    /(?:Net\s*Payout|Net\s*Rate|Total\s*Payout|Reference\s*Sell\s*Rate|You\s*earn|Total\s*Price|Total\s*Amount|Total)\s*[:\-]?\s*(?:PHP|P|₱)?\s*([\d,]+(?:\.\d{1,2})?)/i
  ]);
  const amount = amountRaw ? Math.round(parseFloat(amountRaw.replace(/,/g, ''))) : 0;

  return {
    source,
    bookingId: bookingId || `${source.toUpperCase()}-${checkin}`,
    guest: guest.replace(/\s+/g, ' ').trim(),
    contact,
    checkin,
    checkout,
    pax,
    amount
  };
}

function buildDeepLink(booking, baseUrl) {
  const base = baseUrl || CONFIG.GENERATOR_BASE_URL;
  const pairs = [
    ['guest', booking.guest],
    ['contact', booking.contact],
    ['checkin', booking.checkin],
    ['checkout', booking.checkout],
    ['pax', booking.pax > 0 ? String(booking.pax) : ''],
    ['amount', booking.amount > 0 ? String(booking.amount) : ''],
    ['doc', 'receipt']
  ].filter((pair) => pair[1]);

  const query = pairs
    .map((pair) => `${encodeURIComponent(pair[0])}=${encodeURIComponent(pair[1])}`)
    .join('&');
  return `${base}?${query}`;
}

function formatManilaDate(dateObj) {
  // Formats a Date/timestamp into YYYY-MM-DD in Asia/Manila (+08:00).
  const ms = new Date(dateObj).getTime() + (8 * 60 * 60 * 1000);
  return new Date(ms).toISOString().slice(0, 10);
}

function sanitizeCalendarName(name, calId) {
  const raw = String(name || '').trim();
  if (!raw) return String(calId || '');
  if (/^https?:\/\//i.test(raw)) {
    const lower = raw.toLowerCase();
    if (lower.includes('agoda')) return 'Agoda iCal';
    if (lower.includes('airbnb')) return 'Airbnb iCal';
    if (lower.includes('booking.com')) return 'Booking.com iCal';
    const hostMatch = raw.match(/^https?:\/\/([^/?#]+)/i);
    return hostMatch ? hostMatch[1] : String(calId || 'Imported iCal');
  }
  return raw;
}

function hasBookingId(events, bookingId) {
  if (!bookingId) return false;
  const needle = String(bookingId).toLowerCase();
  return events.some((ev) => {
    const text = `${ev.title || ''} ${ev.description || ''}`.toLowerCase();
    return text.includes(needle);
  });
}

function findConflicts(calendarEventsMap, checkinStr, checkoutStr, source, bookingId) {
  const startMs = new Date(`${checkinStr}T14:00:00${CONFIG.TIMEZONE_OFFSET}`).getTime();
  const endMs = new Date(`${checkoutStr}T12:00:00${CONFIG.TIMEZONE_OFFSET}`).getTime();
  const conflicts = [];

  Object.keys(calendarEventsMap).forEach((calId) => {
    const events = calendarEventsMap[calId] || [];
    const isImportedFeed = calId.endsWith('@import.calendar.google.com');

    events.forEach((ev) => {
      const evStart = new Date(ev.start).getTime();
      const evEnd = new Date(ev.end).getTime();
      const evIn = formatManilaDate(evStart);
      const evOut = formatManilaDate(evEnd);

      // Imported iCal feeds and all-day events span whole days in 00:00 UTC (08:00 Manila),
      // so compare date ranges to avoid false conflicts on same-day check-out / check-in turnovers.
      const overlaps = (isImportedFeed || ev.isAllDay)
        ? (evIn < checkoutStr && evOut > checkinStr)
        : (evStart < endMs && evEnd > startMs);
      if (!overlaps) return;

      const text = `${ev.title || ''} ${ev.description || ''}`;
      if (bookingId && text.toLowerCase().includes(String(bookingId).toLowerCase())) return;

      // Skip an exact-date iCal mirror only when that calendar's own name matches the email's OTA source.
      if (isImportedFeed && evIn === checkinStr && evOut === checkoutStr) {
        const calLabel = String(ev.calendarName || calId || '').toLowerCase();
        if (source && calLabel.includes(String(source).toLowerCase())) return;
      }

      conflicts.push({
        calendarId: calId,
        calendarName: sanitizeCalendarName(ev.calendarName, calId),
        title: ev.title || '(Busy / Blocked)',
        start: ev.start,
        end: ev.end
      });
    });
  });

  return conflicts;
}

function getOrCreateLabel(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

function getMonitoredCalendarIds() {
  const ids = CONFIG.CONFLICT_CALENDAR_IDS.slice();
  if (CONFIG.INCLUDE_ALL_IMPORTED_ICALS) {
    CalendarApp.getAllCalendars().forEach((cal) => {
      const id = cal.getId();
      if (id.endsWith('@import.calendar.google.com') && ids.indexOf(id) === -1) {
        ids.push(id);
      }
    });
  }
  return ids;
}

function collectCalendarEvents(calendarIds, startDate, endDate) {
  const map = {};
  calendarIds.forEach((calId) => {
    const cal = CalendarApp.getCalendarById(calId);
    if (!cal) return;
    const calName = sanitizeCalendarName(cal.getName(), calId);
    map[calId] = cal.getEvents(startDate, endDate).map((ev) => ({
      calendarName: calName,
      isAllDay: ev.isAllDayEvent(),
      title: ev.getTitle(),
      description: ev.getDescription(),
      start: ev.getStartTime().toISOString(),
      end: ev.getEndTime().toISOString()
    }));
  });
  return map;
}

function findBookingInMessages(messages) {
  for (let i = messages.length - 1; i >= 0; i--) {
    const parsed = parseBookingEmail(messages[i]);
    if (parsed) return parsed;
  }
  return null;
}

// shortcut: v1 creates events for new confirmations only; date modifications and cancellations are not auto-updated or deleted.
function syncOtaBookingsToCalendar() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) return;

  try {
    const targetCal = CalendarApp.getCalendarById(CONFIG.TARGET_CALENDAR_ID);
    if (!targetCal) {
      throw new Error(`Calendar not found: ${CONFIG.TARGET_CALENDAR_ID}`);
    }

    const label = getOrCreateLabel(CONFIG.SYNCED_LABEL);
    const threads = GmailApp.search(CONFIG.SEARCH_QUERY, 0, 25);
    const calendarIds = getMonitoredCalendarIds();

    threads.forEach((thread) => {
      try {
        const messages = thread.getMessages().map((m) => ({
          from: m.getFrom(),
          subject: m.getSubject(),
          body: m.getPlainBody()
        }));
        const booking = findBookingInMessages(messages);

        if (!booking) return;

        const startTime = new Date(`${booking.checkin}T14:00:00${CONFIG.TIMEZONE_OFFSET}`);
        const endTime = new Date(`${booking.checkout}T12:00:00${CONFIG.TIMEZONE_OFFSET}`);
        const windowStart = new Date(startTime.getTime() - (24 * 60 * 60 * 1000));
        const windowEnd = new Date(endTime.getTime() + (24 * 60 * 60 * 1000));

        const eventsMap = collectCalendarEvents(calendarIds, windowStart, windowEnd);
        const primaryEvents = eventsMap[CONFIG.TARGET_CALENDAR_ID] || [];

        if (hasBookingId(primaryEvents, booking.bookingId)) {
          thread.addLabel(label);
          return;
        }

        const conflicts = findConflicts(
          eventsMap,
          booking.checkin,
          booking.checkout,
          booking.source,
          booking.bookingId
        );
        const prefix = conflicts.length > 0 ? '[CONFLICT] ' : '';
        const title = `${prefix}Booking: ${booking.guest} [${booking.source} #${booking.bookingId}]`;
        const deepLink = buildDeepLink(booking, CONFIG.GENERATOR_BASE_URL);

        const descriptionLines = [
          `Source: ${booking.source}`,
          `Booking ID: ${booking.bookingId}`,
          booking.contact ? `Contact: ${booking.contact}` : null,
          `Pax: ${booking.pax} Pax`,
          booking.amount > 0 ? `Amount: PHP ${booking.amount.toLocaleString('en-US')}` : null,
          'Vehicle: Not provided',
          conflicts.length > 0
            ? `CONFLICTS DETECTED: ${conflicts.map((c) => `${c.title} (${c.calendarName || c.calendarId})`).join('; ')}`
            : null,
          '',
          `Open in CK Generator: ${deepLink}`
        ].filter((line) => line !== null);

        targetCal.createEvent(title, startTime, endTime, {
          location: CONFIG.LOCATION,
          description: descriptionLines.join('\n')
        });

        thread.addLabel(label);
      } catch (err) {
        console.error('Failed to process thread:', err);
      }
    });
  } finally {
    lock.releaseLock();
  }
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    CONFIG,
    detectSource,
    parseFlexibleDate,
    parseBookingEmail,
    findBookingInMessages,
    buildDeepLink,
    sanitizeCalendarName,
    hasBookingId,
    findConflicts
  };
}
