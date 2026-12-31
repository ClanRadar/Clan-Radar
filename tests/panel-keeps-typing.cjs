// Run with node tests/panel-keeps-typing.cjs. The side panel is redrawn as a whole on every location update: what is
// typed or picked in it has to stay, and so does the tap that leaves a box. Everyone and every place is made up.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const file = process.env.CARD || path.join(__dirname, '../custom_components/clan_radar/frontend/clan-radar.js');
let src = fs.readFileSync(file, 'utf8');
const end = src.indexOf('  const defineCard = ');
assert.ok(end > 0);
src = src.slice(0, end) + '  globalThis.card = { Card: PeopleMapCard };\n' + src.slice(end);
const el = () => ({ style: {}, dataset: {}, appendChild() {}, querySelector: () => null });
const timers = new Set(), saved = [], win = {};
const g = {
  HTMLElement: class {}, customElements: { define() {}, get() {} }, TextEncoder, TextDecoder, URL, URLSearchParams, Intl, performance,
  document: { createElement: el, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], head: el(), body: el(), currentScript: null },
  navigator: { language: 'en' }, localStorage: { getItem: () => null, setItem: (...a) => saved.push(a) }, sessionStorage: { getItem: () => null, setItem: (...a) => saved.push(a) },
  location: { href: 'http://x/', search: '', pathname: '/', hash: '' }, console,
  setTimeout: (fn, ms) => { const t = { fn, ms: ms || 0 }; timers.add(t); return t; }, clearTimeout: (t) => timers.delete(t), setInterval: () => 0, clearInterval() {},
  addEventListener: (n, f) => { win[n] = f; }, removeEventListener: (n, f) => { if (win[n] === f) delete win[n]; },
  matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: () => Promise.reject(new Error('no network')),
};
g.window = g;
vm.runInContext(src, vm.createContext(g));
const { Card } = g.card;
// Let every timer up to this long go off.
const pass = (ms = 0) => { for (const t of [...timers].sort((a, b) => a.ms - b.ms)) if (t.ms <= ms && timers.delete(t)) t.fn(); };

// A panel with these boxes, made anew at every redraw like the real one.
function panel(boxes, name = 'clans') {
  const c = Object.create(Card.prototype);
  const root = { activeElement: null };
  let now = [];
  const make = () => boxes.map(([n, value = '', tag = 'INPUT', options]) => ({
    tagName: tag, name: n, value, type: tag === 'INPUT' ? 'text' : 'select-one', dataset: {}, options: (options || []).map((v) => ({ value: v })),
    focus() { root.activeElement = this; }, setSelectionRange() {}, blur() { root.activeElement = null; c._drawSoon && c._drawSoon(); }, matches: () => false, closest: () => null,
    addEventListener(e, f) { this['on' + e] = f; },
  }));
  const side = {
    contains: (x) => now.includes(x),
    querySelector: (s) => { const m = s.match(/^\[name="(.+)"\]$/); return (m && now.find((x) => x.name === m[1])) || null; },
    querySelectorAll: (s) => (s.includes('[name]') ? now : []),
  };
  root.querySelector = (s) => (s === '.side' ? side : null);
  Object.assign(c, { _config: {}, _root: root, _panel: name, _person: null, _form: null, _drafts: {}, _clans: [], _hass: {}, drawn: 0 });
  c._renderSideInner = () => { c.drawn++; now = make(); root.activeElement = null; };
  c._update = () => c._renderSide();
  c._flPoll = () => {};
  c.box = (n) => now.find((x) => x.name === n);
  c.type = (n, v) => { const t = c.box(n); t.focus(); t.value = v; c._formInput({ type: 'input', target: t }); };
  c.leave = () => { const t = root.activeElement; root.activeElement = null; if (t && t.onblur) t.onblur(); if (c._drawSoon) c._drawSoon(); pass(); };
  c._renderSide();
  return c;
}
const BOXES = [['clanname'], ['clanwho', 'demo', 'SELECT', ['', 'demo', 'other']], ['clanlink'], ['joinwho', 'demo', 'SELECT', ['demo', 'other']]];

/* What is typed and picked is still there after the box is left and after the next location updates. */
{
  const c = panel(BOXES);
  c.type('clanname', 'Cousins');
  c._renderSide();
  assert.equal(c.drawn, 1, 'the panel waits while a box is in use');
  c.leave();
  assert.equal(c.drawn, 2, 'and is drawn once it is left');
  assert.equal(c.box('clanname').value, 'Cousins');
  c.type('clanwho', '');  // "Start with nobody" is a choice too
  c.leave();
  c.type('clanlink', 'made-up-link');
  c.leave();
  for (let i = 0; i < 3; i++) c._renderSide();
  assert.equal(c.drawn, 5, 'location updates still show');
  assert.deepEqual(['clanname', 'clanwho', 'clanlink', 'joinwho'].map((n) => c.box(n).value), ['Cousins', '', 'made-up-link', 'demo']);
  assert.deepEqual(saved, [], 'an invite link is a secret: nothing is saved in the browser');
  // Another page, or another person: gone.
  c._person = 'person.demo';
  c._renderSide();
  c._person = null;
  c._renderSide();
  assert.equal(c.box('clanlink').value, '');
}

/* Someone picked who isn't a choice any more isn't picked. */
{
  const boxes = BOXES.map((b) => [...b]);
  const c = panel(boxes);
  c.type('joinwho', 'other');
  boxes[3][3] = ['demo'];
  c.leave();
  c._renderSide();
  assert.equal(c.box('joinwho').value, 'demo');
}

/* The tap that leaves a box: no redraw between finger down and up, or the button under it is gone. */
{
  const c = panel(BOXES), btn = {};
  c.type('clanname', 'Cousins');
  c._renderSide();
  c._holdTap(btn);
  c.leave();
  assert.equal(c.drawn, 1, 'no redraw during the tap');
  c._tapDone('click', btn);
  pass();
  assert.equal(c.drawn, 2);
  // A press that ends without a click, and one that turns into a scroll, let go too.
  c._holdTap(btn); c._renderSide();
  assert.equal(c.drawn, 2);
  win.pointerup({ type: 'pointerup' }); pass(700); pass();
  assert.equal(c.drawn, 3);
  c._holdTap(btn); c._renderSide();
  win.pointercancel({ type: 'pointercancel' }); pass();
  assert.equal(c.drawn, 4);
  assert.deepEqual(Object.keys(win).filter((n) => n.startsWith('pointer')), [], 'nothing left listening');
  // Another page doesn't wait.
  c._holdTap(btn); c._panel = 'settings'; c._renderSide();
  assert.equal(c.drawn, 5);
}

/* Create and Join (beta): emptied once it worked, kept after an error, and not mixed up with what was typed meanwhile. */
async function clans() {
  const c = panel(BOXES), act = (a) => c._clanAct(a, { dataset: {} });
  Object.assign(c, { _realAdmin: () => true, _setClans() {} });
  c.type('clanlink', 'made-up-link');
  c.leave();
  c._hass.callWS = () => Promise.reject(Object.assign(new Error('x'), { code: 'missing' }));
  await act('clan-join');
  assert.equal(c.box('clanlink').value, 'made-up-link', 'kept after an error');
  let sent;
  c._hass.callWS = (m) => { sent = m; return Promise.resolve({ clans: [], clan: 'c1' }); };
  await act('clan-join');
  assert.equal(sent.link, 'made-up-link');
  assert.equal(c.box('clanlink').value, '', 'empty once it worked');
  // The answer comes while the next box is being tapped: the used name still goes.
  c.type('clanname', 'Cousins');
  c.leave();
  let answer;
  c._hass.callWS = () => new Promise((r) => { answer = r; });
  const busy = act('clan-new');
  c._holdTap(c.box('clanlink'));
  c.box('clanlink').focus();
  answer({ clans: [], clan: 'c2' });
  await busy;
  c._tapDone('click', c.box('clanlink'));
  pass();
  assert.equal(c.box('clanname').value, '');
  assert.equal(c._root.activeElement, c.box('clanlink'), 'and the box in use stays in use');
}

(Card.prototype._clanAct ? clans() : Promise.resolve()).then(() => console.log('panel keeps typing: ok')).catch((e) => { console.error(e); process.exitCode = 1; });
