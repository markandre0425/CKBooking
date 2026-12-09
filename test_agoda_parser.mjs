import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function loadAppsScript() {
  const code = fs.readFileSync(new URL('./automation/agoda_to_calendar.gs', import.meta.url), 'utf8');
  const mod = { exports: {} };
  vm.runInNewContext(code, {
    module: mod,
    exports: mod.exports,
    Date,
    Object,
    Array,
    String,
    Number,
    Math,
    RegExp,
    parseInt,
    parseFloat,
    encodeURIComponent
  });
  return mod.exports;
}

test('parseBookingEmail parses Agoda YCS email format', () => {
  const { parseBookingEmail, buildDeepLink } = loadAppsScript();
  const parsed = parseBookingEmail({
    from: 'Agoda YCS <no-reply@agoda.com>',
    subject: 'New Booking Confirmation - Booking ID: 123456789',
    body: [
      'Property: CK Transient Inn Unit 4-224',
      'Booking ID: 123456789',
      'Customer Name: Juan Dela Cruz',
      'Check-in: Sun, 10 May 2026',
      'Check-out: Tue, 12 May 2026',
      'Occupancy: 3',
      'Net Rate: PHP 3,300.00'
    ].join('\n')
  });

  assert.deepEqual({ ...parsed }, {
    source: 'Agoda',
    bookingId: '123456789',
    guest: 'Juan Dela Cruz',
    contact: '',
    checkin: '2026-05-10',
    checkout: '2026-05-12',
    pax: 3,
    amount: 3300
  });

  const link = buildDeepLink(parsed);
  assert.match(link, /^https:\/\/markandre0425\.github\.io\/CKBooking\/\?/);
  assert.match(link, /guest=Juan%20Dela%20Cruz/);
  assert.match(link, /checkin=2026-05-10/);
  assert.match(link, /pax=3/);
  assert.match(link, /amount=3300/);
});

test('parseBookingEmail parses Agoda Homes Month DD, YYYY format', () => {
  const { parseBookingEmail } = loadAppsScript();
  const parsed = parseBookingEmail({
    from: 'Agoda Homes <noreply@agoda.com>',
    subject: 'Booking Confirmed #AGD-99881',
    body: [
      'Booking Reference: AGD-99881',
      'Guest Name: Maria Clara',
      'Check-in Date: May 15, 2026',
      'Check-out Date: May 17, 2026',
      'No. of Guests: 2',
      'Total Payout: PHP 3,600'
    ].join('\n')
  });

  assert.equal(parsed.source, 'Agoda');
  assert.equal(parsed.bookingId, 'AGD-99881');
  assert.equal(parsed.guest, 'Maria Clara');
  assert.equal(parsed.checkin, '2026-05-15');
  assert.equal(parsed.checkout, '2026-05-17');
  assert.equal(parsed.amount, 3600);
});

test('parseBookingEmail parses Airbnb confirmation format', () => {
  const { parseBookingEmail } = loadAppsScript();
  const parsed = parseBookingEmail({
    from: 'Airbnb <automated@airbnb.com>',
    subject: 'Reservation confirmed - HMAB1234CD',
    body: [
      'Confirmation code: HMAB1234CD',
      'Guest name: Carlos Reyes',
      'Check-in: 2026-06-01',
      'Checkout: 2026-06-03',
      'Guests: 4',
      'You earn: ₱3,000.00'
    ].join('\n')
  });

  assert.equal(parsed.source, 'Airbnb');
  assert.equal(parsed.bookingId, 'HMAB1234CD');
  assert.equal(parsed.guest, 'Carlos Reyes');
  assert.equal(parsed.checkin, '2026-06-01');
  assert.equal(parsed.checkout, '2026-06-03');
  assert.equal(parsed.pax, 4);
  assert.equal(parsed.amount, 3000);
});

test('parseBookingEmail parses Booking.com confirmation format', () => {
  const { parseBookingEmail } = loadAppsScript();
  const parsed = parseBookingEmail({
    from: 'Booking.com <noreply@booking.com>',
    subject: 'New reservation 4455667788',
    body: [
      'Reservation number: 4455667788',
      'Lead Guest: Ana Santos',
      'Check-in: June 10, 2026',
      'Check-out: June 12, 2026',
      'Total price: PHP 3,200'
    ].join('\n')
  });

  assert.equal(parsed.source, 'Booking.com');
  assert.equal(parsed.bookingId, '4455667788');
  assert.equal(parsed.guest, 'Ana Santos');
  assert.equal(parsed.checkin, '2026-06-10');
  assert.equal(parsed.checkout, '2026-06-12');
  assert.equal(parsed.amount, 3200);
});

test('parseBookingEmail skips non-booking partner notices', () => {
  const { parseBookingEmail } = loadAppsScript();
  const parsed = parseBookingEmail({
    from: '"Booking.com" <noreply@booking.com>',
    subject: 'Booking.com - Final Notice - Your booking.com partner update',
    body: 'Please verify your partner account details before Friday.'
  });
  assert.equal(parsed, null);
});

test('parseBookingEmail rejects cancellation, declined, and expired emails', () => {
  const { parseBookingEmail } = loadAppsScript();
  const airbnbCancel = parseBookingEmail({
    from: 'Airbnb <automated@airbnb.com>',
    subject: 'Reservation HMAB1234CD cancelled',
    body: [
      'Confirmation code: HMAB1234CD',
      'Guest name: Carlos Reyes',
      'Check-in: 2026-06-01',
      'Checkout: 2026-06-03'
    ].join('\n')
  });
  assert.equal(airbnbCancel, null);

  const agodaCancel = parseBookingEmail({
    from: 'Agoda YCS <no-reply@agoda.com>',
    subject: 'Agoda Booking Cancelled - Booking ID: 987654321',
    body: [
      'Booking ID: 987654321',
      'Customer Name: Juan Dela Cruz',
      'Check-in: 10 May 2026',
      'Check-out: 12 May 2026'
    ].join('\n')
  });
  assert.equal(agodaCancel, null);
});

test('hasBookingId deduplicates and findConflicts ignores exact Agoda iCal mirror but flags real overlaps', () => {
  const { CONFIG, hasBookingId, findConflicts } = loadAppsScript();

  const existing = [{
    title: 'Booking: Juan Dela Cruz [Agoda #123456789]',
    description: 'Booking ID: 123456789',
    start: '2026-05-10T14:00:00+08:00',
    end: '2026-05-12T12:00:00+08:00'
  }];
  assert.equal(hasBookingId(existing, '123456789'), true);
  assert.equal(hasBookingId(existing, '999999999'), false);

  // Exact Agoda iCal feed block for same dates should NOT trigger a false conflict
  const eventsMapNoConflict = {
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': [{
      calendarName: '58855721 Agoda',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-05-10T00:00:00+08:00',
      end: '2026-05-12T00:00:00+08:00'
    }]
  };
  assert.equal(findConflicts(eventsMapNoConflict, '2026-05-10', '2026-05-12', 'Agoda', '123456789').length, 0);

  // Back-to-back turnover on iCal (May 10-12 followed by May 12-14 all-day iCal) must NOT trigger conflict
  const eventsMapTurnover = {
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': [{
      calendarName: '58855721 Agoda',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-05-12T00:00:00+08:00',
      end: '2026-05-14T00:00:00+08:00'
    }]
  };
  assert.equal(findConflicts(eventsMapTurnover, '2026-05-10', '2026-05-12', 'Agoda', '123456789').length, 0);

  // Exact Airbnb iCal feed block for same dates should NOT trigger a false conflict
  const eventsMapAirbnbNoConflict = {
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'airbnb123@import.calendar.google.com': [{
      calendarName: 'Airbnb Unit 4-224',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-06-01T00:00:00+08:00',
      end: '2026-06-03T00:00:00+08:00'
    }]
  };
  assert.equal(findConflicts(eventsMapAirbnbNoConflict, '2026-06-01', '2026-06-03', 'Airbnb', 'HMAB1234CD').length, 0);

  // Exact-date cross-channel collision: Airbnb email matching Agoda iCal "Reserved" MUST flag conflict
  const eventsMapExactCross = {
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': [{
      calendarName: '58855721 Agoda',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-06-01T00:00:00+08:00',
      end: '2026-06-03T00:00:00+08:00'
    }]
  };
  assert.equal(findConflicts(eventsMapExactCross, '2026-06-01', '2026-06-03', 'Airbnb', 'HMAB1234CD').length, 1);

  // Cross-channel overlap: Airbnb email overlapping an Agoda iCal block MUST flag a conflict
  const eventsMapCrossChannel = {
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': [{
      calendarName: '58855721 Agoda',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-06-02T00:00:00+08:00',
      end: '2026-06-04T00:00:00+08:00'
    }]
  };
  const crossConflicts = findConflicts(eventsMapCrossChannel, '2026-06-01', '2026-06-03', 'Airbnb', 'HMAB1234CD');
  assert.equal(crossConflicts.length, 1);

  // Overlapping direct booking on primary calendar MUST trigger conflict
  const eventsMapWithConflict = {
    [CONFIG.TARGET_CALENDAR_ID]: [{
      calendarName: 'cktransientinn@gmail.com',
      isAllDay: false,
      title: 'Booking: Messenger Guest',
      description: 'Booking ID: DIRECT-1',
      start: '2026-05-11T14:00:00+08:00',
      end: '2026-05-13T12:00:00+08:00'
    }],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': []
  };
  const conflicts = findConflicts(eventsMapWithConflict, '2026-05-10', '2026-05-12', 'Agoda', '123456789');
  assert.equal(conflicts.length, 1);
  assert.equal(conflicts[0].title, 'Booking: Messenger Guest');
});

test('findBookingInMessages finds confirmation message even when follow-up reply is newer', () => {
  const { findBookingInMessages } = loadAppsScript();
  const found = findBookingInMessages([
    {
      from: 'Agoda YCS <no-reply@agoda.com>',
      subject: 'New Booking Confirmation - Booking ID: 555666777',
      body: 'Booking ID: 555666777\nCustomer Name: Elena Cruz\nCheck-in: 10 May 2026\nCheck-out: 12 May 2026\nNet Rate: PHP 3,300'
    },
    {
      from: 'Elena Cruz <elena@example.com>',
      subject: 'Re: New Booking Confirmation',
      body: 'Hi, what time is early check-in?'
    }
  ]);
  assert.ok(found);
  assert.equal(found.bookingId, '555666777');
  assert.equal(found.guest, 'Elena Cruz');
});

test('SEARCH_QUERY scopes cancellation exclusion to subject and parser handles multiline HTML-table plain text', () => {
  const { CONFIG, parseBookingEmail } = loadAppsScript();
  assert.match(CONFIG.SEARCH_QUERY, /-subject:\(cancelled OR canceled\)/);
  assert.doesNotMatch(CONFIG.SEARCH_QUERY, /(?:^|\s)-cancelled(?:\s|$)/);

  const multilineAirbnb = parseBookingEmail({
    from: 'Airbnb <automated@airbnb.com>',
    subject: 'Reservation confirmed for Dec 14',
    body: [
      'Confirmation code',
      'HMTABLE999',
      'Guest name',
      'Marco Polo',
      'Phone',
      '+63 917 555 0101',
      'Check-in',
      'Dec 14, 2026',
      'Checkout',
      'Dec 16, 2026',
      'Guests',
      '2',
      'You earn',
      'PHP 3,600.00',
      'Cancellation policy: Free if canceled 5 days before check-in.'
    ].join('\n')
  });

  assert.deepEqual({ ...multilineAirbnb }, {
    source: 'Airbnb',
    bookingId: 'HMTABLE999',
    guest: 'Marco Polo',
    contact: '+63 917 555 0101',
    checkin: '2026-12-14',
    checkout: '2026-12-16',
    pax: 2,
    amount: 3600
  });
});

test('sanitizeCalendarName scrubs secret iCal URLs in conflict results', () => {
  const { CONFIG, sanitizeCalendarName, findConflicts } = loadAppsScript();
  assert.equal(
    sanitizeCalendarName('https://ycs.agoda.com/en-us/api/ari/icalendar?key=SECRET123', 'id@import.calendar.google.com'),
    'Agoda iCal'
  );
  assert.equal(
    sanitizeCalendarName('https://www.airbnb.com/calendar/ical/12345.ics?s=SECRET456', 'ab@import.calendar.google.com'),
    'Airbnb iCal'
  );

  const conflicts = findConflicts({
    [CONFIG.TARGET_CALENDAR_ID]: [],
    'oj4kk701udi9qfb3tc26fbcirb11q5ub@import.calendar.google.com': [{
      calendarName: 'https://ycs.agoda.com/en-us/api/ari/icalendar?key=TOPSECRET',
      isAllDay: true,
      title: 'Reserved',
      description: '',
      start: '2026-06-01T00:00:00+08:00',
      end: '2026-06-03T00:00:00+08:00'
    }]
  }, '2026-06-01', '2026-06-03', 'Airbnb', 'HMAB1234CD');

  assert.equal(conflicts.length, 1);
  assert.equal(conflicts[0].calendarName, 'Agoda iCal');
  assert.doesNotMatch(conflicts[0].calendarName, /TOPSECRET|key=/);
});
