import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function loadAppContext({ fakeNowIso = null } = {}) {
  const html = fs.readFileSync(new URL('./index.html', import.meta.url), 'utf8');
  const match = html.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(match, 'Could not extract inline <script> from index.html');

  const elements = new Map();
  const makeEl = (tag = 'div') => {
    const children = [];
    const el = {
      tagName: tag.toUpperCase(),
      value: '',
      textContent: '',
      placeholder: '',
      className: '',
      title: '',
      type: 'text',
      min: '',
      open: false,
      dataset: {},
      style: {},
      children,
      _innerHTML: '',
      set innerHTML(v) {
        this._innerHTML = String(v);
        if (v === '') children.length = 0;
      },
      get innerHTML() {
        return this._innerHTML;
      },
      replaceChildren(...nodes) {
        children.splice(0, children.length, ...nodes);
      },
      showModal() {
        this.open = true;
      },
      close() {
        this.open = false;
      },
      toDataURL() {
        return 'data:image/png;base64,test';
      },
      _drawn: [],
      classList: {
        _set: new Set(),
        add(c) { this._set.add(c); },
        remove(c) { this._set.delete(c); },
        contains(c) { return this._set.has(c); }
      },
      appendChild(child) {
        children.push(child);
        return child;
      },
      addEventListener() {},
      getContext() {
        return {
          font: '',
          fillStyle: '',
          textBaseline: '',
          drawImage() { el._drawn.length = 0; },
          fillText(t, x, y) { el._drawn.push({ t, x, y }); },
          fillRect() {},
          measureText: () => ({ width: 50 })
        };
      }
    };
    return el;
  };

  const getEl = (id) => {
    if (!elements.has(id)) {
      const el = makeEl(id.includes('Canvas') ? 'canvas' : 'input');
      if (id === 'selectVehicleEntering') el.value = 'auto';
      if (id === 'selectPetAccompanying') el.value = 'no';
      if (id === 'selectPetType') el.value = 'dog';
      if (id === 'inputPetCount') el.value = '1';
      elements.set(id, el);
    }
    return elements.get(id);
  };

  const RealDate = Date;
  const FakeDate = fakeNowIso
    ? class extends RealDate {
        constructor(...args) {
          super(...(args.length === 0 ? [fakeNowIso] : args));
        }
        static now() {
          return new RealDate(fakeNowIso).getTime();
        }
      }
    : RealDate;

  const sandbox = {
    console,
    Date: FakeDate,
    Intl,
    Set,
    Map,
    Math,
    Number,
    String,
    Boolean,
    Array,
    Object,
    RegExp,
    parseInt,
    parseFloat,
    isNaN,
    URLSearchParams,
    setTimeout: () => 0,
    clearTimeout: () => {},
    Image: class {
      constructor() {
        this.naturalWidth = 2550;
        this.naturalHeight = 3900;
        this.width = 2550;
        this.height = 3900;
      }
    },
    window: {
      innerWidth: 1280,
      scrollTo() {},
      addEventListener() {}
    },
    navigator: {},
    document: {
      getElementById: getEl,
      createElement: makeEl
    }
  };

  vm.runInNewContext(match[1], sandbox);
  // Mark templates loaded so renderAuth / renderNewReceipt run during tests.
  vm.runInNewContext('newReceiptLoaded = true; authLoaded = true;', sandbox);
  return { sandbox, getEl };
}

test('calculateStay handles 2026 & 2027 Philippine holidays and weekdays', () => {
  const { sandbox } = loadAppContext();
  assert.equal(sandbox.calculateStay('2026-05-01', '2026-05-03', 1000).totalAmount, 3600);
  // Monday Nov 1, 2027 (All Saints Day) is a fixed MM-DD holiday -> 1800
  assert.equal(sandbox.calculateStay('2027-11-01', '2027-11-02', 0).totalAmount, 1800);
  // Tuesday May 4, 2027 (regular weekday) -> 1500
  assert.equal(sandbox.calculateStay('2027-05-04', '2027-05-05', 0).totalAmount, 1500);
});

test('getManilaDateFormatted matches Asia/Manila Month D, YYYY', () => {
  const { sandbox } = loadAppContext({ fakeNowIso: '2026-12-08T18:30:00Z' }); // 2026-12-09 02:30 Manila
  assert.equal(sandbox.getManilaDateFormatted(), 'December 9, 2026');
});

test('parseChatText does not match vehicle or pet keywords inside guest names', () => {
  const { sandbox, getEl } = loadAppContext();
  getEl('chatInput').value = 'Guest: Carlos Santos\nDates: 2026-05-04 to 2026-05-05';
  sandbox.parseChatText();
  assert.equal(getEl('inputVehicleModel').value, '');
  assert.equal(getEl('inputVehiclePlate').value, '');
  assert.equal(getEl('selectPetAccompanying').value, 'no');

  getEl('chatInput').value = 'Guest: Peter Cruz\nDates: 2026-05-04 to 2026-05-05';
  sandbox.parseChatText();
  assert.equal(getEl('selectPetAccompanying').value, 'no');
});

test('parseChatText clears stale phone, vehicle, and plate on subsequent parse', () => {
  const { sandbox, getEl } = loadAppContext();
  sandbox.loadSampleText();
  assert.equal(getEl('inputVehicleModel').value, 'Toyota Innova');
  assert.equal(getEl('inputVehiclePlate').value, 'XYZ 9876');
  assert.equal(getEl('inputContact').value, '+63 917 888 9999');

  getEl('chatInput').value = 'Guest: Maria Santos\nDates: 2026-05-04 to 2026-05-05';
  sandbox.parseChatText();
  assert.equal(getEl('inputContact').value, '');
  assert.equal(getEl('inputVehicleModel').value, '');
  assert.equal(getEl('inputVehiclePlate').value, '');
  assert.equal(getEl('selectVehicleEntering').value, 'auto');
});

test('parseChatText supports 7 total guests (lead + 6 companions) and avoids HTML injection', () => {
  const { sandbox, getEl } = loadAppContext();
  getEl('chatInput').value = [
    'Guest: Lead One (30) Passport',
    'Companions: Juan "Jun" Cruz, "><img src=x onerror=1>, C3, C4, C5, C6'
  ].join('\n');
  sandbox.parseChatText();

  assert.equal(sandbox.getCalculatedPax(), '7 Pax');
  const rows = getEl('visitorsList').children;
  assert.equal(rows.length, 7);
  assert.equal(rows[1].children[0].value, 'Juan "jun" Cruz');
  assert.equal(rows[2].children[0].value, '"><img Src=x Onerror=1>');
  assert.equal(getEl('visitorsList')._innerHTML, '');
});

test('clearForm resets visitors before preview render runs', () => {
  const { sandbox, getEl } = loadAppContext();
  const drawnPax = [];
  const origRender = sandbox.renderNewReceipt;
  sandbox.renderNewReceipt = function () {
    drawnPax.push(sandbox.getCalculatedPax());
    return origRender.apply(this, arguments);
  };

  sandbox.loadSampleText();
  drawnPax.length = 0;
  sandbox.clearForm();

  assert.deepEqual(drawnPax, ['1 Pax']);
  assert.equal(getEl('inputPax').value, '1 Pax');
});

test('applyDatePreset this_weekend never picks past dates on Saturday or Sunday', () => {
  // Saturday 2026-05-09 -> check-in 2026-05-09, check-out 2026-05-10
  {
    const { sandbox, getEl } = loadAppContext({ fakeNowIso: '2026-05-09T10:00:00+08:00' });
    sandbox.applyDatePreset('this_weekend');
    assert.equal(getEl('inputCheckin').value, '2026-05-09');
    assert.equal(getEl('inputCheckout').value, '2026-05-10');
  }
  // Sunday 2026-05-10 -> check-in next Friday 2026-05-15, check-out 2026-05-17
  {
    const { sandbox, getEl } = loadAppContext({ fakeNowIso: '2026-05-10T10:00:00+08:00' });
    sandbox.applyDatePreset('this_weekend');
    assert.equal(getEl('inputCheckin').value, '2026-05-15');
    assert.equal(getEl('inputCheckout').value, '2026-05-17');
  }
});

test('applyQueryParams pre-fills form, calculates rate, parses companions, and switches to auth', () => {
  const { sandbox, getEl } = loadAppContext();
  const applied = sandbox.applyQueryParams(
    '?guest=Maria+Santos&contact=09171234567&checkin=2026-05-10&checkout=2026-05-12&dp=1000&companions=Pedro+Santos+(8)+N/A&doc=auth'
  );
  assert.equal(applied, true);
  assert.equal(getEl('inputGuest').value, 'Maria Santos');
  assert.equal(getEl('inputContact').value, '09171234567');
  assert.equal(getEl('inputCheckin').value, '2026-05-10');
  assert.equal(getEl('inputCheckout').value, '2026-05-12');
  assert.equal(getEl('inputDp').value, 1000);
  assert.equal(getEl('inputAmount').value, 3300);
  assert.equal(sandbox.getCalculatedPax(), '2 Pax');
  assert.equal(sandbox.getDocTypeName(), 'Gate_Authorization');
});

test('buildGoogleCalendarUrl builds valid Asia/Manila event template with deep link', () => {
  const { sandbox } = loadAppContext();
  sandbox.applyQueryParams(
    '?guest=Juan+Dela+Cruz&contact=%2B63+917+888+9999&checkin=2026-05-10&checkout=2026-05-12&dp=1000&vehicle=Toyota+Innova&plate=XYZ+9876&companions=Juan+Dela+Cruz+(30)+Driver+License,+Maria+Dela+Cruz+(28)+Passport'
  );
  const urlStr = sandbox.buildGoogleCalendarUrl();
  const parsed = new URL(urlStr);
  assert.equal(parsed.origin + parsed.pathname, 'https://calendar.google.com/calendar/render');
  assert.equal(parsed.searchParams.get('action'), 'TEMPLATE');
  assert.equal(parsed.searchParams.get('ctz'), 'Asia/Manila');
  assert.equal(parsed.searchParams.get('dates'), '20260510T140000/20260512T120000');
  assert.match(parsed.searchParams.get('text'), /^Booking: Juan Dela Cruz \(30\); Maria Dela Cruz \(28\)/);
  const details = parsed.searchParams.get('details');
  assert.match(details, /Open in CK Generator: https:\/\/markandre0425\.github\.io\/CKBooking\/\?/);
  assert.match(details, /Balance: PHP 2,300/);
});

test('applyDatePreset silent=true sets dates without showing toast', () => {
  const { sandbox, getEl } = loadAppContext();
  sandbox.applyDatePreset('today_1n', true);
  assert.ok(getEl('inputCheckin').value);
  assert.equal(getEl('toast').classList.contains('show'), false);
});

test('stepPax and manual Pax input override and return to auto cleanly', () => {
  const { sandbox, getEl } = loadAppContext();
  getEl('inputPax').value = '1 Pax';
  sandbox.stepPax(1);
  assert.equal(getEl('inputPax').value, '2 Pax');
  assert.equal(sandbox.getEffectivePax(), '2 Pax');

  sandbox.stepPax(-1);
  assert.equal(getEl('inputPax').value, '1 Pax');
  sandbox.stepPax(-1);
  assert.equal(getEl('inputPax').value, '1 Pax');

  getEl('inputPax').value = '5';
  sandbox.onManualPaxChange();
  assert.equal(sandbox.getEffectivePax(), '5 Pax');

  getEl('inputPax').value = '';
  sandbox.onManualPaxChange();
  assert.equal(sandbox.getEffectivePax(), sandbox.getCalculatedPax());
});

test('applyQueryParams applies pax param and updates inputCheckout.min', () => {
  const { sandbox, getEl } = loadAppContext();
  sandbox.applyQueryParams('?guest=Ana&checkin=2027-01-10&checkout=2027-01-12&pax=4');
  assert.equal(sandbox.getEffectivePax(), '4 Pax');
  assert.equal(getEl('inputPax').value, '4 Pax');
  assert.equal(getEl('inputCheckout').min, '2027-01-11');
});

test('showImageViewerModal and hideImageViewerModal toggle native dialog state', () => {
  const { sandbox, getEl } = loadAppContext();
  const modal = getEl('imageViewerModal');
  assert.equal(modal.open, false);

  sandbox.showImageViewerModal('Test Modal');
  assert.equal(modal.open, true);
  assert.equal(getEl('imageViewerTitle').textContent, 'Test Modal');
  assert.equal(getEl('imageViewerImg').src, 'data:image/png;base64,test');

  sandbox.hideImageViewerModal();
  assert.equal(modal.open, false);
});

test('plate-only entry, Vehicle Entering = no, and separate Vehicle/Plate parsing stay consistent', () => {
  const { sandbox, getEl } = loadAppContext();
  getEl('inputGuest').value = 'Juan Dela Cruz';
  getEl('inputCheckin').value = '2026-06-10';
  getEl('inputCheckout').value = '2026-06-12';
  getEl('inputVehicleModel').value = '';
  getEl('inputVehiclePlate').value = 'ABC 1234';
  getEl('selectVehicleEntering').value = 'auto';

  sandbox.renderAuth();
  const authDrawn = getEl('authCanvas')._drawn;
  assert.ok(authDrawn.some((d) => d.t === 'X' && d.x === 675 && d.y === 1430));
  assert.ok(authDrawn.some((d) => d.t === 'ABC 1234'));

  const calUrl = new URL(sandbox.buildGoogleCalendarUrl());
  assert.match(calUrl.searchParams.get('details'), /Vehicle: Plate: ABC 1234/);
  assert.match(sandbox.buildBookingDeepLink(), /plate=ABC\+1234/);

  getEl('selectVehicleEntering').value = 'no';
  getEl('inputVehicleModel').value = 'Toyota Vios';
  const calNo = new URL(sandbox.buildGoogleCalendarUrl());
  assert.match(calNo.searchParams.get('details'), /Vehicle: Not provided/);
  assert.doesNotMatch(sandbox.buildBookingDeepLink(), /vehicle=|plate=/);

  getEl('chatInput').value = 'Guest: Ana\nVehicle: Honda City\nPlate No.: NGA 4567';
  sandbox.parseChatText();
  assert.equal(getEl('inputVehicleModel').value, 'Honda City');
  assert.equal(getEl('inputVehiclePlate').value, 'NGA 4567');

  getEl('chatInput').value = 'Guest: Ben\nPlate: XYZ 7890';
  sandbox.parseChatText();
  assert.equal(getEl('inputVehicleModel').value, '');
  assert.equal(getEl('inputVehiclePlate').value, 'XYZ 7890');
});

test('next_weekend is always distinct from this_weekend across days of week', () => {
  for (const iso of ['2026-12-10T10:00:00+08:00', '2026-05-09T10:00:00+08:00', '2026-05-10T10:00:00+08:00']) {
    const { sandbox, getEl } = loadAppContext({ fakeNowIso: iso });
    sandbox.applyDatePreset('this_weekend');
    const twIn = getEl('inputCheckin').value;
    sandbox.applyDatePreset('next_weekend');
    const nwIn = getEl('inputCheckin').value;
    assert.notEqual(twIn, nwIn, `Collision on ${iso}`);
    assert.ok(nwIn > twIn, `Expected ${nwIn} > ${twIn} on ${iso}`);
  }
});

test('renderAuth uses inputDateIssued, parseChatText syncs preset/min, clearForm resets pet fields, and Receipt aligns with Amount & Visitors', () => {
  const { sandbox, getEl } = loadAppContext();
  getEl('inputDateIssued').value = '2026-11-20';
  sandbox.renderAuth();
  assert.ok(getEl('authCanvas')._drawn.some((d) => d.t === 'November 20, 2026'));

  getEl('chatInput').value = 'Guest: Maria Santos\nDates: 2026-05-10 to 2026-05-12';
  sandbox.parseChatText();
  assert.equal(getEl('selectDatePreset').value, 'custom');
  assert.equal(getEl('inputCheckout').min, '2026-05-11');

  getEl('selectPetType').value = 'cat';
  getEl('inputPetCount').value = '3';
  sandbox.clearForm();
  assert.equal(getEl('selectPetType').value, 'dog');
  assert.equal(getEl('inputPetCount').value, '1');

  getEl('inputAmount').value = '';
  sandbox.updateFinancialBanner();
  assert.equal(getEl('statTotal').textContent, '₱0');

  getEl('inputGuest').value = 'Primary Lead';
  sandbox.onVisitorChange(0, 'name', 'Companion One');
  sandbox.onVisitorChange(0, 'age', '25');
  sandbox.renderNewReceipt();
  const recDrawn = getEl('newReceiptCanvas')._drawn;
  assert.ok(recDrawn.some((d) => d.t === 'Primary Lead' && d.y === 715));
  assert.ok(recDrawn.some((d) => d.t === 'Companion One' && d.y === 737));
});
