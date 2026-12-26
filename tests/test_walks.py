"""Walks and bike rides on an iPhone (#194): picked iPhones go live once they're on their way. Off unless an admin turns it on.

In battery saver an iPhone says something about every few hundred meters. These phones do the same: they only know the
settings that came back with their last report.
"""

from __future__ import annotations

import json
import re

import pytest

from custom_components.clan_radar import hub, walks
from custom_components.clan_radar.const import MODE_MOVE, MODE_SIGNIFICANT

from . import test_home_updates as at_home
from .test_home_updates import ANDROID, HOME, IPHONE, NORTH, Phone, _Req, home, needs_node  # noqa: F401

SAVER, WALK, CAR = "saver", "walk", "car"
FRIEND = 4000  # meters north of Home: a house nobody saved


class Walker(Phone):
    """A phone whose post() gives back which settings came with the answer, if any."""

    async def post(self, **msg):
        body = {"_type": "location", "batt": 80, "acc": 12, "lon": -82.0, "created_at": int(self.clock.now), **msg}
        r = await self.fl._handle_location_hook(self.hass, self.fl.members[self.mid]["webhook_id"], _Req(body, self.ua))
        await self.hass.async_block_till_done()
        cfg = [c["configuration"] for c in json.loads(r.text) if c.get("action") == "setConfiguration"]
        if not cfg:
            return None
        return SAVER if cfg[-1]["monitoring"] == MODE_SIGNIFICANT else WALK if cfg[-1]["locatorInterval"] == 30 else CAR

    async def leaves(self, north, **msg):
        """It says that it left a saved place."""
        return await self.post(**{"_type": "transition", "event": "leave", "desc": "Home", "t": "c",
                                  "lat": 41.0 + north * NORTH, "tst": int(self.clock.now), **msg})

    async def walks(self, start, meters, mph=3, every=0.5, **msg):
        """On their way at this pace, in live mode. Gives back every setting that came along."""
        got, step = [], mph * 0.44704 * every * 60
        for i in range(1, int(meters / step) + 1):
            self.clock.later(every)
            got.append(await self.at(start + i * step, "t", vel=round(mph * 1.609), **msg))
        self.north = start + int(meters / step) * step
        return [x for x in got if x]

    async def stays(self, north, minutes, every=0.5, **msg):
        got = []
        for _ in range(int(minutes / every)):
            self.clock.later(every)
            got.append(await self.at(north, "t", vel=0, **msg))
        return [x for x in got if x]

    @property
    def live(self):
        m = self.fl.members[self.mid]
        return (CAR, WALK)[bool(m.get("on_foot"))] if m["mode"] == MODE_MOVE else SAVER


@pytest.fixture
async def family(home, hass):  # noqa: F811
    async def add(name, ua=IPHONE, picked=True):
        p = await home.add_phone(name, ua)
        w = Walker(hass, home, p.mid, home.now, ua)
        if picked:
            await home.async_set_walks(True, [*(home.walks or {"members": []})["members"], p.mid])
        return w

    home.add_walker = add
    return home


async def _at_a_friends(family, jo):
    family.now.later(60)
    await jo.at(FRIEND)
    family.now.later(60)
    await jo.at(FRIEND + 5)


# ---------- the rules on their own ----------

def _p(north, tst, acc=12, trig="u"):
    return {"tst": tst, "lat": 41.0 + north * NORTH, "lon": -82.0, "acc": acc, "trig": trig}


def test_what_was_saved():
    assert walks.clean(None) is None and walks.clean([]) is None
    assert walks.clean({}) == {"members": []}
    assert walks.clean({"members": ["b", "a", "a", 3, None]}) == {"members": ["a", "b"]}
    assert walks.clean({"members": "all"}) == {"members": []}


def test_who_can_be_picked():
    ok = {"platform": "ios", "connected": True}
    assert walks.why_not(ok, True) is None
    assert walks.why_not(ok, False) == "source"
    assert walks.why_not({**ok, "platform": "android"}, True) == "android"
    assert walks.why_not({**ok, "platform": None}, True) == "waiting"
    assert walks.why_not({"platform": None, "connected": False}, True) == "waiting"


def test_setting_off():
    def off(before, p):
        return walks.setting_off(before, p, hub._meters)

    assert off(_p(0, 0), _p(120, 300)) and not off(_p(0, 0), _p(105, 300))  # 12 m of it could be the phone's own doubt
    assert not off(_p(0, 0), _p(200, 300, acc=150)) and not off(_p(0, 0, acc=None), _p(150, 300))
    assert off(_p(0, 0), _p(90, 300, trig="C")) and not off(_p(0, 0), _p(90, 300))
    assert not off(_p(0, 0), _p(5000, 21 * 60)) and off(_p(0, 0), _p(5000, 21 * 60, trig="C"))
    assert not off(_p(0, 300), _p(500, 300)) and not off(_p(0, 300), _p(500, 200))


def test_having_stopped():
    def stopped(pts):
        return walks.stopped(pts, hub._meters, 180)

    assert not stopped([])
    assert not stopped([_p(0, 0), _p(5, 170)]) and stopped([_p(0, 0), _p(5, 180)])
    assert not stopped([_p(80 * i, 60 * i) for i in range(5)])                      # a walk
    assert stopped([_p(0, 0), _p(140, 60, acc=80), _p(10, 200)])                   # indoors, not sure where
    assert not walks.settled([], lambda _q: True, hub._meters)
    assert not walks.settled([_p(0, 0), _p(5, 60)], lambda _q: False, hub._meters)
    assert not walks.settled([_p(0, 0), _p(60, 60)], lambda _q: True, hub._meters)  # crossing the yard
    assert walks.settled([_p(0, 0), _p(5, 60)], lambda _q: True, hub._meters)


def test_the_mode_a_phone_says_its_in():
    assert walks.phone_mode({"m": 1}) == 1 and walks.phone_mode({"m": 2}) == 2
    for odd in (0, -1, 3, True, "2", None, [2], 1.5):
        assert walks.phone_mode({"m": odd}) is None
    assert walks.phone_mode({}) is None


# ---------- off, or not picked ----------

@pytest.mark.parametrize("on", [None, False, True])
async def test_someone_not_picked_keeps_what_they_had(family, on):
    jo = await family.add_walker("Jo", picked=False)
    if on is not None:
        await family.async_set_walks(on, [] if on else None)
    await _at_a_friends(family, jo)
    for i in range(1, 6):
        family.now.later(5)
        assert await jo.at(FRIEND + 400 * i, "C", vel=5) is None
    assert jo.live == SAVER
    await jo.at(0)
    family.now.later(30)
    assert await jo.leaves(200) == CAR  # leaving a saved place, as always


async def test_off_leaves_nothing_behind(family):
    jo = await family.add_walker("Jo")
    assert family.walks == {"members": ["jo"]}
    await family.async_set_walks(False)
    assert "walks" not in family.data and family.walks is None
    assert "on_foot" not in family.members[jo.mid]


# ---------- on their way ----------

async def test_a_walk_from_a_place_nobody_saved(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 400, "u", vel=5) == WALK
    assert await jo.walks(FRIEND + 400, 1200) == [] and jo.live == WALK  # nothing more is sent on the way
    got = await jo.stays(jo.north, 5)
    assert got == [SAVER] and jo.live == SAVER


async def test_leaving_its_little_circle_is_enough_sooner(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 95, "u") is None
    await jo.at(FRIEND + 5)
    family.now.later(5)
    assert await jo.at(FRIEND + 95, "C") == WALK


async def test_a_bike_ride_and_a_car(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 1200, "u", vel=16) == WALK
    assert await jo.walks(FRIEND + 1200, 4000, mph=11) == [] and jo.live == WALK
    family.now.later(0.5)
    assert await jo.at(jo.north + 400, "t", vel=60) == CAR  # from here on it's a drive like any other
    assert jo.live == CAR and "on_foot" not in family.members["jo"]


async def test_waiting_for_a_light_isnt_the_end(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    await jo.at(FRIEND + 400)
    await jo.walks(FRIEND + 400, 500)
    assert await jo.stays(jo.north, 2) == [] and jo.live == WALK
    assert await jo.walks(jo.north, 500) == [] and jo.live == WALK


async def test_walking_home(family):
    jo = await family.add_walker("Jo")
    family.now.later(60)
    await jo.at(1200)
    family.now.later(5)
    assert await jo.at(800) == WALK
    for north in range(760, 0, -40):
        family.now.later(0.5)
        assert await jo.at(north, "t", vel=5) is None
    got = await jo.stays(0, 1.5)
    assert got == [SAVER]


# ---------- leaving a saved place ----------

async def test_leaving_home_on_foot(family):
    jo = await family.add_walker("Jo")
    family.now.later(60)
    assert await jo.leaves(130) == WALK
    assert await jo.walks(130, 800) == [] and jo.live == WALK


async def test_leaving_with_the_phones_old_position(family):
    """iOS wakes the app because it left, and the app puts its last stored position on that report, old time and all."""
    jo, max_ = await family.add_walker("Jo"), await family.add_walker("Max", picked=False)
    old = int(family.now.now)
    family.now.later(60)
    assert await jo.leaves(3, tst=old) == WALK
    assert await max_.leaves(3, tst=old) is None  # not picked: as before
    await family.async_set_walks(True, ["max"])
    assert await max_.leaves(4, tst=old - 1, created_at=int(family.now.now) - 3600) is None  # it really is an old report


async def test_one_wrong_reading_at_home_turns_nothing_on(family):
    jo = await family.add_walker("Jo")
    for north, trig in ((300, "C"), (4, "u"), (260, "u"), (120, "C"), (0, "u"), (900, "C"), (10, "u")):
        family.now.later(7)
        assert await jo.at(north, trig, acc=35) is None
    assert jo.live == SAVER


async def test_two_reports_outside_are_enough(family):
    jo = await family.add_walker("Jo")
    family.now.later(30)
    assert await jo.at(300, "C") is None
    family.now.later(4)
    assert await jo.at(650, "C") == WALK


async def test_a_town_is_somewhere_to_walk_in(family, hass):
    hass.states.async_set("zone.town", "0", {**HOME, "latitude": 41.0 + FRIEND * NORTH, "radius": 3000, "friendly_name": "Town"})
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 400) == WALK
    assert await jo.walks(FRIEND + 400, 600) == [] and jo.live == WALK


async def test_old_reports_dont_turn_gps_on(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    then = int(family.now.now)
    family.now.later(60)
    for i in range(1, 4):  # no signal on the way: it all comes in an hour later
        assert await jo.at(FRIEND + 400 * i, "C", tst=then + 300 * i, created_at=then + 300 * i) is None
    assert jo.live == SAVER


# ---------- together with the rest ----------

async def test_someone_watching_while_they_walk(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    await jo.at(FRIEND + 400)
    family.watch("jo", 2)
    family.now.later(0.5)
    assert await jo.at(FRIEND + 440, vel=5) == CAR  # full pace while someone looks
    await jo.walks(FRIEND + 440, 250)
    await family.async_housekeeping()
    family.now.later(0.5)
    assert await jo.at(jo.north + 40, "t", vel=5) == WALK  # they stopped looking, the walk goes on
    family.watch("jo", 2)
    await jo.stays(jo.north + 40, 6)
    await family.async_housekeeping()
    assert jo.live == SAVER


async def test_unticked_or_off_on_the_way(family):
    jo = await family.add_walker("Jo")
    for off in ({"on": True, "members": []}, {"on": False}):
        await family.async_set_walks(True, ["jo"])
        await _at_a_friends(family, jo)
        family.now.later(5)
        assert await jo.at(FRIEND + 400) == WALK
        await family.async_set_walks(**off)
        assert jo.live == SAVER
        family.now.later(0.5)
        assert await jo.at(FRIEND + 440) == SAVER
        family.now.later(5)
        assert await jo.at(FRIEND + 900) is None


async def test_a_phone_that_missed_the_answer_is_told_again(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 400, m=1) == WALK
    for minutes, answer in ((0.5, None), (1, None), (1, WALK), (0.5, None), (1, None), (1, WALK)):
        family.now.later(minutes)
        jo.north = getattr(jo, "north", FRIEND + 400) + 120
        assert await jo.at(jo.north, "C", m=1) == answer, minutes
    family.now.later(5)
    assert await jo.at(jo.north + 400, m=2) is None  # it's live now
    # Back in battery saver, but the phone is still live: that would cost battery.
    await family.async_set_walks(True, ["jo"])
    family._set_mode("jo", MODE_SIGNIFICANT)
    await jo.at(0, m=2)
    family.now.later(3)
    assert await jo.at(1, m=2) == SAVER


async def test_odd_values_from_a_phone(family):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    for odd in ("soon", -5, 1e15, True, None, float("inf")):
        family.now.later(1)
        await jo.at(FRIEND + 5, m=odd, created_at=odd)
        await jo.leaves(FRIEND + 5, created_at=odd, tst=int(family.now.now) - 7200)
    assert jo.live == SAVER


async def test_an_android_or_another_tracker_never_changes(family):
    pop, jo = await family.add_walker("Pop", ANDROID, picked=False), await family.add_walker("Jo", picked=False)
    await family.async_set_walks(True, ["pop", "jo"])  # picked before they changed phones, say
    family.is_owntracks = lambda m: m["id"] != "jo"
    for w in (pop, jo):
        await _at_a_friends(family, w)
        family.now.later(5)
        await w.at(FRIEND + 400, "C")
        assert w.live == SAVER


async def test_a_new_phone_of_another_kind(family):
    """Whoever came from Android had to be removed and added again to be picked."""
    jo = await family.add_walker("Jo", ANDROID, picked=False)
    assert family.walks_info()["people"][0]["why_not"] == "android"
    jo.ua = IPHONE
    family.now.later(5)
    await jo.at(0)
    assert family.members["jo"]["platform"] == "android"  # the same phone as far as we know
    family.members["jo"]["connected"] = False  # what a new setup link does
    family.now.later(5)
    await jo.at(1)
    assert family.members["jo"]["platform"] == "ios" and family.walks_info()["people"][0]["why_not"] is None


async def test_someone_removed_is_off_the_list(family):
    await family.add_walker("Jo")
    await family.add_walker("Max")
    await family.async_remove_member("jo")
    assert family.walks == {"members": ["max"]}


async def test_a_restart_in_the_middle_of_a_walk(family, hass):
    jo = await family.add_walker("Jo")
    await _at_a_friends(family, jo)
    family.now.later(5)
    assert await jo.at(FRIEND + 400) == WALK
    assert await hass.config_entries.async_reload(family.entry.entry_id)
    await hass.async_block_till_done()
    jo.fl = fl = hass.data["clan_radar"]
    assert fl is not family and fl.walks == {"members": ["jo"]} and jo.live == WALK
    assert await jo.walks(FRIEND + 400, 800) == []
    assert await jo.stays(jo.north, 5) == [SAVER]


# ---------- who may change it ----------

async def test_admins_only(family, hass, hass_ws_client, hass_read_only_access_token):
    await family.add_walker("Jo", picked=False)
    kid, admin = await hass_ws_client(hass, hass_read_only_access_token), await hass_ws_client(hass)

    async def call(ws, **msg):
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    for want in ({"on": True}, {"on": True, "members": ["jo"]}, {"on": False}, {"members": []}):
        r = await call(kid, type="clan_radar/walks/set", **want)
        assert r["success"] is False and r["error"]["code"] == "unauthorized"
    assert family.walks is None
    assert (await call(kid, type="clan_radar/members"))["result"]["walks"] is None
    assert (await call(admin, type="clan_radar/members"))["result"]["walks"] == {
        "on": False, "people": [{"id": "jo", "name": "Jo", "picked": False, "why_not": None, "source_kind": "owntracks"}]}


async def test_what_an_admin_can_set(family, hass, hass_ws_client):
    await family.add_walker("Jo", picked=False)
    await family.add_walker("Pop", ANDROID, picked=False)
    await family.async_add_member("Nana")
    ws = await hass_ws_client(hass)

    async def put(**msg):
        await ws.send_json_auto_id({"type": "clan_radar/walks/set", **msg})
        return await ws.receive_json()

    r = await put(on=True)
    assert r["result"]["on"] is True and not any(p["picked"] for p in r["result"]["people"])  # on, for nobody yet
    assert {p["id"]: p["why_not"] for p in r["result"]["people"]} == {"jo": None, "pop": "android", "nana": "waiting"}
    assert (await put(members=["jo"]))["success"]
    for wrong, code in ((["pop"], "not_possible"), (["nana"], "not_possible"), (["stranger"], "not_found")):
        r = await put(members=["jo", *wrong])
        assert r["success"] is False and r["error"]["code"] == code
    assert family.walks == {"members": ["jo"]}
    family.members["jo"]["platform"] = "android"  # a new phone since: they can stay on the list, and be unticked
    assert (await put(members=["jo"]))["success"]
    assert (await put(members=[]))["success"] and family.walks == {"members": []}
    assert (await put(on=False))["result"]["on"] is False
    assert (await put(members=["jo"]))["error"]["code"] == "off" and family.walks is None


async def test_the_two_settings_dont_touch_each_other(family):
    await family.add_walker("Jo")
    await family.add_walker("Pop", ANDROID, picked=False)
    await family.async_set_home_updates(True, 15, ["pop"])
    assert family.walks == {"members": ["jo"]}
    await family.async_set_walks(False)
    assert family.home_updates == {"minutes": 15, "members": ["pop"]}


# ---------- the card ----------

WALK_PEOPLE = """const FOLKS = [{ id: 'jo', name: 'J<o', picked: false, why_not: null, source_kind: 'owntracks' },
  { id: 'pop', name: 'Pop', picked: false, why_not: 'android', source_kind: 'owntracks' },
  { id: 'nana', name: 'Nana', picked: true, why_not: 'source', source_kind: 'google' },
  { id: 'max', name: 'Max', picked: false, why_not: 'waiting', source_kind: 'owntracks' }];
const tick = (what, checked, id) => ({ checked, dataset: { walks: what, id } });
c._hass = { callWS: async (m) => { calls.push(m); if (c.fail) throw new Error('no'); return { on: m.on !== false, people: FOLKS }; } };
c._walks = { on: false, people: FOLKS };
"""


@needs_node
def test_the_card_asks_first():
    r = at_home._run(WALK_PEOPLE + """
      const out = [];
      for (const how of ['.no', 'escape', 'outside', '.ok']) {
        const t = tick('on', true);
        c._walksChange(t); c._walksChange(tick('on', true));  // a double tap opens it once
        const asked = calls.length;
        if (how === 'escape') [...keys][0]({ key: 'Escape' });
        else if (how === 'outside') page.host.kids['.bg'].on.click({ target: { className: 'bg' } });
        else page.host.kids[how].on.click();
        await later();
        out.push([how, t.checked, asked, calls.length, page.host.gone, keys.size, c._walksHost]);
      }
      return { out, calls, dialog: page.dialog, other: c._homeUpd.on };""")
    assert r["out"] == [[".no", False, 0, 0, True, 0, None], ["escape", False, 0, 0, True, 0, None],
                        ["outside", False, 0, 0, True, 0, None], [".ok", False, 0, 1, True, 0, None]]
    assert r["calls"] == [{"type": "clan_radar/walks/set", "on": True}] and r["other"] is False
    for text in ("It uses more battery while they're out moving.", "The first 3 to 8 minutes can be missing", ">OK<", ">Cancel<"):
        assert text in r["dialog"]


@needs_node
def test_the_cards_picker():
    r = at_home._run(WALK_PEOPLE + """
      const off = c._walksHtml();
      c._walks = { on: true, people: FOLKS };
      const on = c._walksHtml();
      c._walksChange(tick('who', true, 'jo')); c._walksChange(tick('who', false, 'nana'));  // the second waits its turn
      const busy = c._walksHtml(), home = c._homeUpdHtml();
      await later();
      c._walksChange(tick('on', false)); await later();
      c.fail = true; c._walks = { on: true, people: FOLKS }; c._walksChange(tick('on', false)); await later();
      const failed = c._walksHtml();
      c.admin = false; const kid = c._walksHtml(); await c._walksSet({ on: false });
      c.admin = true; c._walks = null;
      return { off, on, busy, home, failed, kid, old: c._walksHtml(), calls: calls.map(({ type, ...x }) => x), stuck: c._walksPending };""")
    assert 'data-walks="who"' not in r["off"] and "checked" not in r["off"]
    row = {i: re.search(rf'<input[^>]*data-id="{i}"[^>]*>', r["on"])[0] for i in ("jo", "pop", "nana", "max")}
    assert "disabled" not in row["jo"] and "disabled" in row["pop"] and "disabled" in row["max"]
    assert "checked" in row["nana"] and "disabled" not in row["nana"]  # can't be picked any more, but can be unticked
    assert "J&lt;o" in r["on"] and "J<o" not in r["on"]
    for text in ("Located by Google Maps.", "Android: not needed.", "Not connected yet"):
        assert text in r["on"]
    assert r["busy"].count("disabled") == 5 and "disabled" in r["busy"] and "disabled" not in r["home"]
    assert r["calls"] == [{"members": ["nana", "jo"]}, {"on": False}, {"on": False}]
    assert "Couldn't save: no" in r["failed"] and r["kid"] == "" and r["old"] == "" and r["stuck"] is False
    assert at_home._run(WALK_PEOPLE + "return [c._walksHtml()];", portal=True) == [""]


def test_the_page_draws_and_listens_to_it():
    src = at_home._card()
    assert src.count("${this._walksHtml()}") == 1 and "this._walks = r.walks || null;" in src
    assert "t.dataset.walks) {" in src
