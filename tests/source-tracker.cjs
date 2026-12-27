'use strict';
// Someone with two trackers of the same brand: Source names the one Home Assistant is using (#215). Made-up people only.
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const file = path.join(__dirname, '../custom_components/clan_radar/frontend/clan-radar.js');
let src = fs.readFileSync(file, 'utf8');
const end = src.indexOf('  const defineCard = ');
assert(end > 0, 'card definition not found');
src = src.slice(0, end) + '  globalThis.card = { Card: PeopleMapCard };\n' + src.slice(end);
const el = () => ({ style: {}, dataset: {}, appendChild() {}, querySelector: () => null });
const context = {
  HTMLElement: class {}, customElements: { define() {}, get() {} }, TextEncoder, TextDecoder, URL, URLSearchParams, Intl, performance, console,
  document: { createElement: el, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], head: el(), body: el(), currentScript: null },
  navigator: { language: 'en' }, localStorage: { getItem: () => null, setItem() {} }, location: { href: 'http://x/', search: '', pathname: '/', hash: '' },
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, addEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('offline')),
};
context.window = context;
vm.runInContext(src, vm.createContext(context), { filename: file });
const { Card } = context.card;

const SAM = 'person.sam', KEYS = 'device_tracker.sam_keys', BAG = 'device_tracker.sam_bag';
const iso = (min) => new Date(Date.now() - min * 6e4).toISOString();
const tracker = (id, name, home, min) => ({
  entity_id: id, state: home ? 'home' : 'not_home', last_updated: iso(min), last_changed: iso(min),
  attributes: { friendly_name: name, latitude: home ? 40 : 41, longitude: -100, source_type: 'gps' },
});
// The Source line in the People list, with the person following the tracker heard last, like Home Assistant does
function setup(trackers, { platform = 'tile', names = { tile: 'Tile' }, members = [], devices = {} } = {}) {
  const used = trackers.reduce((a, b) => (b.last_updated > a.last_updated ? b : a));
  const states = {
    'zone.home': { entity_id: 'zone.home', state: '0', attributes: { latitude: 40, longitude: -100, radius: 100, friendly_name: 'Home' } },
    [SAM]: { entity_id: SAM, state: used.state, last_updated: used.last_updated, last_changed: used.last_changed,
      attributes: { friendly_name: 'Sam', latitude: used.attributes.latitude, longitude: -100, source: used.entity_id, device_trackers: trackers.map((t) => t.entity_id) } },
  };
  const entities = {};
  for (const t of trackers) { states[t.entity_id] = t; entities[t.entity_id] = { platform, device_id: 'dev_' + t.entity_id }; }
  const card = Object.create(Card.prototype);
  const hass = { states, entities, devices, user: { id: 'u', is_admin: true }, config: { components: [], unit_system: {} } };
  Object.assign(card, { _config: {}, _persons: [SAM], _hist: {}, _fl: members, _srcNames: names, _me: {}, _hidden: [], _hass: hass, _raw: hass });
  return card;
}
function source(trackers, options) {
  const html = setup(trackers, options)._peopleHtml();
  assert(html.includes('Sam'), 'Sam is in the People list');
  assert(!html.includes('<img src=x'), 'a tracker name is never used as HTML');
  return (html.match(/crosshairs-gps"><\/ha-icon>([^<]*)</) || [])[1];
}

// The two Tiles from #215: whichever one is used is named
assert.strictEqual(source([tracker(KEYS, 'House keys', true, 1), tracker(BAG, 'School bag', false, 9)]), 'Source: Tile \u00b7 House keys');
assert.strictEqual(source([tracker(KEYS, 'House keys', true, 9), tracker(BAG, 'School bag', false, 1)]), 'Source: Tile \u00b7 School bag');
// One tracker: nothing to tell apart, so it stays short
assert.strictEqual(source([tracker(BAG, 'School bag', false, 1)]), 'Source: Tile');
// The Home Assistant app beside another tracker
assert.strictEqual(source([tracker(KEYS, "Sam's phone", true, 1), tracker(BAG, 'Old phone', false, 9)], { platform: 'mobile_app' }), 'Source: Home Assistant app \u00b7 Sam&#39;s phone');
// No name, or a name that only repeats the brand
assert.strictEqual(source([tracker(KEYS, undefined, true, 1), tracker(BAG, 'School bag', false, 9)]), 'Source: Tile');
assert.strictEqual(source([tracker(KEYS, 'Tile', true, 1), tracker(BAG, 'School bag', false, 9)]), 'Source: Tile');
// A name with markup in it
assert(source([tracker(KEYS, '<img src=x>', true, 1), tracker(BAG, 'School bag', false, 9)]).includes('&lt;img'));
// Added in Clan Radar: the Phones list says where their location comes from, not this line
assert.strictEqual(source([tracker(KEYS, 'House keys', true, 1), tracker(BAG, 'School bag', false, 9)], { members: [{ id: 'sam', person: SAM, source: BAG }] }), undefined);

// A phone whose tracker is called the same as its device: Home Assistant puts the two together, so the name comes twice
const PHONE = "Sam's Pixel 9 Pro", twice = `${PHONE} ${PHONE}`;
const app = (device) => ({ platform: 'mobile_app', devices: device ? { ['dev_' + KEYS]: device } : {} });
const phone = (name, options) => source([tracker(KEYS, name, true, 1), tracker(BAG, 'School bag', false, 9)], options);
const once = (name) => 'Source: Home Assistant app \u00b7 ' + name.replace(/'/g, '&#39;');
assert.strictEqual(phone(twice, app({ name: PHONE })), once(PHONE));
assert.strictEqual(phone(twice, app({ name: 'SM-1234', name_by_user: PHONE })), once(PHONE));
// Typed with another apostrophe, or in lower case, and with a word after it
assert.strictEqual(phone(`${PHONE} Sam\u2019s pixel 9 pro`, app({ name: PHONE })), once('Sam\u2019s pixel 9 pro'));
assert.strictEqual(phone(`${twice} location`, app({ name: PHONE })), once(`${PHONE} location`));
// The page doesn't know the device: a name of two words or more that comes twice is still shown once
assert.strictEqual(phone(twice, app()), once(PHONE));
// Names that are meant to be that way stay as they are
for (const [name, device] of [['Boo Boo', 'Boo Boo'], ['Boo Boo'], ['Sam', 'Sam'], ['Samsung', 'Sam'], ['Sam Samsung', 'Sam'], ['Sam phone', 'Sam'], ['Phone 9 9', 'Phone 9'], ['Old phone', 'Tablet']])
  assert.strictEqual(phone(name, app(device && { name: device })), once(name));
assert.strictEqual(phone('Keys Keys', app({ name: 'Keys' })), once('Keys'));
// A tracker that is called after its brand doesn't repeat the brand either
assert.strictEqual(source([tracker(KEYS, 'Tile Tile', true, 1), tracker(BAG, 'School bag', false, 9)], { devices: { ['dev_' + KEYS]: { name: 'Tile' } } }), 'Source: Tile');

// Every other place that names a tracker: how to find someone, Location source, Add a tag or tracker, and your own phones
const card = setup([tracker(KEYS, twice, true, 1), tracker(BAG, 'School bag', false, 9)], app({ name: PHONE }));
const shown = (html) => html.replace(/&#39;/g, "'");
const places = {
  picker: card._srcPickerHtml({ person: SAM, name: 'Sam' }),
  source: (card._form = { name: 'Sam', current: BAG, list: [{ id: KEYS, kind: 'app', name: twice, ready: true }] }, card._sourceFormHtml()),
  thing: (card._raw.states[SAM].attributes.device_trackers = [], card._form = {}, card._thingFormHtml()),
};
for (const [place, html] of Object.entries(places)) {
  assert(shown(html).includes(PHONE), `${place} names the phone`);
  assert(!shown(html).includes(twice), `${place} names it once`);
}
Object.assign(card._raw.states[SAM].attributes, { user_id: 'u', device_trackers: [KEYS] });
card._hass.services = { notify: { mobile_app_sam_keys: {} } };
assert.strictEqual(card._myPhones()[0].name, PHONE);
