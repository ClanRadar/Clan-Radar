"""More updates at home: picked Android phones lying at home are asked for a new reading. Off unless an admin turns it on.

A parked Android phone says hello every 15 minutes (a "ping"): its last location again, old time and all, with a new
battery level. That hello carries the question back, so no setting on any phone is ever changed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from custom_components.clan_radar import home_updates, hub
from custom_components.clan_radar.const import MODE_MOVE, MODE_SIGNIFICANT

from .test_sources import _setup

FRONTEND = Path(__file__).parents[1] / "custom_components/clan_radar/frontend"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
ANDROID, IPHONE = "Owntracks-Android/gms/420504003", "OwnTracks/18.4 CFNetwork/1410 Darwin/22.6"
HOME = {"latitude": 41.0, "longitude": -102.0, "radius": 100, "friendly_name": "Home"}
NORTH = 1 / 111_195  # one meter, in degrees
MIN = 60


class _Req:
    def __init__(self, body, ua):
        self._body, self.headers = body, {"User-Agent": ua}

    async def json(self):
        return self._body


class Phone:
    def __init__(self, hass, fl, mid, clock, ua=ANDROID):
        self.hass, self.fl, self.mid, self.clock, self.ua = hass, fl, mid, clock, ua
        self.sent = None  # the last location it published: what its next hellos repeat

    async def post(self, **msg):
        """Sends this, and gives back the commands in the answer."""
        body = {"_type": "location", "batt": 80, "bs": 1, "acc": 12, **msg}
        r = await self.fl._handle_location_hook(self.hass, self.fl.members[self.mid]["webhook_id"], _Req(body, self.ua))
        await self.hass.async_block_till_done()
        return [c.get("action") for c in json.loads(r.text) if c.get("_type") == "cmd"]

    async def at(self, north=0, trig="u", **msg):
        """A new reading, this many meters north of the middle of Home."""
        self.sent = {"lat": 41.0 + north * NORTH, "lon": -102.0, "tst": int(self.clock.now), "t": trig, **msg}
        return await self.post(**self.sent)

    async def hello(self, **msg):
        return "reportLocation" in await self.post(**{**self.sent, "t": "p", "created_at": int(self.clock.now), **msg})

    @property
    def last(self):
        return self.fl.last[self.mid]


class Clock:
    def __init__(self, freezer):
        self.freezer, self.now = freezer, time.time()

    def later(self, minutes):
        self.now += minutes * MIN
        self.freezer.move_to(datetime.fromtimestamp(self.now, timezone.utc))


@pytest.fixture
async def home(hass, monkeypatch, freezer):
    fl = await _setup(hass)

    async def no_lookup(*_a, **_k):
        return None

    monkeypatch.setattr(fl, "_drive_home", no_lookup)  # nothing here may go online
    hass.states.async_set("zone.home", "0", HOME)
    clock = Clock(freezer)

    async def add(name, ua=ANDROID):
        await hass.async_add_executor_job(fl.db.delete_member, name.lower())  # the tests share one points file
        m = await fl.async_add_member(name)
        p = Phone(hass, fl, m["id"], clock, ua)
        await p.at()
        return p

    fl.add_phone, fl.now = add, clock
    return fl


async def _count(fl, mid):
    return len(await fl.hass.async_add_executor_job(fl.db.track, mid, 0, 4_000_000_000))


# ---------- the rules on their own ----------

def test_what_was_saved():
    assert home_updates.clean(None) is None
    assert home_updates.clean({}) == {"minutes": 30, "members": []}
    assert home_updates.clean({"minutes": 7, "members": ["b", "a", "a", 3]}) == {"minutes": 30, "members": ["a", "b"]}
    assert home_updates.clean({"minutes": 15, "members": "all"}) == {"minutes": 15, "members": []}


def test_who_can_be_picked():
    ok = {"platform": "android", "connected": True}
    assert home_updates.why_not(ok, True) is None
    assert home_updates.why_not(ok, False) == "source"
    assert home_updates.why_not({**ok, "platform": "ios"}, True) == "iphone"
    assert home_updates.why_not({"platform": None, "connected": False}, True) == "waiting"


def test_how_often():
    assert not home_updates.due(15, 1000, 1000 - 11 * MIN, None)
    assert home_updates.due(15, 1000, 1000 - 12 * MIN, None)
    assert not home_updates.due(30, 10_000, 10_000 - 20 * MIN, None)
    assert not home_updates.due(30, 10_000, 0, 10_000 - 15 * MIN)  # asked, but no answer yet
    assert home_updates.due(30, 10_000, 0, 10_000 - 30 * MIN)


def test_a_reading_indoors():
    assert home_updates.fits_home({"acc": 400}, 90, 100) == "home"
    assert home_updates.fits_home({"acc": 20}, 130, 100) == "rough"   # the edge of the yard
    assert home_updates.fits_home({"acc": 900}, 700, 100) == "rough"  # down the street, says a phone that isn't sure
    assert home_updates.fits_home({"acc": None}, 700, 100) == "rough"
    assert home_updates.fits_home({"acc": 10}, 700, 100) == "away"


# ---------- the parked phone's hello ----------

async def test_a_parked_phones_battery_level_is_kept(home):
    """Its hello repeats the old location with the old time, so it was dropped, new battery level and all."""
    pop = await home.add_phone("Pop")
    tst = pop.last["tst"]
    home.now.later(15)
    assert await pop.hello(batt=64, bs=2) is False
    assert home.battery("pop") == (64, True)
    assert pop.last["tst"] == tst and await _count(home, "pop") == 1  # still the same reading: "last seen" stays honest
    home.now.later(15)
    await pop.hello(batt=66, bs=1)
    assert home.battery("pop") == (66, False)


async def test_an_old_hello_doesnt_win(home):
    pop = await home.add_phone("Pop")
    home.now.later(60)
    await pop.hello(batt=50)
    await pop.hello(batt=90, created_at=int(home.now.now) - 30 * MIN)  # held back on the phone
    assert home.battery("pop")[0] == 50
    for odd in ("soon", -5, 1e15, True, None):
        await pop.hello(batt=50, created_at=odd)
    assert home.battery("pop")[0] == 50


# ---------- asking ----------

async def test_off_means_nobody_is_asked(home):
    pop = await home.add_phone("Pop")
    assert home.home_updates is None
    for _ in range(8):
        home.now.later(15)
        assert await pop.hello() is False


@pytest.mark.parametrize(("minutes", "asked"), [(15, [True] * 4), (30, [False, True, False, True])])
async def test_only_the_picked_phone_is_asked(home, minutes, asked):
    pop, nana = await home.add_phone("Pop"), await home.add_phone("Nana")
    await home.async_set_home_updates(True, minutes, ["pop"])
    got = []
    for _ in range(4):
        home.now.later(15)
        assert await nana.hello() is False
        got.append(await pop.hello())
        if got[-1]:
            await pop.at(3, "r")
    assert got == asked
    assert home.members["pop"]["mode"] == MODE_SIGNIFICANT  # battery saver, as before


async def test_off_or_unticked_works_at_once(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.now.later(15)
    assert await pop.hello() is True
    await home.async_set_home_updates(True, None, [])
    assert home.home_updates == {"minutes": 15, "members": []}
    home.now.later(15)
    assert await pop.hello() is False
    await home.async_set_home_updates(True, None, ["pop"])
    assert await pop.hello() is True
    await home.async_set_home_updates(False)
    assert "home_updates" not in home.data and home.home_updates is None
    home.now.later(60)
    assert await pop.hello() is False


async def test_away_from_home_and_back(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.now.later(20)
    assert "reportLocation" not in await pop.at(5000)
    home.now.later(15)
    assert await pop.hello() is False  # parked at work
    home.now.later(60)
    await pop.at(0)
    home.now.later(15)
    assert await pop.hello() is True


async def test_someone_being_watched_live_isnt_asked(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.members["pop"]["mode"] = MODE_MOVE
    # Being watched live is watch_until as well as the mode (watch() itself would queue a reportLocation,
    # which hello() couldn't tell apart from the ask). Without it a hub tick can end the "drive" mid-test.
    home.watch_until["pop"] = time.time() + 30 * MIN
    home.now.later(15)
    assert await pop.hello() is False


async def test_their_own_home_counts(home, hass):
    hass.states.async_set("zone.cabin", "0", {**HOME, "latitude": 41.2, "friendly_name": "Cabin"})
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.home_of = lambda _mid: "zone.cabin"
    home.now.later(15)
    assert await pop.hello() is False  # the family's Home isn't theirs
    await pop.at(0.2 / NORTH)
    home.now.later(15)
    assert await pop.hello() is True
    hass.states.async_remove("zone.cabin")  # the place was deleted: no error, no question
    home.now.later(15)
    assert await pop.hello() is False


async def test_an_iphone_or_another_tracker_is_never_asked(home):
    pop, jo = await home.add_phone("Pop"), await home.add_phone("Jo", IPHONE)
    await home.async_set_home_updates(True, 15, ["pop", "jo"])  # picked before they changed phones, say
    home.is_owntracks = lambda m: m["id"] != "pop"
    home.now.later(60)
    assert await jo.hello() is False and await pop.hello() is False


# ---------- what the phone answers ----------

async def test_a_false_speed_indoors_is_no_drive(home, monkeypatch):
    seen = []
    monkeypatch.setattr(home, "_check_driving", lambda mid, p: seen.append(p["vel"]))
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    seen.clear()
    home.now.later(15)
    assert await pop.hello()
    await pop.at(8, "r", vel=105, batt=71)
    assert seen == [0.0] and pop.last["vel"] == 0 and home.battery("pop")[0] == 71
    assert home.members["pop"]["mode"] == MODE_SIGNIFICANT


async def test_a_rough_answer_moves_nobody(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    before = dict(pop.last)
    home.now.later(15)
    assert await pop.hello()
    await pop.at(700, "r", acc=900, vel=60, batt=70, bs=2)  # answered within the same second
    assert (pop.last["lat"], pop.last["tst"]) == (before["lat"], before["tst"]) and await _count(home, "pop") == 1
    assert home.battery("pop") == (70, True)
    home._home_asked.clear()  # Home Assistant restarted
    home.now.later(1)
    await pop.hello(acc=900, batt=69)  # the phone now repeats that rough answer
    assert pop.last["lat"] == before["lat"] and await _count(home, "pop") == 1
    assert home.battery("pop")[0] == 69


async def test_a_sure_answer_elsewhere_counts(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.now.later(15)
    assert await pop.hello()
    await pop.at(700, "r", acc=10)
    assert abs(pop.last["lat"] - (41 + 700 * NORTH)) < 1e-9
    home.now.later(15)
    assert await pop.hello() is False


async def test_other_readings_keep_their_speed(home):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    home.now.later(15)
    assert await pop.hello()
    home.now.later(1)
    await pop.at(300, "u", vel=50)  # they're driving off
    assert pop.last["vel"] == 50


async def test_someone_removed_is_off_the_list(home):
    await home.add_phone("Pop")
    await home.add_phone("Nana")
    await home.async_set_home_updates(True, 15, ["pop", "nana"])
    await home.async_remove_member("pop")
    assert home.home_updates == {"minutes": 15, "members": ["nana"]}


async def test_it_survives_a_restart(home, hass):
    pop = await home.add_phone("Pop")
    await home.async_set_home_updates(True, 15, ["pop"])
    assert await hass.config_entries.async_reload(home.entry.entry_id)
    await hass.async_block_till_done()
    fl = hass.data["clan_radar"]
    assert fl is not home and fl.home_updates == {"minutes": 15, "members": ["pop"]}
    pop.fl = fl
    home.now.later(15)
    assert await pop.hello() is True


# ---------- who may change it ----------

async def test_admins_only(home, hass, hass_ws_client, hass_read_only_access_token):
    await home.add_phone("Pop")
    kid, admin = await hass_ws_client(hass, hass_read_only_access_token), await hass_ws_client(hass)

    async def call(ws, **msg):
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    for want in ({"on": True}, {"on": True, "members": ["pop"]}, {"on": False}, {"members": []}):
        r = await call(kid, type="clan_radar/home_updates/set", **want)
        assert r["success"] is False and r["error"]["code"] == "unauthorized"
    assert home.home_updates is None
    assert (await call(kid, type="clan_radar/members"))["result"]["home_updates"] is None
    assert (await call(admin, type="clan_radar/members"))["result"]["home_updates"] == {
        "on": False, "minutes": 30,
        "people": [{"id": "pop", "name": "Pop", "picked": False, "why_not": None, "source_kind": "owntracks"}]}


async def test_what_an_admin_can_set(home, hass, hass_ws_client):
    await home.add_phone("Pop")
    await home.add_phone("Jo", IPHONE)
    await home.async_add_member("Nana")
    ws = await hass_ws_client(hass)

    async def put(**msg):
        await ws.send_json_auto_id({"type": "clan_radar/home_updates/set", **msg})
        return await ws.receive_json()

    r = await put(on=True)
    assert r["result"]["on"] is True and not any(p["picked"] for p in r["result"]["people"])  # on, for nobody yet
    assert {p["id"]: p["why_not"] for p in r["result"]["people"]} == {"pop": None, "jo": "iphone", "nana": "waiting"}
    assert (await put(members=["pop"], minutes=15))["success"]
    for wrong, code in ((["jo"], "not_possible"), (["nana"], "not_possible"), (["stranger"], "not_found")):
        r = await put(members=["pop", *wrong])
        assert r["success"] is False and r["error"]["code"] == code
    assert (await put(minutes=5))["success"] is False
    assert home.home_updates == {"minutes": 15, "members": ["pop"]}
    # They got an iPhone since: the others can still be changed, and they can still be unticked.
    home.members["pop"]["platform"] = "ios"
    assert (await put(members=["pop"], minutes=30))["success"]
    assert (await put(members=[]))["success"] and home.home_updates == {"minutes": 30, "members": []}
    assert (await put(on=False))["result"]["on"] is False
    # Someone else turned it off while this admin's page still showed it on.
    assert (await put(members=["pop"]))["error"]["code"] == "off" and home.home_updates is None


# ---------- the card ----------

def _card():
    return (FRONTEND / "clan-radar.js").read_text(encoding="utf-8")


def _run(body, portal=False):
    """Runs the card's own code for this setting, with a stand-in for the page and for Home Assistant."""
    src = _card()
    code = src[src.index("    _homeUpdHtml() {") : src.index("    // The family's speeding speed, in this login's units.")]
    js = "const WEB_PORTAL = " + json.dumps(portal) + ";" + """
const tr = (s, v = {}) => s.replace(/\\{(\\w+)\\}/g, (_, k) => v[k]);
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const errText = (e) => e.message;
const SRC = { google: 'Google Maps', other: 'Other tracker' };
const keys = new Set();
const el = () => ({ on: {}, addEventListener(t, f) { this.on[t] = f; }, focus() {}, remove() { this.gone = true; },
  attachShadow() { this.kids = {}; return { set innerHTML(v) { page.dialog = v; }, querySelector: (q) => (this.kids[q] ||= el()) }; } });
const page = { dialog: '' };
globalThis.document = { createElement: el, body: { appendChild(h) { page.host = h; } },
  addEventListener: (_t, f) => keys.add(f), removeEventListener: (_t, f) => keys.delete(f) };
const calls = [];
class Card {
  constructor() { this.admin = true; this._homeUpd = { on: false, minutes: 30, people: PEOPLE }; this._hass = { callWS: async (m) => { calls.push(m); if (this.fail) throw new Error('no'); return { on: m.on !== false, minutes: 30, people: PEOPLE }; } }; }
  _isAdmin() { return this.admin; }
  _update() { this.drawn = (this.drawn || 0) + 1; }
  _srcName(_t, kind) { return SRC[kind] || SRC.other; }
""" + code + """
}
const PEOPLE = [{ id: 'pop', name: 'Pop', picked: false, why_not: null, source_kind: 'owntracks' },
  { id: 'jo', name: 'J<o', picked: false, why_not: 'iphone', source_kind: 'owntracks' },
  { id: 'nana', name: 'Nana', picked: true, why_not: 'source', source_kind: 'google' }];
const box = (what, checked, id) => ({ checked, dataset: { homeupd: what, id } });
const later = () => new Promise((r) => setTimeout(r, 0));
const c = new Card();
(async () => {""" + body + """})().then((r) => console.log(JSON.stringify(r)));"""
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, timeout=30).stdout)


@needs_node
def test_ticking_it_asks_first():
    r = _run("""
      const out = [];
      for (const how of ['.no', 'escape', 'outside', '.ok']) {
        const t = box('on', true);
        c._homeUpdChange(t);
        const asked = calls.length;
        if (how === 'escape') [...keys][0]({ key: 'Escape' });
        else if (how === 'outside') page.host.kids['.bg'].on.click({ target: { className: 'bg' } });
        else page.host.kids[how].on.click();
        await later();
        out.push([how, t.checked, asked, calls.length, page.host.gone, keys.size, c._homeUpdHost]);
      }
      return { out, calls, dialog: page.dialog };""")
    assert r["out"] == [[".no", False, 0, 0, True, 0, None], ["escape", False, 0, 0, True, 0, None],
                        ["outside", False, 0, 0, True, 0, None], [".ok", False, 0, 1, True, 0, None]]
    assert r["calls"] == [{"type": "clan_radar/home_updates/set", "on": True}]  # on, and nobody picked for them
    for text in ("It uses more battery on the phones you pick.", "Unrestricted", "iPhones have their own option below it", ">OK<", ">Cancel<"):
        assert text in r["dialog"]


@needs_node
def test_the_picker():
    r = _run("""
      const off = c._homeUpdHtml();
      c._homeUpd = { on: true, minutes: 15, people: PEOPLE };
      const on = c._homeUpdHtml();
      c._homeUpdChange(box('who', true, 'pop')); c._homeUpdChange(box('who', false, 'nana'));  // the second waits its turn
      const busy = c._homeUpdHtml();
      await later();
      c._homeUpdChange({ value: '15', dataset: { homeupd: 'minutes' } }); await later();
      c._homeUpdChange(box('on', false)); await later();
      return { off, on, busy, calls: calls.map(({ type, ...x }) => x), msg: c._homeUpdMsg, stuck: c._homeUpdPending };""")
    assert 'data-homeupd="who"' not in r["off"] and "checked" not in r["off"]
    row = {i: re.search(rf'<input[^>]*data-id="{i}"[^>]*>', r["on"])[0] for i in ("pop", "jo", "nana")}
    assert "disabled" not in row["pop"] and "disabled" in row["jo"]
    assert "checked" in row["nana"] and "disabled" not in row["nana"]  # can't be picked any more, but can be unticked
    assert "J&lt;o" in r["on"] and "J<o" not in r["on"]
    assert "Located by Google Maps." in r["on"] and '<option value="15" selected>' in r["on"]
    assert r["busy"].count("disabled") == 5  # the switch, how often and all three people
    assert r["calls"] == [{"members": ["nana", "pop"]}, {"minutes": 15}, {"on": False}]
    assert r["msg"] is None and r["stuck"] is False


@needs_node
def test_a_failed_save_says_so_and_others_dont_see_it():
    r = _run("""
      c._homeUpd = { on: true, minutes: 15, people: PEOPLE };
      c.fail = true; c._homeUpdChange(box('on', false)); await later();
      const failed = c._homeUpdHtml(), still = c._homeUpd.on;
      c.admin = false;
      const kid = c._homeUpdHtml(); await c._homeUpdSet({ on: false });
      c.admin = true; c._homeUpd = null;
      return { failed, still, kid, old: c._homeUpdHtml(), n: calls.length };""")
    assert "Couldn't save: no" in r["failed"] and r["still"] is True
    assert r["kid"] == "" and r["old"] == "" and r["n"] == 1
    assert _run("return [c._homeUpdHtml()];", portal=True) == [""]


def test_every_language_has_every_text():
    src = _card()
    code = src[src.index("    _homeUpdHtml() {") : src.index("    // The family's speeding speed, in this login's units.")]
    texts = [a or b for a, b in re.findall(r"""tr\((?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""", code)]
    assert len(texts) > 20
    for f in (FRONTEND / "i18n").glob("*.json"):
        have = json.loads(f.read_text(encoding="utf-8"))
        for text in texts:
            if text != "OK":  # the same everywhere
                assert have.get(text, "").strip(), (f.stem, text)
                assert sorted(re.findall(r"\{\w+\}|</?b>", have[text])) == sorted(re.findall(r"\{\w+\}|</?b>", text)), (f.stem, text)


def test_the_time_in_a_hello():
    assert hub._stamp(1_800_000_000) == 1_800_000_000 and hub._stamp(12.9) == 12
    for odd in (None, "12", -1, 0, 1e12, float("nan"), float("inf")):
        assert hub._stamp(odd) is None
