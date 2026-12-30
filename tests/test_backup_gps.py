"""High accuracy GPS on a backup phone is switched off again, whatever happens in between (#223).

The Home Assistant app keeps it on until it's told to stop, and a parked phone then sends its location every few
seconds. Clan Radar only remembered in memory that it had switched it on.
"""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clan_radar.const import DOMAIN
from tests.test_sources import _setup

APP = "device_tracker.sams_phone"

ON = {"message": "command_high_accuracy_mode", "data": {"command": "turn_on"}}
OFF = {"message": "command_high_accuracy_mode", "data": {"command": "turn_off"}}
MIN = 60


async def _sam(hass, os_name):
    fl = await _setup(hass)
    await hass.async_add_executor_job(fl.db.delete_member, "sam")
    er.async_get(hass).async_get_or_create("device_tracker", "mobile_app", "sam_phone", suggested_object_id="sams_phone")
    hass.states.async_set(APP, "not_home", {"source_type": "gps", "latitude": 45.00, "longitude": -100.0, "gps_accuracy": 8})
    hass.states.async_set("person.sam", "not_home", {"device_trackers": ["device_tracker.clan_radar_sam", APP], "friendly_name": "Sam"})
    await fl.async_add_member("Sam", person="person.sam")
    sent = []
    hass.services.async_register("notify", "mobile_app_sams_phone", lambda call: sent.append(dict(call.data)))
    fl._app_target = lambda trk: ("mobile_app_sams_phone", os_name)
    return fl, sent


async def _ot(fl, ago, lat=45.00, lon=-100.0):
    await fl._add_point("sam", {"_type": "location", "tst": int(time.time() - ago), "lat": lat, "lon": lon, "t": "u"})


def _app(hass, lat, lon):
    hass.states.async_set(APP, "not_home", {"source_type": "gps", "latitude": lat, "longitude": lon, "gps_accuracy": 8, "speed": 12})


def _gps(sent):
    return [s["data"]["command"] for s in sent if s["message"] == "command_high_accuracy_mode"]


async def _filling_in(hass):
    """OwnTracks quiet for 20 minutes and the app somewhere else: the backup is on, with the GPS."""
    fl, sent = await _sam(hass, os_name="android")
    await fl.async_set_app_backup("sam", APP)
    await _ot(fl, 20 * MIN)
    _app(hass, 45.03, -100.0)
    await hass.async_block_till_done()
    assert sent[0] == ON and "sam" in fl._app_active
    return fl, sent


async def _later(hass, fl, minutes):
    """A round of the 30 second housekeeping, that many minutes from now."""
    real = time.time
    # No road service, and no crash check: the jump from the app's drive to standing still isn't what this is about.
    with patch("time.time", lambda: real() + minutes * MIN), patch.object(fl, "_maybe_drive_home"), \
            patch.object(fl.safety, "tick"):
        await fl.async_housekeeping()
        await hass.async_block_till_done()


async def _restart(hass, fl):
    """Home Assistant restarts: nothing is unloaded, everything in memory is gone, the saved file stays."""
    await fl.async_save()
    await fl.hass.async_add_executor_job(fl.db.close)
    with patch.object(type(fl.backup_gps), "async_unload", _nothing) if hasattr(fl, "backup_gps") else _same():
        assert await hass.config_entries.async_unload(fl.entry.entry_id)
    assert await hass.config_entries.async_setup(fl.entry.entry_id)
    await hass.async_block_till_done()
    new = hass.data[DOMAIN]
    new._app_target = fl._app_target
    return new


class _same:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


async def _nothing(self):
    pass


async def test_a_restart_does_not_leave_it_on(hass):
    fl, sent = await _filling_in(hass)
    new = await _restart(hass, fl)
    assert new is not fl and not new._app_active and _gps(sent) == ["turn_on"]
    await new._add_point("sam", {"_type": "location", "tst": int(time.time()), "lat": 45.03, "lon": -100.0, "t": "u"})
    await _later(hass, new, 4)
    assert _gps(sent) == ["turn_on", "turn_off"]
    await _later(hass, new, 5)
    await _later(hass, new, 30)
    assert _gps(sent) == ["turn_on", "turn_off"]  # once is enough


async def test_parked_at_a_saved_place_the_gps_rests_and_leaving_wakes_it(hass):
    fl, sent = await _filling_in(hass)
    home = {"source_type": "gps", "latitude": 45.05, "longitude": -100.0, "gps_accuracy": 8}
    hass.states.async_set(APP, "home", home)
    await _later(hass, fl, 1)
    assert _gps(sent) == ["turn_on"]  # may just be passing
    await _later(hass, fl, 6)
    assert _gps(sent) == ["turn_on", "turn_off"]
    assert "sam" in fl._app_active and fl.member_info("sam")["app_backup_active"]  # it keeps filling in

    real = time.time
    with patch("time.time", lambda: real() + 20 * MIN):
        hass.states.async_set(APP, "not_home", {**home, "latitude": 45.06})
        await hass.async_block_till_done()
    assert _gps(sent) == ["turn_on", "turn_off", "turn_on"]


async def test_a_phone_that_goes_quiet_at_home_never_gets_it(hass):
    fl, sent = await _sam(hass, os_name="android")
    await fl.async_set_app_backup("sam", APP)
    await _ot(fl, 40 * MIN)
    hass.states.async_set(APP, "home", hass.states.get(APP).attributes)
    fl._unreachable["sam"] = time.time() - 60
    await _later(hass, fl, 10)
    assert "sam" in fl._app_active and _gps(sent) == []
    assert [s["message"] for s in sent] == ["request_location_update"]


async def test_another_backup_phone_switches_the_old_one_off(hass):
    fl, sent = await _filling_in(hass)
    er.async_get(hass).async_get_or_create("device_tracker", "mobile_app", "sam_tablet", suggested_object_id="tablet")
    await fl.async_set_app_backup("sam", "device_tracker.tablet")
    await hass.async_block_till_done()
    assert _gps(sent) == ["turn_on", "turn_off"]


async def test_a_turn_off_that_did_not_get_through_is_tried_again(hass):
    fl, sent = await _filling_in(hass)
    down = [True]

    def _notify(call):
        if down[0]:
            raise HomeAssistantError("not connected")
        sent.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_sams_phone", _notify)
    await _ot(fl, -1, 45.031, -100.0)  # OwnTracks is back
    await hass.async_block_till_done()
    assert "sam" not in fl._app_active and _gps(sent) == ["turn_on"]
    down[0] = False
    await _later(hass, fl, 1)
    assert _gps(sent) == ["turn_on"]  # not every 30 seconds
    await _later(hass, fl, 6)
    assert _gps(sent) == ["turn_on", "turn_off"]


async def test_switching_clan_radar_off_switches_it_off(hass):
    fl, sent = await _filling_in(hass)
    assert await hass.config_entries.async_unload(fl.entry.entry_id)
    await hass.async_block_till_done()
    assert _gps(sent) == ["turn_on", "turn_off"]


async def test_a_phone_left_on_by_an_older_version_is_switched_off_once(hass):
    fl, sent = await _sam(hass, os_name="android")
    await fl.async_set_app_backup("sam", APP)
    await _ot(fl, 60 * MIN)
    await fl._add_point("sam", {"tst": int(time.time() - 30 * MIN), "lat": 45.0, "lon": -100.0, "t": "tracker"})
    await _ot(fl, 0)
    assert _gps(sent) == []
    await _later(hass, fl, 4)
    assert _gps(sent) == ["turn_off"]
    for later in (5, 20, 40):
        await _later(hass, fl, later)
    assert _gps(sent) == ["turn_off"]


@pytest.mark.parametrize(("os_name", "filled"), [("ios", True), ("android", False)])
async def test_phones_it_never_switched_on_are_left_alone(hass, os_name, filled):
    fl, sent = await _sam(hass, os_name=os_name)
    await fl.async_set_app_backup("sam", APP)
    if filled:
        await fl._add_point("sam", {"tst": int(time.time() - 30 * MIN), "lat": 45.0, "lon": -100.0, "t": "tracker"})
    await _ot(fl, 0)
    await _later(hass, fl, 4)
    assert _gps(sent) == []


async def test_filling_in_since_the_start_is_not_an_older_version(hass):
    """Someone at home the whole time never had it on: the one-time look must not send them a command."""
    fl, sent = await _sam(hass, os_name="android")
    await fl.async_set_app_backup("sam", APP)
    await fl._add_point("sam", {"tst": int(fl._started) + 1, "lat": 45.0, "lon": -100.0, "t": "tracker"})
    await _ot(fl, -2)
    await _later(hass, fl, 4)
    assert _gps(sent) == []


async def _with_sensor(hass, state):
    """The phone's own "High accuracy mode" sensor, on the same device as its tracker."""
    fl, sent = await _sam(hass, os_name="android")
    phone = MockConfigEntry(domain="mobile_app", data={"webhook_id": "abc"})
    phone.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=phone.entry_id, identifiers={("mobile_app", "abc")})
    reg = er.async_get(hass)
    reg.async_update_entity(APP, device_id=dev.id)
    ent = reg.async_get_or_create("binary_sensor", "mobile_app", "abc_high_accuracy_mode", device_id=dev.id,
                                  suggested_object_id="sams_phone_high_accuracy_mode")
    hass.states.async_set(ent.entity_id, state)
    await fl.async_set_app_backup("sam", APP)
    return fl, sent, ent.entity_id


async def test_someone_who_has_it_on_themselves_keeps_it(hass):
    fl, sent, _sensor = await _with_sensor(hass, "on")
    await _ot(fl, 20 * MIN)
    _app(hass, 45.03, -100.0)
    await hass.async_block_till_done()
    assert "sam" in fl._app_active and [s["message"] for s in sent] == ["request_location_update"]
    await _ot(fl, -1, 45.031, -100.0)
    await hass.async_block_till_done()
    assert "sam" not in fl._app_active and _gps(sent) == []


async def test_the_phone_still_says_on_so_it_is_told_again_but_not_forever(hass):
    fl, sent, sensor = await _with_sensor(hass, "off")
    await _ot(fl, 20 * MIN)
    _app(hass, 45.03, -100.0)
    await hass.async_block_till_done()
    hass.states.async_set(sensor, "on")
    await _ot(fl, -1, 45.031, -100.0)
    await hass.async_block_till_done()
    assert _gps(sent) == ["turn_on", "turn_off"]
    for later in (5, 11, 22, 33, 44, 55):
        await _later(hass, fl, later)
    assert _gps(sent) == ["turn_on", "turn_off", "turn_off", "turn_off"]


async def test_renaming_the_tracker_does_not_lose_the_phone(hass):
    fl, sent = await _filling_in(hass)
    er.async_get(hass).async_update_entity(APP, new_entity_id="device_tracker.renamed")
    await _ot(fl, -1, 45.031, -100.0)
    await hass.async_block_till_done()
    assert _gps(sent) == ["turn_on", "turn_off"]
