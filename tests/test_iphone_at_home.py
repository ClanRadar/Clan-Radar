"""An iPhone lying at home isn't called lost just for being quiet: Apple decides when it may send (up to 3 days).

Everything else is still noticed as before: Android, away from home, moving, location off, no connection, an empty
battery, and an iPhone that has been quiet for longer than that.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.clan_radar.const import MODE_MOVE

from .test_home_updates import ANDROID, HOME, IPHONE, NORTH, Clock, Phone
from .test_sources import _setup

JS = (Path(__file__).parents[1] / "custom_components/clan_radar/frontend/clan-radar.js").read_text(encoding="utf-8")
H = 60  # the clock counts minutes
AWAY = 5000
APP = "device_tracker.nana_iphone"
LEVEL = "sensor.nana_iphone_battery_level"


class Family:
    def __init__(self, hass, fl, clock):
        self.hass, self.fl, self.clock, self.sent = hass, fl, clock, []

    async def nana(self, ua=IPHONE, app=False, **at):
        """Nana's phone, and the last thing OwnTracks on it said."""
        user = await self.hass.auth.async_create_user("Nana")
        self.hass.states.async_set("person.nana", "home", {"user_id": user.id, "device_trackers": ["device_tracker.clan_radar_nana"]})
        if app:
            entry = MockConfigEntry(domain="mobile_app", title="Nana iPhone", data={
                "user_id": user.id, "device_name": "Nana iPhone", "os_name": "iOS", "webhook_id": "hook"})
            entry.add_to_hass(self.hass)
            dev = dr.async_get(self.hass).async_get_or_create(
                config_entry_id=entry.entry_id, identifiers={("mobile_app", "nana")}, name="Nana iPhone")
            reg = er.async_get(self.hass)
            reg.async_get_or_create("device_tracker", "mobile_app", "nana_trk", config_entry=entry, device_id=dev.id,
                                    suggested_object_id="nana_iphone")
            reg.async_get_or_create("sensor", "mobile_app", "hook_battery_level", config_entry=entry, device_id=dev.id,
                                    suggested_object_id="nana_iphone_battery_level")
            self.hass.services.async_register("notify", "mobile_app_nana_iphone", lambda call: self.sent.append(call.data["message"]))
        m = await self.fl.async_add_member("Nana", person="person.nana")
        self.fl._started = self.clock.now - 24 * 3600
        self.phone = Phone(self.hass, self.fl, m["id"], self.clock, ua)
        await self.phone.at(**at)
        return self.phone

    async def quiet(self, hours, answers=False, step=10):
        """Nothing from OwnTracks for this long. The Home Assistant app answers when it's asked, or never does."""
        end = self.clock.now + hours * 3600
        while self.clock.now < end:
            asked = len(self.sent)
            self.clock.later(min(step, (end - self.clock.now) / 60))
            await self.tick()
            if answers and len(self.sent) > asked:
                self.hass.states.async_set(LEVEL, "70", force_update=True, timestamp=self.clock.now)

    async def tick(self):
        await self.fl.async_housekeeping()
        await self.hass.async_block_till_done()

    async def restart(self):
        assert await self.hass.config_entries.async_reload(self.fl.entry.entry_id)
        await self.hass.async_block_till_done()
        self.fl = self.phone.fl = self.hass.data["clan_radar"]
        self.fl._drive_home = _no_lookup

    @property
    def flagged(self):
        """(the map's "No signal" and the like, the note in the Phones list)"""
        info = self.fl.member_info("nana")
        gone = info["quiet"] or (info["status"] if info["status"] in ("no_signal", "phone_dead", "location_off") else None)
        return gone, info["silent_hours"]


async def _no_lookup(*_a, **_k):
    return None


@pytest.fixture
async def family(hass, freezer):
    fl = await _setup(hass)
    fl._drive_home = _no_lookup  # nothing here may go online
    await hass.config.async_update(latitude=HOME["latitude"], longitude=HOME["longitude"], radius=HOME["radius"])
    await hass.async_block_till_done()
    return Family(hass, fl, Clock(freezer))


HOURS = (11, 13, 48, 96)


@pytest.mark.parametrize("hours", HOURS)
async def test_at_home_without_the_app(family, hours):
    await family.nana()
    family.clock.later(hours * H)
    await family.tick()
    assert family.flagged == ((None, None) if hours < 72 else ("no_signal", 96))
    assert family.fl.member_info("nana")["last"]["tst"] == int(family.clock.now - hours * 3600)  # the list still tells when


@pytest.mark.parametrize("hours", HOURS)
async def test_away_without_the_app(family, hours):
    await family.nana(north=AWAY)
    family.clock.later(hours * H)
    await family.tick()
    assert family.flagged == ((None, None) if hours < 12 else ("no_signal", hours))


@pytest.mark.parametrize("hours", HOURS)
@pytest.mark.parametrize("north", [0, AWAY])
async def test_last_seen_moving(family, hours, north):
    await family.nana(north=north, vel=50)
    family.clock.later(hours * H)
    await family.tick()
    assert family.flagged == ("no_signal", None if hours < 12 else hours)


@pytest.mark.parametrize("hours", HOURS)
async def test_at_home_and_the_app_never_answers(family, hours):
    await family.nana(app=True)
    await family.quiet(hours)
    assert "request_location_update" in family.sent and "nana" in family.fl._unreachable
    assert family.flagged == ((None, None) if hours < 72 else ("no_signal", 96))


async def test_away_and_the_app_never_answers(family):
    await family.nana(app=True, north=AWAY)
    await family.quiet(1)
    assert family.flagged == ("no_signal", None)  # asked, and no answer within a few minutes: as before


@pytest.mark.parametrize(("hours", "north"), [(13, 0), (48, 0), (96, 0), (96, AWAY)])
async def test_an_app_that_answers_means_all_is_well(family, hours, north):
    await family.nana(app=True, north=north)
    await family.quiet(hours, answers=True)
    assert family.flagged == (None, None)


async def test_the_app_answers_late(family):
    await family.nana(app=True)
    await family.quiet(80)
    assert family.flagged == ("no_signal", 80)
    family.hass.states.async_set(LEVEL, "70", timestamp=family.clock.now)
    await family.tick()
    assert family.flagged == (None, None)


@pytest.mark.parametrize("app", [False, True])
@pytest.mark.parametrize("hours", HOURS)
async def test_over_a_restart(family, hours, app):
    await family.nana(app=app)
    family.clock.later((hours - 2) * H)
    await family.restart()
    await family.quiet(2)
    assert family.flagged == ((None, None) if hours < 72 else ("no_signal", 96))


async def test_away_over_a_restart(family):
    await family.nana(north=AWAY)
    family.clock.later(11 * H)
    await family.restart()
    await family.quiet(2)
    assert family.flagged == ("no_signal", 13)


async def test_the_backup_still_starts(family):
    """The Home Assistant app fills in as soon as it doesn't answer, though nothing is flagged."""
    await family.nana(app=True)
    await family.fl.async_set_app_backup("nana", APP)
    await family.quiet(1)
    assert "nana" in family.fl._app_active and family.flagged == (None, None)


async def test_android_as_before(family):
    await family.nana(ua=ANDROID)
    family.clock.later(4 * H)
    await family.tick()
    assert family.flagged == (None, 4)
    family.clock.later(9 * H)
    assert family.flagged == ("no_signal", 13)


@pytest.mark.parametrize(("says", "want"), [({"conn": "o"}, "no_signal"), ({"batt": 5}, "phone_dead"), ({"batt": 6}, None)])
async def test_it_said_something_was_up(family, says, want):
    await family.nana(**says)
    family.clock.later(13 * H)
    assert family.flagged == (want, 13 if want else None)


async def test_location_turned_off(family):
    await family.nana()
    family.clock.later(1)
    await family.phone.post(_type="status", iOS={"locationManagerAuthorizationStatus": "kCLAuthorizationStatusDenied"})
    family.clock.later(13 * H)
    assert family.flagged == ("location_off", 13)


async def test_it_said_it_left(family):
    """It can say so with the position it sent from home, which isn't saved twice. Also remembered over a restart."""
    phone = await family.nana()
    await phone.post(**{**phone.sent, "_type": "transition", "event": "leave", "desc": "Home"})
    assert phone.last["trig"] == "u"
    family.clock.later(5)
    await family.tick()
    await family.restart()
    family.clock.later(13 * H)
    assert family.flagged == ("no_signal", 13)
    await phone.at()  # and home again
    family.clock.later(13 * H)
    assert family.flagged == (None, None)


async def test_live_mode_isnt_lying_still(family):
    await family.nana()
    family.fl.members["nana"]["mode"] = MODE_MOVE
    assert family.fl._iphone_at_home("nana") is False


async def test_another_source_as_before(family):
    await family.nana()
    family.fl.members["nana"].update(source="device_tracker.nana_google", source_kind="google")
    family.clock.later(13 * H)
    assert family.flagged == ("no_signal", 13)


async def test_their_own_home_and_travel_mode(family, hass):
    hass.states.async_set("zone.cabin", "0", {**HOME, "latitude": 41.0 + AWAY * NORTH, "friendly_name": "Cabin"})
    await family.nana(north=AWAY)
    family.clock.later(13 * H)
    m = family.fl.members["nana"]
    assert family.flagged == ("no_signal", 13)  # the family's Home is somewhere else
    m["home"] = "zone.cabin"
    assert family.flagged == (None, None)
    m["home"] = None
    m["travel"] = {"zone": "zone.cabin", "until": time.time() + 3600}
    assert family.flagged == (None, None)
    family.clock.later(2 * H)                   # travel mode is over
    assert family.flagged == ("no_signal", 15)
    m["home"] = "zone.gone"                     # deleted in Home Assistant: the family's Home counts
    assert family.flagged == ("no_signal", 15)


@pytest.mark.parametrize(("north", "acc", "home"), [
    (90, 10, True), (150, 10, False), (150, 65, True), (280, 250, True), (900, 3000, False)])
async def test_how_sure_home_is(family, north, acc, home):
    await family.nana(north=north, acc=acc)
    assert family.fl._iphone_at_home("nana") is home


async def test_a_rough_reading_from_indoors_keeps_it_home(family):
    phone = await family.nana()
    for _ in range(3):
        family.clock.later(5)
        await phone.at(2)
    family.clock.later(5)
    await phone.at(900, acc=600)
    family.clock.later(13 * H)
    assert family.flagged == (None, None)


def _phones_list(people, now):
    """The Phones list as the card draws it: how many need attention, and each person's line."""
    helpers = JS[JS.index("  const quietLong = "):JS.index("\n", JS.index("  const batteryNote = "))]
    start = JS.index("\n    _phonesHtml() {")
    method = JS[start:JS.index("\n    }\n", start) + 6]
    js = """
      const tr = (s, v = {}) => s.replace(/\\{(\\w+)\\}/g, (_, k) => v[k]), tn = (n, one, many) => tr(n === 1 ? one : many, { n });
      const esc = (s) => String(s ?? ''), ago = (ms) => Math.round((Date.now() - ms) / 3600e3) + ' hr ago', SRC_ICON = {}, WEB_PORTAL = false;
      Date.now = () => """ + str(int(now * 1000)) + ";" + helpers + "\n class C { " + method + """
        _thingsHtml() { return ''; } _isAdmin() { return true; } _addHtml() { return ''; } _joinHtml() { return ''; } }
      const c = new C(); c._fl = """ + json.dumps(people) + """; c._hass = { states: {} };
      const closed = c._phonesHtml(); c._phonesOpen = true; const open = c._phonesHtml();
      console.log(JSON.stringify([closed.match(/class="dds">([^<]*)/)[1], [...open.matchAll(/dot (ok|bad)"><\\/span><span class="pn">[^<]*<\\/span><span class="pw">([^<]*)/g)].map((x) => [x[1], x[2]])]));"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
async def test_the_phones_list(family):
    """No warning, no "Online" either, and always when it last reported."""
    await family.nana()
    for hours, attention, line in ((11, "1 phone · all connected", ["ok", "Online · 11 hr ago"]),
                                   (13, "1 phone · all connected", ["ok", "13 hr ago"]),
                                   (48, "1 phone · all connected", ["ok", "48 hr ago"]),
                                   (96, "1 phone · 1 needs attention", ["bad", "No report for 96 hr"])):
        family.clock.later(hours * H + 1 - (family.clock.now - family.phone.sent["tst"]) / 60)
        assert _phones_list([family.fl.member_info("nana")], family.clock.now) == [attention, [line]]


def test_the_guide_says_three_days():
    guide = (Path(__file__).parents[1] / "docs/troubleshooting.md").read_text(encoding="utf-8")
    assert len(re.findall(r"3 days", guide)) >= 2


def test_whats_fixed_is_in_every_language():
    line = ("An iPhone lying at home could be marked as needing attention after 12 hours of silence, though nothing was wrong. "
            "Apple decides when it may send something. It now gets 3 days, and the Phones list still shows when it last reported.")
    assert f'"{line}"' in JS
    langs = sorted((Path(__file__).parents[1] / "custom_components/clan_radar/frontend/i18n").glob("*.json"))
    assert len(langs) == 13
    for f in langs:
        words = json.loads(f.read_text(encoding="utf-8"))
        assert words.get(line) and words[line] != line and words["Phones"] in words[line], f.stem


async def test_other_homes_in_a_clan_see_the_same(family):
    """What a clan gets comes from the person's own home, so its rule counts there too."""
    await family.nana()
    for hours, quiet in ((13, None), (48, None), (96, "no_signal")):
        family.clock.later(hours * H - (family.clock.now - family.phone.sent["tst"]) / 60)
        assert family.fl.clans._snap("nana")["quiet"] == quiet
