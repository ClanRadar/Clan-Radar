// Run with node tests/short-walks.cjs. Short walks (Settings, off by default, #238). Everyone and every place is made up.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const file = path.join(__dirname, '../custom_components/clan_radar/frontend/clan-radar.js');
let src = fs.readFileSync(file, 'utf8');
const end = src.indexOf('  const defineCard = ');
assert.ok(end > 0);
src = src.slice(0, end) + '  globalThis.card = { detectTrips, PREF, PREF_DEFAULT, Card: PeopleMapCard };\n' + src.slice(end);
const el = () => ({ style: {}, dataset: {}, appendChild() {}, querySelector: () => null });
const g = {
  HTMLElement: class {}, customElements: { define() {}, get() {} }, TextEncoder, TextDecoder, URL, URLSearchParams, Intl, performance,
  document: { createElement: el, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], head: el(), body: el(), currentScript: null },
  navigator: { language: 'en' }, localStorage: { getItem: () => null, setItem() {} }, location: { href: 'http://x/', search: '', pathname: '/', hash: '' },
  console, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, addEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('no network')),
};
g.window = g;
vm.runInContext(src, vm.createContext(g));
const { detectTrips, PREF, PREF_DEFAULT, Card } = g.card;
const plain = (x) => JSON.parse(JSON.stringify(x));

// The same dice every time.
let seed = 7;
const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
const MIN = 60e3, H = 60 * MIN, pid = 'person.demo', trk = 'device_tracker.demo';
const LA = 111320, LO = LA * Math.cos(40 * Math.PI / 180);
const at = (x, y) => ({ lat: 40 + y / LA, lon: -100 + x / LO });  // meters east and north of Home
const day0 = new Date(Date.now() - 48 * H).setHours(0, 0, 0, 0);

function card(states = {}, more = {}) {
  const c = Object.create(Card.prototype);
  const zone = (x, y, radius = 100) => ({ state: '0', attributes: { latitude: at(x, y).lat, longitude: at(x, y).lon, radius } });
  Object.assign(c, {
    _config: {}, _persons: [pid], _hist: {}, _person: pid, _trip: null, _fl: [], _hass: { states: {
      [pid]: { attributes: { device_trackers: [trk] } }, [trk]: { attributes: { source_type: 'gps', latitude: 40, longitude: -100 } },
      'zone.home': zone(0, 0), 'zone.cabin': zone(9000, 0), ...states } },
  }, more);
  for (const k of ['_update', '_draw', '_snapTrips']) c[k] = () => {};
  c.trips = (pts, on) => { PREF.shortWalks = on; const t = c._tripsOf(pid, pts); PREF.shortWalks = false; return t; };
  return c;
}
const c = card();

// Someone lying at home, then a walk along the given spots [minute, meters east, meters north], then home again.
const home = (from, to, every = 20) => { const a = []; for (let m = from; m < to; m += every) a.push({ t: day0 + m * MIN, ...at(gauss() * 8, gauss() * 8), spd: 0, err: 15 }); return a; };
const walk = (start, spots, spd = 1.3, err = 10) => spots.map(([m, x, y]) => ({ t: day0 + (start + m) * MIN, ...at(x, y), spd, err }));

/* off: exactly the trips there were */
assert.equal(PREF_DEFAULT.shortWalks, false);
const block = walk(600, [[3, 130, 40], [5, 150, 100], [7, 170, 10], [9, 130, -20]]);
const drive = []; for (let k = 0; k <= 30; k++) drive.push({ t: day0 + (780 + k / 2) * MIN, ...at(400 * k, 0), spd: 14, err: 8 });
const away = []; for (let k = 0; k < 6; k++) away.push({ t: day0 + (797 + k * 20) * MIN, ...at(12000, 0), spd: 0, err: 15 });
const back = drive.map((p, k) => ({ ...p, t: day0 + (920 + k / 2) * MIN, lon: drive[30 - k].lon }));
const full = [...home(0, 600), ...block, ...home(611, 780), ...drive, ...away, ...back, ...home(937, 1400)];
const noErr = full.map(({ err, ...p }) => p);  // the points as they were before this setting
assert.equal(detectTrips(full).length, 2);
assert.deepEqual(plain(c.trips(full, false)).map((t) => [t.t0, t.t1, t.dist, t.maxMph, t.avgMph, t.live, t.partial, t.pts.length]),
  plain(detectTrips(noErr)).map((t) => [t.t0, t.t1, t.dist, t.maxMph, t.avgMph, t.live, t.partial, t.pts.length]));

/* on: the same trips, plus the walk around the block, in order */
const on = c.trips(full, true);
assert.equal(on.length, 3);
assert.deepEqual(plain(on.filter((t) => !t.short)), plain(detectTrips(full)));
assert.ok(on.every((t, i) => !i || on[i - 1].t0 > t.t0), 'newest first');
const w = on.find((t) => t.short);
assert.ok(w.t0 >= day0 + 595 * MIN && w.t0 <= day0 + 602 * MIN, 'it starts when they set off, not at the last reading from home');
assert.equal(w.t1, day0 + 611 * MIN);
assert.ok(w.dist > 0.2 && w.dist < 0.5 && !w.live && !w.partial);

const shorts = (pts, cc = c) => cc.trips(pts, true).filter((t) => t.short);

/* few readings: one on the way is enough when it says they're walking */
assert.equal(shorts([...home(0, 600), ...walk(600, [[4, 190, 30]]), ...home(609, 900)]).length, 1);
/* a phone that sends no speed needs to be seen moving along */
const slow = [[3, 160, 0], [6, 260, 0], [9, 340, 30], [12, 250, 60], [15, 160, 30]];
assert.equal(shorts([...home(0, 600), ...walk(600, slow, null), ...home(618, 900)]).length, 1);
assert.equal(shorts([...home(0, 600), ...walk(600, [[4, 190, 30]], null), ...home(609, 900)]).length, 0);
/* every 30 seconds, and every 4 to 5 minutes */
const loop = (every) => { const a = []; for (let m = every; m < 14; m += every) { const u = m / 14 * 2 * Math.PI; a.push([m, 95 * (1 - Math.cos(u)), 95 * Math.sin(u)]); } return a; };
for (const every of [0.5, 2, 4.5]) assert.equal(c.trips([...home(0, 600), ...walk(600, loop(every)), ...home(615, 900)], true).length, 1, `a reading every ${every} minutes`);
/* across midnight: one trip */
const late = shorts([...home(0, 1435), ...walk(1435, slow), ...home(1452, 1900)]);
assert.equal(late.length, 1);
assert.notEqual(new Date(late[0].t0).getDate(), new Date(late[0].t1).getDate());
/* three times a day with the dog */
assert.equal(shorts([...home(0, 420), ...walk(420, loop(2)), ...home(435, 780), ...walk(780, loop(2)), ...home(795, 1260), ...walk(1260, loop(2)), ...home(1275, 1430)]).length, 3);
/* still out: it comes once they're back */
assert.equal(shorts([...home(0, 600), ...walk(600, slow)]).length, 0);
/* a trip that already shows isn't there twice */
assert.equal(shorts([...home(0, 600), ...walk(600, [[5, 300, 0], [10, 700, 0], [15, 1000, 0], [20, 700, 0], [25, 300, 0]]), ...home(630, 900)]).length, 0);
/* only around Home: a walk around somewhere else isn't "left home and came back" */
const shift = (pts) => pts.map((p) => ({ ...p, lon: p.lon + 9000 / LO }));
const cabin = shift([...home(0, 600), ...walk(600, slow), ...home(618, 900)]);
assert.equal(shorts(cabin).length, 0);
const until = new Date(Date.now() + 24 * H).toISOString();
const member = (extra) => ({ [trk]: { attributes: { source_type: 'gps', member_id: 'm1', latitude: 40, longitude: -100, ...extra } } });
assert.equal(shorts(cabin, card(member({ home_zone: 'zone.cabin' }))).length, 1, 'their own Home');
const travel = card(member({ home_zone: 'zone.cabin', travel_zone: 'zone.cabin', travel_until: until }), { _fl: [{ id: 'm1', home: null }] });
assert.equal(shorts(cabin, travel).length, 1, 'travel mode');
assert.equal(shorts(full, travel).length, 1, 'and the house they left');

/* what isn't proof of a walk */
const around = (spots, spd, err) => shorts([...home(0, 600), ...walk(600, spots, spd, err), ...home(660, 900)]).length;
assert.equal(around([[4, 118, 0]], 1, 30), 0, 'maybe still at home');
assert.equal(around([[4, 187, 0], [9, 0, 187], [14, -187, 0]], null, 80), 0, 'too rough');
const sat = [170, -170, 170].flatMap((x, k) => [0, 1, 2, 3, 4, 5].map((n) => [4 + (k * 6 + n) * 2, x + n, 0]));
assert.equal(around(sat, null), 0, 'sits at one wrong spot, then at another');
const hops = [60, 120, 180].flatMap((m) => walk(m, [[1, 180, 40]], 0)), once = [[3, 170, 0]], twice = [[3, 150, 0], [6, 170, 0]];
const withHops = (spots) => [...home(0, 600), ...hops, ...walk(600, spots), ...home(612, 900)].sort((x, y) => x.t - y.t);
assert.equal(shorts(withHops(once)).length, 0, 'a phone that keeps jumping needs more than one reading at walking speed');
assert.equal(shorts(withHops(twice)).length, 1);

assert.equal(shorts([...home(0, 600), ...walk(600, [[0, 5, 0], [1, 170, 0], [2, 5, 0]]), ...home(620, 900)]).length, 0, 'out and back in two minutes');

/* a phone lying at home, whole days: no trips that never happened */
const lying = (every, pos) => { const a = []; for (let t = 0; t < 24 * H; t += every * MIN * (0.9 + 0.2 * rnd())) a.push({ t: Math.round(day0 + t), ...pos() }); return a; };
const inside = () => ({ ...at(gauss() * 12, gauss() * 12), err: 15 + rnd() * 30, spd: 0 });
const SPOTS = [[180, 60], [-140, 160], [40, -220]];
const jumpy = {
  'now and then at a neighbor\u2019s': () => (rnd() < 0.03 ? { ...inside(), ...at(180, 60) } : inside()),
  'often at a neighbor\u2019s': () => (rnd() < 0.3 ? { ...inside(), ...at(180, 60) } : inside()),
  'at three places down the street': () => (rnd() < 0.1 ? { ...inside(), ...at(...SPOTS[Math.floor(rnd() * 3)]) } : inside()),
  'rough readings far away': () => (rnd() < 0.2 ? { ...at(gauss() * 900, gauss() * 900), err: 150 + rnd() * 90, spd: 0 } : inside()),
  'all over the yard': () => ({ ...at(gauss() * 45, gauss() * 45), err: 20 + rnd() * 60, spd: 0 }),
  'with a little speed': () => ({ ...at(gauss() * 40, gauss() * 40), err: 20 + rnd() * 60, spd: rnd() < 0.05 ? rnd() * 1.2 : 0 }),
};
let days = 0, wrong = [];
for (const [name, pos] of Object.entries(jumpy)) for (const every of [0.5, 2, 5, 15]) for (let d = 0; d < 6; d++) {
  days++;
  if (shorts(lying(every, pos)).length) wrong.push(`${name}, every ${every} min`);
}
// One that jumps to a wrong spot and stays there for a while.
for (const every of [0.5, 2, 5]) for (let d = 0; d < 12; d++) {
  let s = null;
  days++;
  const pts = lying(every, () => { s = s ? (rnd() < 0.9 ? s : null) : rnd() < 0.03 ? SPOTS[Math.floor(rnd() * 3)] : null; return s ? { ...inside(), ...at(s[0] + gauss() * 8, s[1] + gauss() * 8) } : inside(); });
  if (shorts(pts).length) wrong.push(`stays at a wrong spot, every ${every} min`);
}
assert.deepEqual(wrong, [], `${wrong.length} of ${days} days`);

/* the switch: saved with their login, shown at once, also after opening the card again */
{
  const sent = [], x = card();
  x._raw = { callWS: (m) => { sent.push(m); return Promise.resolve(); } };
  x._hist[pid] = { ok: true, pts: full, trips: x.trips(full, false) };
  const tick = (checked) => x._formInput({ type: 'change', target: { type: 'checkbox', checked, dataset: { pref: 'shortWalks' } } });
  tick(true);
  assert.equal(x._hist[pid].trips.length, 3);
  assert.deepEqual(plain(sent.at(-1)), { type: 'frontend/set_user_data', key: 'clan_radar', value: { shortWalks: true } });
  x._trip = x._hist[pid].trips.find((t) => t.short).t0;
  tick(false);
  assert.equal(x._hist[pid].trips.length, 2);
  assert.equal(x._trip, null, 'an open short walk closes with the setting');
  assert.deepEqual(plain(sent.at(-1).value), {});
  // Their settings come in after the trips: Home Assistant or the page was restarted.
  const y = card({}, { _raw: null, _setMode() {}, _holidayIntro() {}, _startSearch: '' });
  y._hist[pid] = { ok: true, pts: full, trips: y.trips(full, false) };
  Object.assign(PREF, { shortWalks: true });
  y._prefsLoaded();
  assert.equal(y._hist[pid].trips.length, 3);
  PREF.shortWalks = false;
}

/* a short walk says so in the list and when it's open on the map, an ordinary trip never does */
{
  const x = card(), box = { classList: { add() {}, remove() {} }, innerHTML: '' };
  Object.assign(x, { _root: { querySelector: () => box }, _place: () => 'Home', _playUi() {}, _follow: null, _hours: 72, _range: null, _ciData: {},
    _isAdmin: () => false, _canHist: () => true, _flMemberOf: () => null, _timelineHtml: (items, row) => items.map((i) => row(i.trip || i.t || i)).join('') });
  for (const k of ['_avatar', '_ciButtonHtml', '_homeBoxHtml', '_ciListHtml']) x[k] = () => '';
  x._hass.states[pid].state = 'home';
  x._hist[pid] = { ok: true, pts: full, trips: x.trips(full, true) };
  const list = x._tripsHtml().split('<button class="trip ').slice(1);
  assert.equal(list.length, 3);
  const has = (html) => html.includes('mdi:walk"') && html.includes('Short Walk</span>');
  for (const t of x._hist[pid].trips) {
    const row = list.find((r) => r.includes(`data-trip="${t.t0}"`));
    assert.equal(has(row), !!t.short, 'in the list');
    x._trip = t.t0;
    x._renderTripCard();
    assert.ok(box.innerHTML.includes('class="stats"'));
    assert.equal(has(box.innerHTML), !!t.short, 'open on the map');
    if (!t.short) assert.ok(!/Short Walk/.test(row + box.innerHTML));
  }
}

/* readings carry how far off they may be, from a Clan Radar phone and from another tracker */
(async () => {
  const F = ['tst', 'lat', 'lon', 'acc', 'vel', 'backfilled'], s = Math.floor(day0 / 1000);
  const z = card(member({}), { _range: null, _hours: 24 });
  z._hass.callWS = async (m) => (m.type === 'clan_radar/track' ? { fields: F, points: [[s, 40, -100, 12, 0, 0], [s + 60, 40, -100, null, 0, 0]] }
    : { [trk]: [{ a: { latitude: 40, longitude: -100, gps_accuracy: 20 }, lu: s }, { a: { latitude: 40.01, longitude: -100 }, lu: s + 600 }] });
  assert.deepEqual(plain((await z._fetchHist(trk, null)).pts.map((p) => p.err)), [12, null]);
  assert.deepEqual(plain((await z._fetchRec(trk, 24)).pts.map((p) => p.err)), [20, null]);
  console.log('ok', days, 'days at home');
})().catch((e) => { console.error(e); process.exit(1); });
