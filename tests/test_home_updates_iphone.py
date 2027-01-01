"""More updates at home for iPhones: asked through the Home Assistant app on the same phone, and only the picked ones.

Apple decides when a parked iPhone may answer, so an answer can be late or never come. Whatever it says, it can't start a
trip, a crash check or a leave alert, and OwnTracks stays the main source.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.clan_radar import home_updates
from custom_components.clan_radar.const import MODE_MOVE

from .test_home_updates import ANDROID, HOME, IPHONE, NORTH, Clock, Phone, _count, _run, needs_node
from .test_iphone_at_home import _no_lookup
from .test_sources import _setup

ASK = "request_location_update"


class Apple(Phone):
    """An iPhone with OwnTracks and, with app=True, the Home Assistant app."""

    async def install(self, name, user, os_name="iOS", model="iPhone15,2", key=None):
        slug, key = name.lower().replace(" ", "_"), key or name
        entry = MockConfigEntry(domain="mobile_app", title=name, data={
            "user_id": user.id, "device_name": name, "os_name": os_name, "model": model, "webhook_id": key})
        entry.add_to_hass(self.hass)
        dev = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("mobile_app", key)}, name=name)
        trk = er.async_get(self.hass).async_get_or_create(
            "device_tracker", "mobile_app", key, config_entry=entry, device_id=dev.id, suggested_object_id=slug).entity_id
        sent = []
        self.hass.services.async_register("notify", f"mobile_app_{slug}", lambda call: sent.append(call.data["message"]))
        return trk, sent

    def app_says(self, north=0, acc=12, batt=60, tracker=None, **attrs):
        """The Home Assistant app sends where it is, this many meters north of the middle of Home."""
        a = {"source_type": "gps", "latitude": 41.0 + north * NORTH, "longitude": -102.0, "gps_accuracy": acc, **attrs}
        if batt is not None:
            a["battery_level"] = batt
        self.hass.states.async_set(tracker or self.app, "home" if north <= 100 else "not_home", a, timestamp=self.clock.now)

    async def wait(self, minutes, step=1):
        """Time goes by, with Clan Radar's own round every minute. Gives how often the app was asked."""
        before = len(self.asks)
        for _ in range(int(minutes / step)):
            self.clock.later(step)
            await self.fl.async_housekeeping()
            await self.hass.async_block_till_done()
        return self.asks[before:].count(ASK)

    async def answer(self, **says):
        self.app_says(**says)
        await self.hass.async_block_till_done()

    @property
    def tracker(self):
        return self.hass.states.get(f"device_tracker.clan_radar_{self.mid}")


@pytest.fixture
async def home(hass, freezer):
    fl = await _setup(hass)
    fl._drive_home = _no_lookup  # nothing here may go online
    await hass.config.async_update(latitude=HOME["latitude"], longitude=HOME["longitude"], radius=HOME["radius"])
    clock = Clock(freezer)

    async def add(name="Nana", ua=IPHONE, app=True, on_person=False, pick=15, **at):
        low = name.lower()
        await hass.async_add_executor_job(fl.db.delete_member, low)
        user = await hass.auth.async_create_user(name)
        m = await fl.async_add_member(name, person=f"person.{low}")
        phone = Apple(hass, fl, m["id"], clock, ua)
        phone.user, phone.app, phone.asks = user, None, []
        if app:
            phone.app, phone.asks = await phone.install(f"{name} iPhone", user)
            phone.app_says(0)
        hass.states.async_set(f"person.{low}", "home", {"user_id": user.id, "device_trackers": [
            f"device_tracker.clan_radar_{low}", *([phone.app] if on_person else [])]})
        fl._started = clock.now - 24 * 3600
        await phone.at(**at)
        if pick:
            await fl.async_set_home_updates(True, pick, [low], iphones=True)
        return phone

    fl.add_phone = add
    return fl


# ---------- who can be picked ----------

def test_who_can_be_picked():
    iphone = {"platform": "ios", "connected": True}
    why = home_updates.why_not_iphone
    assert why(iphone, True, True) is None and why(iphone, True, False) == "app"
    assert why(iphone, False, True) == "source" and why({**iphone, "connected": False}, True, True) == "waiting"
    assert why({**iphone, "platform": "android"}, True, True) == "android"
    assert home_updates.why_not(iphone, True) == "iphone"  # the option for Android phones isn't for them
    assert [home_updates.battery(x) for x in (80, 1, 100, 0, -1, -100, None, "80", 101)] == [80, 1, 100] + [None] * 6


async def test_only_an_iphone_with_the_app(home, hass_ws_client, hass):
    """Picked from the admin's own device: nothing is needed from, or sent to, the iPhone to pick it."""
    await home.add_phone("Nana", pick=None)
    await home.add_phone("Pop", app=False, pick=None)
    await home.add_phone("Jo", on_person=True, pick=None)
    ws = await hass_ws_client(hass)

    async def put(**msg):
        await ws.send_json_auto_id({"type": "clan_radar/home_updates/set", "iphones": True, **msg})
        return await ws.receive_json()

    people = {p["id"]: p for p in (await put(on=True))["result"]["people"]}
    assert people["nana"]["why_not"] is None and not people["nana"]["app_on_person"]
    assert people["pop"]["why_not"] == "app"
    assert people["jo"]["why_not"] is None and people["jo"]["app_on_person"]
    assert (await put(members=["nana"]))["success"] and (await put(members=["nana", "pop"]))["error"]["code"] == "not_possible"
    assert home.home_updates is None and home.iphone_updates == {"minutes": 30, "members": ["nana"]}  # Android's stays off
    await ws.send_json_auto_id({"type": "clan_radar/home_updates/set", "on": True, "members": ["nana"]})
    assert (await ws.receive_json())["error"]["code"] == "not_possible"
    await ws.send_json_auto_id({"type": "clan_radar/members"})
    got = (await ws.receive_json())["result"]
    assert got["home_updates"]["on"] is False and got["home_updates_iphone"]["on"] is True
    assert (await put(on=False))["success"] and (await put(minutes=15))["error"]["code"] == "off"


async def test_only_for_admins(home, hass_ws_client, hass, hass_read_only_access_token):
    await home.add_phone(pick=None)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "clan_radar/home_updates/set", "iphones": True, "on": True, "members": ["nana"]})
    assert (await ws.receive_json())["error"]["code"] == "unauthorized" and home.iphone_updates is None
    await ws.send_json_auto_id({"type": "clan_radar/members"})
    assert (await ws.receive_json())["result"]["home_updates_iphone"] is None


async def test_each_option_by_itself(home):
    """Android's own option leaves iPhones alone, and the other way around."""
    nana = await home.add_phone("Nana", pick=None)
    pop = await home.add_phone("Pop", ua=ANDROID, pick=None)
    await home.async_set_home_updates(True, 15, ["pop"])
    await nana.wait(20)
    assert not home._app_asked and await pop.hello() is True
    await home.async_set_home_updates(True, 15, ["nana"], iphones=True)
    await home.async_set_home_updates(False)
    await nana.wait(20)
    assert "nana" in home._app_asked and await pop.hello() is False and home.iphone_updates["members"] == ["nana"]


@pytest.mark.parametrize("app", [False, True])
async def test_a_picked_iphone_keeps_the_12_hours(home, app):
    """3 days is for iPhones that aren't picked. Picked, it's asked all day, and half a day of silence says something."""
    phone = await home.add_phone(app=app, pick=None)
    await phone.wait(11 * 60, step=10)
    await home.async_set_home_updates(True, 15, ["nana"], iphones=True)
    assert home.member_info("nana")["silent_hours"] is None
    await phone.wait(2 * 60, step=10)
    picked = home.member_info("nana")
    assert picked["quiet"] == "no_signal" and picked["silent_hours"] == 13
    await home.async_set_home_updates(True, 15, [], iphones=True)
    for on in (True, False):  # unticked, and turned off
        await home.async_set_home_updates(on, iphones=True)
        rest = home.member_info("nana")
        assert rest["quiet"] is None and rest["silent_hours"] is None


async def test_a_picked_iphone_that_answers_is_never_flagged(home):
    phone = await home.add_phone(pick=30)
    for _ in range(28):
        await phone.wait(30, step=5)
        await phone.answer(north=4)
        info = home.member_info("nana")
        assert info["quiet"] is None and info["silent_hours"] is None


async def test_an_ipad_at_home_isnt_the_iphone(home):
    phone = await home.add_phone(app=False)
    await phone.install("Nana iPad", phone.user, os_name="iPadOS", model="iPad13,1")
    await phone.install("Old iPad", phone.user, model="iPad7,5")
    m = home.members["nana"]
    assert home._iphone_app(m) is None and home.home_why_not(m, True) == "app"
    trk, _sent = await phone.install("Nana iPhone", phone.user)
    assert home._iphone_app(m) == (trk, "mobile_app_nana_iphone")
    other, _sent = await phone.install("Work iPhone", phone.user)
    m["app_backup"] = other  # the one they picked as the backup comes first
    assert home._iphone_app(m)[0] == other


# ---------- asking ----------

async def test_nobody_picked_means_nothing_changes(home):
    """Clan Radar already asks a parked phone's app every half hour whether it's there. That stays, and nothing is added."""
    phone = await home.add_phone(pick=None)
    off = await phone.wait(120)
    await home.async_set_home_updates(True, 15, [], iphones=True)
    assert await phone.wait(120) == off == 4
    assert not home._app_asked and not home._home_app and await _count(home, "nana") == 1


@pytest.mark.parametrize("minutes", [15, 30])
async def test_how_often(home, minutes):
    phone = await home.add_phone(pick=minutes)
    for _ in range(4):
        assert await phone.wait(minutes - 1) == 0
        assert await phone.wait(1) == 1
        await phone.answer(north=3)
        assert phone.last["tst"] == int(phone.clock.now)


async def test_it_never_answers(home):
    """One question per time, never two at once, and the phone is noticed after 12 hours."""
    phone = await home.add_phone(pick=15)
    assert await phone.wait(120) == 8
    assert await _count(home, "nana") == 1 and "nana" in home._unreachable
    assert home.member_info("nana")["silent_hours"] is None
    await phone.wait(11 * 60, step=15)
    assert home.member_info("nana")["quiet"] == "no_signal" and home.member_info("nana")["silent_hours"] == 13


async def test_it_answers_late(home):
    phone = await home.add_phone(pick=30)
    assert await phone.wait(30) == 1
    await phone.wait(25)
    await phone.answer(north=4, batt=41)
    assert phone.last["tst"] == int(phone.clock.now) and home.battery("nana")[0] == 41
    assert await phone.wait(29) == 0 and await phone.wait(1) == 1  # counted from the answer


@pytest.mark.parametrize("at", [{"north": 5000}, {"vel": 50}, {"trig": "leave"}])
async def test_not_away_or_moving(home, at):
    phone = await home.add_phone(**at)
    await phone.wait(60)
    assert not home._app_asked


async def test_not_while_live_or_with_location_off(home):
    phone = await home.add_phone()
    home.members["nana"]["mode"] = MODE_MOVE
    assert home._app_may_ask("nana") is False
    home.members["nana"]["mode"] = 1
    assert home._app_may_ask("nana") is True
    phone.clock.later(1)
    await phone.post(_type="status", iOS={"locationManagerAuthorizationStatus": "kCLAuthorizationStatusDenied"})
    assert home._app_may_ask("nana") is False


async def test_an_android_phone_is_still_asked_by_its_hello_only(home):
    phone = await home.add_phone(ua=ANDROID, pick=15)
    await home.async_set_home_updates(True, 15, ["nana"])
    await phone.wait(60)
    assert not home._app_asked and await phone.hello() is True


async def test_an_iphone_never_gets_owntracks_question(home):
    phone = await home.add_phone(pick=15)
    phone.clock.later(20)
    assert await phone.hello() is False


async def test_their_own_home(home, hass):
    hass.states.async_set("zone.cabin", "0", {**HOME, "latitude": 41.0 + 5000 * NORTH, "friendly_name": "Cabin"})
    phone = await home.add_phone(north=5000)
    await phone.wait(20)
    assert not home._app_asked
    home.members["nana"]["home"] = "zone.cabin"
    await phone.wait(1)
    assert "nana" in home._app_asked
    await phone.answer(north=5003)
    assert phone.last["tst"] == int(phone.clock.now)


async def test_over_a_restart(home, hass):
    """An old position that comes back with a restart is no answer, and it starts asking again by itself."""
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    assert await hass.config_entries.async_reload(home.entry.entry_id)
    await hass.async_block_till_done()
    fl = phone.fl = hass.data["clan_radar"]
    fl._drive_home = _no_lookup
    tst = phone.last["tst"]
    await phone.answer(north=5)
    assert phone.last["tst"] == tst and await _count(fl, "nana") == 1
    assert await phone.wait(2) == 0    # Home Assistant may still be starting
    assert await phone.wait(2) == 1
    hass.states.async_set(phone.app, "unavailable", timestamp=phone.clock.now)
    await phone.answer(north=5)        # only back again, not a new position
    assert phone.last["tst"] == tst
    await phone.answer(north=6)
    assert phone.last["tst"] == int(phone.clock.now)


async def test_turned_off_or_unticked(home):
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    await home.async_set_home_updates(True, None, [], iphones=True)
    assert not home._home_app and not home._app_asked
    await phone.answer(north=3)
    assert await _count(home, "nana") == 1
    await home.async_set_home_updates(False, iphones=True)
    await phone.answer(north=8)
    assert await _count(home, "nana") == 1


async def test_someone_removed(home):
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    await home.async_remove_member("nana")
    await phone.answer(north=3)
    assert not home._home_app and not home._app_heard


# ---------- what it answers ----------

async def test_the_same_spot_again_is_an_answer_too(home):
    phone = await home.add_phone(pick=15)
    for _ in range(3):
        await phone.wait(15)
        await phone.answer()  # exactly what it said before: Home Assistant sees no change
        assert phone.last["tst"] == int(phone.clock.now)


async def test_a_false_speed_is_no_drive_or_crash(home, monkeypatch):
    seen = []
    monkeypatch.setattr(home, "_check_driving", lambda mid, p: seen.append(p["vel"]))
    phone = await home.add_phone(pick=15)
    seen.clear()
    await phone.wait(15)
    await phone.answer(north=8, speed=30)
    assert seen == [0.0] and phone.last["vel"] == 0 and home.members["nana"]["mode"] != MODE_MOVE


@pytest.mark.parametrize("on_person", [False, True])
@pytest.mark.parametrize("says", [{"north": 700, "acc": 900}, {"north": 700, "acc": 300}, {"north": 130, "acc": 20}, {"north": 900, "acc": 0}])
async def test_a_rough_answer_moves_nobody(home, hass, says, on_person):
    states = []
    phone = await home.add_phone(pick=15, on_person=on_person)
    hass.bus.async_listen("state_changed", lambda e: states.append(e.data["new_state"].state)
                          if e.data["entity_id"] == "device_tracker.clan_radar_nana" else None)
    before = dict(phone.last)
    for n in range(3):
        await phone.wait(15)
        await phone.answer(batt=50 - n, **says)
    await phone.wait(2)
    assert (phone.last["lat"], phone.last["tst"]) == (before["lat"], before["tst"]) and await _count(home, "nana") == 1
    assert home.battery("nana")[0] == 48
    assert set(states) == {"home"} and "nana" not in home.held       # our tracker keeps saying home
    assert phone.tracker.last_updated >= hass.states.get(phone.app).last_updated  # so the person goes back to it
    assert home.member_info("nana")["checked"] >= phone.clock.now - 3 * 60        # the phone was heard from


async def test_home_assistants_own_person(hass, freezer):
    """Home Assistant goes by both trackers. A rough answer can move the person for a moment (the guide says so), but not
    for longer: our tracker is written right after it. With only our tracker on the person, it never does."""
    await hass.config.async_update(latitude=HOME["latitude"], longitude=HOME["longitude"], radius=HOME["radius"])
    await hass.auth.async_create_user("first")
    both = ["device_tracker.clan_radar_nana", "device_tracker.nana_iphone"]
    assert await async_setup_component(hass, "person", {"person": [
        {"id": "nana", "name": "Nana", "device_trackers": both}, {"id": "pop", "name": "Pop", "device_trackers": both[:1]}]})
    fl = await _setup(hass)
    fl._drive_home = _no_lookup
    clock = Clock(freezer)
    user = await hass.auth.async_create_user("Nana")
    m = await fl.async_add_member("Nana", person="person.nana")
    phone = Apple(hass, fl, m["id"], clock, IPHONE)
    phone.app, phone.asks = await phone.install("Nana iPhone", user)
    fl._started = clock.now - 24 * 3600
    await phone.at()
    phone.app_says(0)
    await fl.async_set_home_updates(True, 15, ["nana"], iphones=True)
    pop = []
    hass.bus.async_listen("state_changed", lambda e: pop.append(e.data["new_state"].state) if e.data["entity_id"] == "person.pop" else None)
    for _ in range(3):
        await phone.wait(15)
        clock.later(0.1)
        await phone.answer(north=700, acc=300)
        assert hass.states.get("person.nana").state == "home"
        await phone.wait(15)
        clock.later(0.1)
        await phone.answer(north=5)
        assert hass.states.get("person.nana").state == "home"
    assert set(pop) <= {"home"}


async def test_surely_somewhere_else_is_left_to_owntracks(home):
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    await phone.answer(north=3000, acc=10)
    assert await _count(home, "nana") == 1 and phone.tracker.state == "home"
    assert await phone.wait(60) >= 0 and home._app_asked["nana"] <= phone.clock.now - 60 * 60  # not asked again
    await phone.at(3000)
    await phone.wait(10)
    await phone.at(0)
    await phone.wait(15)
    assert home._app_asked["nana"] == pytest.approx(phone.clock.now)  # home again


async def test_the_backup_fills_in_when_they_surely_left(home):
    phone = await home.add_phone(pick=15)
    await home.async_set_app_backup("nana", phone.app)
    await phone.wait(16)
    await phone.answer(north=700, acc=900)
    assert phone.last["trig"] == "u" and "nana" not in home._app_active  # too rough to go by
    await phone.wait(15)
    await phone.answer(north=3000, acc=10, speed=12)
    assert abs(phone.last["lat"] - (41 + 3000 * NORTH)) < 1e-9 and "nana" in home._app_active


async def test_the_backup_starts_when_the_app_doesnt_answer(home):
    phone = await home.add_phone(pick=15)
    await home.async_set_app_backup("nana", phone.app)
    await phone.wait(50)
    assert "nana" in home._app_active


async def test_owntracks_comes_first(home):
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    await phone.at(20, vel=40)            # OwnTracks: driving off
    phone.clock.later(0.2)
    await phone.answer(north=5)
    assert phone.last["vel"] == 40 and await _count(home, "nana") == 2


async def test_another_place_inside_their_home(home, hass):
    """A reading that Home Assistant would call another place could set off a leave alert."""
    hass.states.async_set("zone.shed", "0", {"latitude": 41.0 + 70 * NORTH, "longitude": -102.0, "radius": 25, "friendly_name": "Shed"})
    await hass.async_block_till_done()
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    assert any(z.id == "zone.shed" for z in home._stay_zones)
    await phone.answer(north=70, batt=33)
    assert phone.tracker.state == "home" and await _count(home, "nana") == 1 and home.battery("nana")[0] == 33


@pytest.mark.parametrize("batt", [None, 0, -1])
async def test_an_unknown_battery_level_keeps_the_last(home, batt):
    phone = await home.add_phone(pick=15)
    for _ in range(2):
        await phone.wait(15)
        await phone.answer(north=4, batt=batt)
        assert phone.last["tst"] == int(phone.clock.now) and home.battery("nana")[0] == 80


async def test_only_a_place_name_and_no_position(home, hass):
    phone = await home.add_phone(pick=15)
    await phone.wait(15)
    hass.states.async_set(phone.app, "home", {"source_type": "gps", "battery_level": 44}, timestamp=phone.clock.now)
    await hass.async_block_till_done()
    assert await _count(home, "nana") == 1 and home.battery("nana")[0] == 44


# ---------- the card and the guide ----------

FACTS = ("iPhones only", "Apple can still delay an update", "GPS indoors can't tell one room from another", "end-to-end encrypted")


@needs_node
def test_the_card_says_it_before_and_after():
    r = _run("""
      const P = [{ id: 'nana', name: 'Nana', picked: true, why_not: null, source_kind: 'owntracks', app_on_person: false },
        { id: 'jo', name: 'Jo', picked: false, why_not: null, source_kind: 'owntracks', app_on_person: true },
        { id: 'pop', name: 'Pop', picked: false, why_not: 'app', source_kind: 'owntracks' },
        { id: 'mia', name: 'Mia', picked: false, why_not: 'android', source_kind: 'owntracks' }];
      c._homeIos = { on: false, minutes: 30, people: P };
      const off = c._homeUpdHtml();
      c._homeIos = { on: true, minutes: 15, people: P };
      const on = c._homeUpdHtml(); c._homeIosAsk();
      c.admin = false; const kid = c._homeIosHtml();
      return { rows: on.split('<div class="pref">').slice(-4), off, on, kid, dialog: page.dialog };""")
    nana, jo, pop, mia = r["rows"]
    assert "Settings → People" not in nana and "disabled" not in nana and "checked" in nana
    assert "Settings → People" in jo and "disabled" not in jo
    assert "needs the Home Assistant app" in pop and "disabled" in pop
    assert "use More updates at home above" in mia and "disabled" in mia
    for text in (r["off"], r["on"], r["dialog"]):
        for said in FACTS:
            assert said in text
    assert 'data-homeios="who"' not in r["off"] and "12 quiet hours" in r["on"] and r["kid"] == ""
    assert "Let each person you pick know" in r["dialog"] and "keep watch on its battery level" in r["dialog"]


@needs_node
def test_backing_out_leaves_it_off():
    r = _run("""
      c._homeIos = { on: false, minutes: 30, people: PEOPLE };
      const ios = (what, checked, id) => ({ checked, dataset: { homeios: what, id } }), out = [];
      for (const how of ['.no', 'escape', 'outside', '.ok']) {
        const t = ios('on', true);
        c._homeUpdChange(t);
        if (how === 'escape') [...keys][0]({ key: 'Escape' });
        else if (how === 'outside') page.host.kids['.bg'].on.click({ target: { className: 'bg' } });
        else page.host.kids[how].on.click();
        await later();
        out.push([how, t.checked, calls.length]);
      }
      c._homeUpdChange(ios('who', true, 'pop')); await later();
      c._homeUpdChange({ value: '15', dataset: { homeios: 'minutes' } }); await later();
      c._homeUpdChange(ios('on', false)); await later();
      return { out, calls: calls.map(({ type, ...x }) => x), android: c._homeUpd.on };""")
    assert r["out"] == [[".no", False, 0], ["escape", False, 0], ["outside", False, 0], [".ok", False, 1]]
    assert r["calls"] == [{"iphones": True, "on": True}, {"iphones": True, "members": ["nana", "pop"]},
                          {"iphones": True, "minutes": 15}, {"iphones": True, "on": False}]
    assert r["android"] is False


def test_the_guide_says_what_it_cant_do():
    guide = re.sub(r"\s+", " ", (Path(__file__).parents[1] / "docs/more-updates-at-home.md").read_text(encoding="utf-8"))
    for said in ("Apple can still delay", "more battery", "one room from another", "end-to-end encrypted", "Settings → People", "On the iPhone itself", "12 hours"):
        assert said in guide


def test_no_old_words_left():
    for f in (Path(__file__).parents[1] / "custom_components/clan_radar/frontend/i18n").glob("*.json"):
        words = json.loads(f.read_text(encoding="utf-8"))
        assert not [k for k in words if "iPhones can't be picked" in k], f.stem
