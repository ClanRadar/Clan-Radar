"""The Phones list tells when a phone has gone quiet or doesn't tell its battery, and what a tracker's integration is
called (found by a tester: a phone silent for 4.5 hours looked fine, and a Life360 person had no source at all)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockModule, mock_integration

from homeassistant.helpers import entity_registry as er

from tests.test_sources import _call, _setup, _ws

FRONTEND = Path(__file__).parent.parent / "custom_components" / "clan_radar" / "frontend"
JS = (FRONTEND / "clan-radar.js").read_text(encoding="utf-8")
NEW = ("Source: {source}", "No report for {time}", "No battery data",
       "{name} was put on the map automatically, because {source} already locates them in Home Assistant.")
HOUR = 3600


async def _phone(hass, platform, hours_ago, **msg):
    """Someone whose OwnTracks last reported that long ago, on a Home Assistant that has been running for days."""
    fl = await _setup(hass)
    m = await fl.async_add_member("Nana")
    m.update(connected=True, platform=platform)
    fl._started = time.time() - 3 * 24 * HOUR
    await _report(fl, hours_ago, **msg)
    return fl


async def _report(fl, hours_ago, **msg):
    tst = int(time.time() - hours_ago * HOUR)
    msg = {"_type": "location", "tst": tst, "lat": 10.0, "lon": 20.0, "batt": 80, **msg}
    assert await fl._add_point("nana", {k: v for k, v in msg.items() if v is not None})
    fl.last["nana"]["received"] = tst


async def test_a_silent_android_phone_is_noted(hass):
    fl = await _phone(hass, "android", 4.5)
    info = fl.member_info("nana")
    assert info["silent_hours"] == 4
    assert (info["status"], info["quiet"]) == ("stationary", None)  # only a note: the map doesn't change


@pytest.mark.parametrize(("platform", "hours", "note"), [
    ("android", 0.3, None), ("android", 2.9, None), ("android", 3.1, 3),
    ("ios", 9, None), ("ios", 13, 13),            # an iPhone can be quiet all night
    (None, 9, None), (None, 13, 13),              # not known yet which kind: only what's quiet for both
])
async def test_normal_quiet_is_not_noted(hass, platform, hours, note):
    fl = await _phone(hass, platform, hours)
    assert fl.member_info("nana")["silent_hours"] == note


async def test_a_phone_that_checks_in_without_a_new_position_is_not_silent(hass, hass_client_no_auth):
    """A parked phone can send the same position again: nothing to save, but it's there."""
    fl = await _phone(hass, "android", 6)
    assert fl.member_info("nana")["silent_hours"] == 6
    client = await hass_client_no_auth()
    same = {"_type": "location", "tst": fl.last["nana"]["tst"], "lat": 10.0, "lon": 20.0, "batt": 80}
    assert (await client.post(f"/api/webhook/{fl.members['nana']['webhook_id']}", json=same)).status == 200
    assert fl.member_info("nana")["silent_hours"] is None


async def test_after_a_restart_it_waits_for_the_phone_to_check_in(hass):
    fl = await _phone(hass, "android", 6)
    fl._started = time.time() - 10 * 60
    assert fl.member_info("nana")["silent_hours"] is None
    fl._started = time.time() - 2 * HOUR
    assert fl.member_info("nana")["silent_hours"] == 6


async def test_the_home_assistant_app_counts_as_hearing_from_the_phone(hass):
    fl = await _phone(hass, "android", 6)
    fl._companion = lambda m: ("mobile_app_nana", time.time() - 600, None, None)
    assert fl.member_info("nana")["silent_hours"] is None


async def test_other_sources_go_by_their_own_pace(hass):
    fl = await _phone(hass, "android", 6)
    m = fl.members["nana"]
    m.update(source="device_tracker.nana_google", source_kind="google")
    assert fl.member_info("nana")["silent_hours"] is None
    fl.last["nana"]["tst"] -= 8 * HOUR
    assert fl.member_info("nana")["silent_hours"] == 14
    m.update(source="device_tracker.car", source_kind="other")   # a parked car's tracker only changes when it moves
    info = fl.member_info("nana")
    assert info["silent_hours"] is None and info["no_battery"] is False


async def test_no_battery_data(hass):
    fl = await _phone(hass, "android", 5, batt=None)
    assert fl.member_info("nana")["no_battery"] is True
    await _report(fl, 1)
    assert fl.member_info("nana")["no_battery"] is False
    await _report(fl, 0.5, batt=None)               # one message without it, like an arrival
    assert fl.member_info("nana")["no_battery"] is False
    fl.last["nana"]["tst"] += 4 * HOUR              # still nothing hours of reports later
    assert fl.member_info("nana")["no_battery"] is True
    fl._companion = lambda m: ("mobile_app_nana", time.time(), 55, time.time())
    assert fl.member_info("nana")["no_battery"] is False   # the Home Assistant app knows


async def test_battery_is_remembered_over_a_restart(hass):
    fl = await _phone(hass, "android", 1)
    await _report(fl, 0.5, batt=None)
    assert await hass.config_entries.async_reload(fl.entry.entry_id)
    await hass.async_block_till_done()
    fl = hass.data["clan_radar"]
    assert fl.last["nana"]["batt"] is None and fl.member_info("nana")["no_battery"] is False


async def test_integrations_go_by_their_own_name(hass, hass_ws_client, hass_admin_user):
    fl = await _setup(hass)
    mock_integration(hass, MockModule("life360", partial_manifest={"name": "Life360"}), built_in=False)
    reg = er.async_get(hass)
    trk = reg.async_get_or_create("device_tracker", "life360", "pop", suggested_object_id="life360_pop").entity_id
    gone = reg.async_get_or_create("device_tracker", "not_there_anymore", "pop", suggested_object_id="old_pop").entity_id
    unused = reg.async_get_or_create("device_tracker", "nobodys", "x").entity_id
    hass.states.async_set(trk, "home", {"source_type": "gps", "latitude": 10.0, "longitude": 20.0})
    hass.states.async_set("person.pop", "home", {"device_trackers": [trk, gone, "device_tracker.by_hand"], "source": trk})
    ws = await _ws(hass, hass_ws_client, hass_admin_user)
    names = (await _call(ws, type="clan_radar/members"))["result"]["source_names"]
    assert names == {"life360": "Life360"} and unused and fl


def _fn(name: str) -> str:
    start = JS.index(f"\n    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_card_says_who_locates_them():
    script = f"""
      const SRC = {{ owntracks: 'OwnTracks', google: 'Google Maps', app: 'Home Assistant app', other: 'Other tracker' }}, WEB_PORTAL = false;
      class C {{ {_fn('_srcName')} {_fn('_autoSource')} {_fn('_trackerName')} {_fn('_trackerKind')} {_fn('_trk')} {_fn('_flMemberOf')} }}
      const c = new C(), at = {{ latitude: 1, longitude: 2 }};
      const P = 'person.pop', T = 'device_tracker.life360_pop', O = 'device_tracker.clan_radar_nana';
      c._srcNames = {{ life360: 'Life360' }}; c._fl = [{{ id: 'nana', person: 'person.nana' }}];
      c._hass = {{ entities: {{ [T]: {{ platform: 'life360' }}, 'device_tracker.x': {{ platform: 'xyz' }}, 'device_tracker.app': {{ platform: 'mobile_app' }} }}, states: {{
        [P]: {{ attributes: {{ ...at, source: T }} }}, [T]: {{ attributes: at }}, [O]: {{ attributes: {{ ...at, member_id: 'nana' }} }}, 'device_tracker.app': {{ attributes: at }},
        'person.nana': {{ attributes: {{ ...at, source: O }} }}, 'person.sis': {{ attributes: {{ ...at, source: 'device_tracker.app' }} }}, 'person.nowhere': {{ attributes: {{ device_trackers: [T] }} }} }} }};
      const out = [c._srcName(T, 'other'), c._srcName('device_tracker.x', 'other'), c._srcName('device_tracker.none', 'other'), c._srcName('', 'google'),
        ...[P, 'person.nana', 'person.sis', 'person.nowhere', T].map((p) => c._autoSource(p))];
      c._hass.entities = undefined; out.push(c._srcName(T, 'other'));
      console.log(JSON.stringify(out));"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out == ["Life360", "Other tracker", "Other tracker", "Google Maps",
                   "Life360", None, "Home Assistant app", None, None, "Other tracker"]


def test_the_new_texts_are_in_every_language():
    files = list((FRONTEND / "i18n").glob("*.json"))
    assert len(files) == 13
    for text in NEW:
        assert f"'{text}'" in JS or f'"{text}"' in JS, text
        for f in files:
            got = json.loads(f.read_text(encoding="utf-8")).get(text)
            assert got and sorted(re.findall(r"{\w+}", got)) == sorted(re.findall(r"{\w+}", text)), (f.name, text)
