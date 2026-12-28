"""0.9.9b32: a restart while a phone is still sending old points doesn't put someone who's home back on the road.

The person has two trackers: Clan Radar's own, and one from another app. Home Assistant's person goes with whichever
was written last, and a restart writes them all again."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time

from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import callback
import pytest

from custom_components.clan_radar import hub
from custom_components.clan_radar.const import DOMAIN

from .test_v086 import APP, AWAY, HOME, PERSON, _app, _point, _refresh, family  # noqa: F401 (a fixture)

FILE = "clan_radar.other_trackers"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def no_lookup(self, *_):
        return None

    monkeypatch.setattr(hub.ClanRadar, "_drive_home", no_lookup)  # nothing here may go online, after the restart either


async def _restart(hass, fl, app=None):
    """What a restart does to Clan Radar: everything in memory is gone, the files aren't. The app's tracker is
    brought back with a new time first, or it isn't there yet. Returns the new hub and what the person went through."""
    entry = fl.entry
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)  # Home Assistant stops
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.data.pop(f"{DOMAIN}_other_seen", None)
    if app:
        _app(hass, *app)
    else:
        hass.states.async_set(APP, "unavailable", {"restored": True})
    await hass.async_block_till_done()
    seen = []

    @callback
    def _watch(event):
        if event.data["entity_id"] == PERSON and (new := event.data["new_state"]):
            seen.append(new.state)

    hass.bus.async_listen("state_changed", _watch)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN], seen


@pytest.fixture
async def arrived(hass, family):  # noqa: F811
    """Home for ten minutes according to the other app; their phone still sends the drive from before that."""
    fl, mid, trk = family
    now = time.time()
    _app(hass, AWAY, "not_home")
    await _point(hass, fl, mid, AWAY, now - 1500)
    assert hass.states.get(PERSON).state == "not_home"
    _app(hass, (HOME[0] + 0.0001, HOME[1]), "home")
    await _point(hass, fl, mid, AWAY, now - 1400)
    assert hass.states.get(PERSON).state == "home" and fl.member_info(mid)["held"] is True
    return fl, mid, trk, now


async def test_a_restart_keeps_them_home(hass, arrived):
    fl, mid, trk, now = arrived
    fl, seen = await _restart(hass, fl, ((HOME[0] + 0.0001, HOME[1]), "home"))
    assert hass.states.get(PERSON).state == "home" and fl.member_info(mid)["held"] is True
    assert hass.states.get(trk).state == "unknown"  # the person skips that
    for i in range(5):  # the rest of the drive
        await _point(hass, fl, mid, AWAY, now - 1300 + i * 60)
    assert "not_home" not in seen and hass.states.get(PERSON).state == "home"
    await _point(hass, fl, mid, HOME, time.time() + 1)  # caught up
    assert hass.states.get(trk).state == "home" and hass.states.get(PERSON).state == "home"
    assert fl.member_info(mid)["held"] is False and "not_home" not in seen


async def test_also_when_the_other_app_comes_back_later(hass, arrived):
    fl, mid, trk, now = arrived
    fl, seen = await _restart(hass, fl)
    await _point(hass, fl, mid, AWAY, now - 1300)
    assert hass.states.get(trk).state == "unknown"
    _app(hass, (HOME[0] + 0.0001, HOME[1]), "home")
    await _refresh(hass, mid)
    await _point(hass, fl, mid, AWAY, now - 1200)
    assert "not_home" not in seen and hass.states.get(PERSON).state == "home"


async def test_reloading_clan_radar_keeps_them_home_too(hass, arrived):
    fl, mid, trk, _ = arrived
    seen = []
    hass.bus.async_listen("state_changed", callback(
        lambda e: seen.append(e.data["new_state"].state) if e.data["entity_id"] == PERSON and e.data["new_state"] else None))
    assert await hass.config_entries.async_reload(fl.entry.entry_id)
    await hass.async_block_till_done()
    await _refresh(hass, mid)
    assert "not_home" not in seen and hass.states.get(PERSON).state == "home"


async def test_an_older_tracker_holds_nobody_back(hass, family):  # noqa: F811
    """The other app last moved long ago (a tag left at home, an app that stopped). They're out, and stay out."""
    fl, mid, trk = family
    await _refresh(hass, mid)
    fl.other_seen[APP] = (*HOME, time.time() - 7200)
    await _point(hass, fl, mid, AWAY, time.time() - 600)
    assert hass.states.get(PERSON).state == "not_home"
    fl, seen = await _restart(hass, fl, (HOME, "home"))
    assert hass.states.get(trk).state == "not_home" and hass.states.get(PERSON).state == "not_home"
    assert fl.member_info(mid)["held"] is False
    _app(hass, HOME, "home")  # writes the same old spot once more, after ours
    await _refresh(hass, mid)
    assert hass.states.get(PERSON).state == "not_home"


async def test_a_tracker_that_never_comes_back_holds_nobody_for_long(hass, arrived, freezer):
    fl, mid, trk, now = arrived
    fl, _ = await _restart(hass, fl)
    await _refresh(hass, mid)
    assert hass.states.get(trk).state == "unknown"
    freezer.move_to(datetime.now(timezone.utc) + timedelta(seconds=310))
    await _refresh(hass, mid)
    assert hass.states.get(trk).state == "not_home" and fl.member_info(mid)["held"] is False


async def test_the_other_tracker_moved_while_home_assistant_was_off(hass, family):  # noqa: F811
    fl, mid, trk = family
    _app(hass, AWAY, "not_home")
    await _point(hass, fl, mid, AWAY, time.time() - 900)
    assert hass.states.get(PERSON).state == "not_home"
    fl, _ = await _restart(hass, fl, (HOME, "home"))
    await _point(hass, fl, mid, AWAY, time.time() - 800)
    assert hass.states.get(PERSON).state == "home" and fl.member_info(mid)["held"] is True


async def test_a_clan_gets_the_place_that_goes_with_the_pin(hass, family):  # noqa: F811
    """Their tracker is still "unknown", but the pin another home gets is at Home: not "away" there."""
    fl, mid, trk = family
    _app(hass, AWAY, "not_home")
    await _refresh(hass, mid)
    assert fl.member_info(mid)["held"] is True
    fl, _ = await _restart(hass, fl, (AWAY, "not_home"))
    assert hass.states.get(trk).state == "unknown"
    assert fl.clans._snap(mid)["place"] == "home"


async def test_only_what_is_needed_is_kept(hass, arrived, hass_storage):
    fl, mid, trk, _ = arrived
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert list(hass_storage[FILE]["data"]) == [APP]
    await fl.async_remove_member(mid)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert hass_storage[FILE]["data"] == {}


async def test_a_damaged_file_doesnt_stop_clan_radar(hass, arrived, hass_storage):
    fl, mid, _, _ = arrived
    for bad in ({APP: None, "device_tracker.x": ["a", 1, 2]}, ["odd"], {APP: [1, 2]}):
        hass.data.pop(f"{DOMAIN}_other_seen", None)
        assert await hass.config_entries.async_unload(fl.entry.entry_id)
        hass_storage[FILE] = {"version": 1, "minor_version": 1, "key": FILE, "data": bad}
        assert await hass.config_entries.async_setup(fl.entry.entry_id)
        await hass.async_block_till_done()
        fl = hass.data[DOMAIN]
        assert mid in fl.members


async def test_moving_all_day_is_saved_now_and_then(hass, family, monkeypatch):  # noqa: F811
    fl, mid, _ = family
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    asked = []
    monkeypatch.setattr(fl._other_store, "async_delay_save", lambda *a: asked.append(a))
    for i in range(20):
        _app(hass, (AWAY[0] + i / 100, AWAY[1]), "not_home")
        await _refresh(hass, mid)
    assert len(asked) == 1  # one is waiting; asking again would push it back every time
