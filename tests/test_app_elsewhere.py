"""OwnTracks went quiet, and the person's Home Assistant app is somewhere else: say so, and let the backup catch up."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clan_radar import access
from custom_components.clan_radar.const import DOMAIN

from .test_home_updates import NORTH, Clock
from .test_sources import _call, _setup, _ws

ROOT = Path(__file__).parents[1]
LAT, LON = 41.0, -102.0  # made up


class Theo:
    """Someone with OwnTracks and the Home Assistant app on one phone, and maybe more apps on other devices."""

    def __init__(self, hass, fl, clock):
        self.hass, self.fl, self.clock, self.apps, self.sent = hass, fl, clock, [], []

    def device(self, slug, model="iPhone15,2", os_name="iOS"):
        entry = MockConfigEntry(domain="mobile_app", title=slug, data={"device_name": slug, "os_name": os_name, "model": model})
        entry.add_to_hass(self.hass)
        trk = er.async_get(self.hass).async_get_or_create(
            "device_tracker", "mobile_app", slug, config_entry=entry, suggested_object_id=slug).entity_id
        self.hass.services.async_register("notify", f"mobile_app_{slug}", lambda call: self.sent.append(call.data["message"]))
        self.apps.append(trk)
        return trk

    def person(self):
        self.hass.states.async_set("person.theo", "home", {
            "device_trackers": ["device_tracker.clan_radar_theo", *self.apps], "friendly_name": "Theo"})

    async def app(self, trk, north, acc=10, **extra):
        self.hass.states.async_set(trk, "not_home", {
            "source_type": "gps", "latitude": LAT + north * NORTH, "longitude": LON, "gps_accuracy": acc, **extra},
            timestamp=self.clock.now)
        await self.hass.async_block_till_done()

    async def ot(self, north=0, ago=0, **msg):
        await self.fl._add_point("theo", {"_type": "location", "tst": int(self.clock.now - ago), "lat": LAT + north * NORTH,
                                          "lon": LON, "acc": 10, "t": "u", **msg})
        await self.hass.async_block_till_done()

    async def wait(self, minutes):
        self.clock.later(minutes)
        await self.fl.async_housekeeping()
        await self.hass.async_block_till_done()

    async def restart(self, again=False):
        """Home Assistant stops and starts: the apps' old positions are back, with the time of the restart."""
        entry = self.fl.entry
        assert await self.hass.config_entries.async_unload(entry.entry_id)
        states = [self.hass.states.get(t) for t in self.apps]
        for t in (*self.apps, "person.theo"):
            self.hass.states.async_remove(t)
        self.hass.data.pop(f"{DOMAIN}_boot")
        self.clock.later(1)
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        self.fl = self.hass.data[DOMAIN]
        self.fl._drive_home = _nothing
        for st in states:
            self.hass.states.async_set(st.entity_id, st.state, {**st.attributes}, timestamp=self.clock.now)
        self.person()
        await self.wait(1)
        if again:
            for st in states:
                self.hass.states.async_set(st.entity_id, st.state, {**st.attributes}, timestamp=self.clock.now)
        await self.wait(3)

    @property
    def elsewhere(self):
        return self.fl.member_info("theo")["app_elsewhere"]

    @property
    def last(self):
        return self.fl.last["theo"]


async def _nothing(*_a, **_k):
    return None


@pytest.fixture
async def theo(hass, freezer):
    fl = await _setup(hass)
    fl._drive_home = _nothing
    await hass.async_add_executor_job(fl.db.delete_member, "theo")
    clock = Clock(freezer)
    t = Theo(hass, fl, clock)
    clock.later(10)  # Home Assistant has been on for a while
    t.phone = t.device("theos_phone")
    await t.app(t.phone, 0)
    t.person()
    await fl.async_add_member("Theo", person="person.theo")
    await t.ot()
    await t.wait(1)
    return t


async def leaves(t, north=3000, quiet=20):
    """At home, OwnTracks goes quiet, and the phone goes somewhere with only its Home Assistant app on."""
    await t.wait(quiet)
    await t.app(t.phone, north)


# ---------- the warning ----------

async def test_says_so_and_moves_nobody(theo):
    await leaves(theo)
    at = int(theo.clock.now)
    assert theo.elsewhere is None  # the app often notices first: OwnTracks gets a few minutes
    await theo.wait(6)
    assert theo.elsewhere == at
    assert theo.last["lat"] == LAT and theo.fl.pin("theo")["lat"] == pytest.approx(LAT)
    assert theo.sent == [] or "command_high_accuracy_mode" not in theo.sent


@pytest.mark.parametrize("back", ["owntracks", "home"])
async def test_it_goes_away(theo, back):
    await leaves(theo)
    await theo.wait(6)
    assert theo.elsewhere
    if back == "owntracks":
        await theo.ot(3000)
    else:
        await theo.app(theo.phone, 5)
    assert theo.elsewhere is None
    await theo.wait(30)
    assert theo.elsewhere is None


async def test_owntracks_only_just_quiet(theo):
    await theo.wait(3)
    await theo.app(theo.phone, 3000)
    await theo.wait(6)
    assert theo.elsewhere is None
    await theo.wait(8)
    assert theo.elsewhere


@pytest.mark.parametrize("north, acc", [(150, 10), (1500, 2000)])
async def test_not_clearly_elsewhere(theo, north, acc):
    await theo.wait(20)
    await theo.app(theo.phone, north, acc)
    await theo.wait(10)
    assert theo.elsewhere is None


async def test_an_old_phone_or_ipad_left_at_home(theo):
    """It keeps saying home while they're at work. OwnTracks is quiet there, which is normal for a parked phone."""
    old = theo.device("theos_old_phone")
    ipad = theo.device("theos_ipad", model="iPad13,1")
    theo.person()
    for trk in (old, ipad):
        await theo.app(trk, 0)
    await theo.wait(1)
    await theo.app(theo.phone, 9000)
    await theo.ot(9000)
    for n in range(20):
        await theo.wait(10)
        for trk in (old, ipad):
            await theo.app(trk, n % 3, batt=90 - n)
        assert theo.elsewhere is None
    await theo.app(ipad, 4000)  # an iPad someone else takes along
    await theo.wait(10)
    assert theo.elsewhere is None
    await theo.app(theo.phone, 15000)  # and their own phone still counts
    await theo.wait(10)
    assert theo.elsewhere


async def test_location_turned_off_isnt_gone_around(theo):
    await leaves(theo)
    await theo.wait(6)
    theo.fl.members["theo"].update(
        device_status={"iOS": {"locationManagerAuthorizationStatus": "kCLAuthorizationStatusDenied"}}, device_status_at=int(theo.clock.now))
    assert theo.elsewhere is None


async def test_restart_while_it_shows(theo):
    await leaves(theo)
    at = int(theo.clock.now)
    await theo.wait(6)
    await theo.restart()
    assert theo.elsewhere == at  # its true time, not the restart's
    await theo.app(theo.phone, 3)
    assert theo.elsewhere is None


async def test_restart_doesnt_make_an_old_spot_new(theo):
    """The app's last word was from the store, before OwnTracks said home. A restart makes that look brand new."""
    await theo.app(theo.phone, 3000)
    await theo.wait(5)
    await theo.ot(0)
    await theo.restart()
    await theo.wait(60)
    assert theo.elsewhere is None
    await theo.fl.async_set_app_backup("theo", theo.phone)
    await theo.hass.async_block_till_done()
    assert theo.last["lat"] == LAT


async def test_restart_right_after_the_app_said_so(theo):
    """What it last said is saved when Clan Radar stops, not only a minute later."""
    await leaves(theo)
    at = int(theo.clock.now)
    await theo.restart()
    await theo.wait(2)
    assert theo.elsewhere == at


async def test_written_again_while_home_assistant_starts(theo):
    """Right after a restart the same state can be written again, without the app saying anything."""
    await theo.app(theo.phone, 3000)
    await theo.wait(1)
    await theo.ot(0)
    await theo.restart(again=True)
    await theo.wait(30)
    await theo.fl.async_set_app_backup("theo", theo.phone)
    await theo.hass.async_block_till_done()
    assert theo.last["lat"] == LAT


async def test_the_first_start_with_this_version(theo):
    """Nothing saved yet: nobody knows how old the app's position is, so it waits until the app says something."""
    await theo.wait(20)
    await theo.app(theo.phone, 3000)
    theo.fl.members["theo"].pop("app_seen")
    await theo.fl.async_save()
    await theo.restart()
    await theo.wait(30)
    assert theo.elsewhere is None
    await theo.fl.async_set_app_backup("theo", theo.phone)
    await theo.hass.async_block_till_done()
    assert theo.last["lat"] == LAT  # nor does the backup show it
    await theo.fl.async_set_app_backup("theo", None)
    await theo.app(theo.phone, 6000)
    await theo.wait(6)
    assert theo.elsewhere


async def test_who_gets_to_know(hass, hass_ws_client, hass_admin_user, theo):
    """Only logins that see them, and never where the app is."""
    await leaves(theo)
    await theo.wait(6)
    uncle = await hass.auth.async_create_user("Uncle", group_ids=["system-users"])
    hass.states.async_set("person.uncle", "home", {"user_id": uncle.id, "device_trackers": []})
    ws = await _ws(hass, hass_ws_client, uncle)
    for see in ([], ["theo"]):
        theo.fl.data.setdefault("access", {})["users"] = {uncle.id: {"see": see, "history": "none", "live": False}}
        r = await _call(ws, type="clan_radar/members")
        found = [m for m in r["result"]["members"] if m["id"] == "theo"]
        assert bool(found) == access.can_see(theo.fl, uncle, "theo")
        text = json.dumps(r["result"])
        assert "app_seen" not in text and str(round(LAT + 3000 * NORTH, 4)) not in text
    assert "app_elsewhere" not in theo.hass.states.get("device_tracker.clan_radar_theo").attributes


# ---------- the backup ----------

async def test_turning_the_backup_on_shows_it_right_away(theo):
    await leaves(theo)
    at = int(theo.clock.now)
    await theo.wait(6)
    await theo.fl.async_set_app_backup("theo", theo.phone)
    assert theo.last["tst"] == at and theo.last["lat"] == pytest.approx(LAT + 3000 * NORTH) and theo.last["trig"] == "tracker"
    assert theo.elsewhere is None
    await theo.hass.async_block_till_done()
    assert theo.fl.member_info("theo")["app_backup_active"] is True and theo.sent[-1] == "request_location_update"


async def test_turning_it_on_while_owntracks_reports(theo):
    await theo.app(theo.phone, 3000)
    await theo.fl.async_set_app_backup("theo", theo.phone)
    await theo.hass.async_block_till_done()
    assert theo.last["lat"] == LAT and not theo.fl._app_active


async def test_an_older_spot_isnt_used(theo):
    await theo.app(theo.phone, 3000)
    await theo.wait(2)
    await theo.ot(0)
    await theo.wait(30)
    await theo.fl.async_set_app_backup("theo", theo.phone)
    assert theo.last["lat"] == LAT


async def test_the_same_spot_again_counts(theo):
    """Parked at the store: the app answers, and nothing about its state changes."""
    await theo.app(theo.phone, 3000, speed=15)
    await theo.ot(0, ago=-5)
    await theo.wait(20)
    await theo.app(theo.phone, 3000, speed=15)  # the same again, 20 minutes later
    at = int(theo.clock.now)
    assert theo.last["lat"] == LAT
    await theo.fl.async_set_app_backup("theo", theo.phone)
    assert theo.last["tst"] == at and theo.last["lat"] == pytest.approx(LAT + 3000 * NORTH)
    assert theo.last["vel"] == 0  # not the speed it had when it got there
    await theo.hass.async_block_till_done()
    await theo.wait(10)
    await theo.app(theo.phone, 3000, speed=15)
    assert theo.last["tst"] == int(theo.clock.now) and theo.last["vel"] == 0
    assert theo.fl.members["theo"]["mode"] != 2


async def test_backup_turned_on_after_a_restart(theo):
    await leaves(theo)
    at = int(theo.clock.now)
    await theo.wait(6)
    await theo.restart()
    assert theo.last["lat"] == LAT
    await theo.fl.async_set_app_backup("theo", theo.phone)
    assert theo.last["tst"] == at and theo.last["lat"] == pytest.approx(LAT + 3000 * NORTH)


async def test_nothing_is_asked_of_a_phone_for_the_warning(theo):
    """No extra battery use: following the app only listens."""
    theo.sent.clear()
    await theo.wait(1)
    before = len(theo.sent)
    await leaves(theo, quiet=10)
    await theo.wait(5)
    assert len(theo.sent) == before


# ---------- the card ----------

def test_in_every_language():
    card = (ROOT / "custom_components/clan_radar/frontend/clan-radar.js").read_text(encoding="utf-8")
    texts = [t for t in TEXTS if t in card or json.dumps(t)[1:-1] in card]
    assert len(texts) == len(TEXTS)
    names = ("Change source", "Backup when OwnTracks goes quiet", "Phones")
    files = sorted((ROOT / "custom_components/clan_radar/frontend/i18n").glob("*.json"))
    assert len(files) == 13
    for f in files:
        words = json.loads(f.read_text(encoding="utf-8"))
        for t in texts:
            assert words.get(t) and words[t] != t, (f.name, t)
            assert sorted(re.findall(r"\{\w+\}", words[t])) == sorted(re.findall(r"\{\w+\}", t)), (f.name, t)
            for n in names:
                assert n not in t or words[n] in words[t], (f.name, n)


TEXTS = (
    "{name} may be somewhere else: OwnTracks has gone quiet, and their Home Assistant app has a newer location.",
    "{name} may not be where the map shows",
    "OwnTracks on their phone went quiet, but their Home Assistant app sent a newer location somewhere else ({ago}). "
    "Ask them to open OwnTracks and leave it in the background.",
    "Or let that app fill in: Phones → {name} → Change source → Backup when OwnTracks goes quiet → their Home Assistant app.",
    "Open Change source",
    "Old location",
)
