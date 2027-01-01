"""One-time alerts (0.9.9b33): "tell me when Sam arrives at the airport", once, then the alert is gone."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
import re
import time

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.clan_radar import one_time
from custom_components.clan_radar.const import DOMAIN

SAM, JO = "person.sam", "person.jo"
AIRPORT = {"name": "Airport", "lat": 51.5, "lon": -0.1, "radius": 400}  # a made-up spot
AT, NEAR, AWAY = (51.5, -0.1), (51.5, -0.12), (51.9, -0.6)


class Home:
    def __init__(self, hass):
        self.hass, self.sent, self.fail, self.at = hass, [], False, 0

    @property
    def fl(self):
        return self.hass.data[DOMAIN]

    @property
    def alerts(self):
        return self.fl.data.get("one_time", [])

    def phone(self):
        async def _send(call):
            if self.fail:
                raise HomeAssistantError("no push")
            self.sent.append(call)

        self.hass.services.async_register("notify", "mobile_app_mom", _send)

    async def go(self, who, where, acc=10):
        self.at += 1  # so that every reading is a new one
        self.hass.states.async_set(who, "not_home", {"friendly_name": {SAM: "Sam Smith", JO: "Jo Jones"}[who], "n": self.at,
                                                    "latitude": where[0], "longitude": where[1], "gps_accuracy": acc})
        await self.hass.async_block_till_done(wait_background_tasks=True)

    async def later(self, seconds=61):
        async_fire_time_changed(self.hass, dt_util.utcnow() + timedelta(seconds=seconds))
        await self.hass.async_block_till_done(wait_background_tasks=True)

    async def make(self, people=(SAM,), kind="arrive", spot=AIRPORT, zone=None, until=None, alert_id=None, **more):
        await self.fl.one_time.async_set({
            "owner": "u", "people": list(people), "type": kind, "spot": None if zone else spot, "zone": zone,
            "subs": {"u": ["mobile_app_mom"]}, "until": until or int(time.time()) + 86400, "open": "/map", "lang": "en", **more}, alert_id)

    @property
    def texts(self):
        return [c.data["message"] for c in self.sent]

    async def restart(self, meanwhile=None):
        entry = self.fl.entry
        assert await self.hass.config_entries.async_unload(entry.entry_id)
        if meanwhile:
            await meanwhile()
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def home(hass):
    assert await async_setup_component(hass, "http", {})
    hass.states.async_set("zone.school", "0", {"friendly_name": "School", "latitude": 51.5, "longitude": -0.1, "radius": 200})
    h = Home(hass)
    h.phone()
    await h.go(SAM, AWAY)
    await h.go(JO, AWAY)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return h


async def test_it_goes_off_once_then_its_gone(home, hass):
    zones = hass.states.async_entity_ids("zone")
    await home.make()
    assert hass.states.async_entity_ids("zone") == zones  # the spot is no saved place
    await home.go(SAM, AT)
    assert home.sent == []  # could still be driving past
    await home.later()
    assert home.texts == ["Sam arrived at Airport"] and home.alerts == [] and "one_time" not in home.fl.data
    data = home.sent[0].data["data"]
    assert len(data["tag"].encode()) <= 64 and data["url"] == "/map"
    # From Sam, with a picture, like every other alert.
    assert home.sent[0].data["title"] == "Sam" and data["icon_url"] == home.fl.icon_url()
    await home.go(SAM, AWAY)
    await home.go(SAM, AT)
    await home.later()
    assert len(home.sent) == 1


async def test_driving_past_or_one_stray_reading_doesnt_use_it_up(home):
    await home.make()
    await home.go(SAM, AT)
    await home.go(SAM, AWAY)
    await home.later()
    await home.go(SAM, AT, acc=5000)  # that vague says nothing
    await home.later()
    assert home.sent == [] and len(home.alerts) == 1


async def test_leaving_and_already_there(home):
    await home.go(SAM, AT)
    await home.make(kind="leave", zone="zone.school")
    await home.make()  # arrives, and Sam is there already
    await home.later()
    assert home.sent == []
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == ["Sam left School"]
    await home.go(SAM, AT)
    await home.later()
    assert home.texts == ["Sam left School", "Sam arrived at Airport"] and home.alerts == []


@pytest.mark.parametrize(("home_name", "want"), [
    ("Our house", "Sam left Our house"),
    ("Home", "Sam left Home"),
    ("", "Sam left Home"),
])
async def test_alerts_for_home_use_its_name(home, hass, home_name, want):
    hass.states.async_set("zone.home", "0", {"friendly_name": home_name, "latitude": AT[0], "longitude": AT[1], "radius": 200})
    await home.go(SAM, AT)
    await home.make(kind="leave", zone="zone.home")
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == [want]


async def test_alerts_for_home_use_the_address_to_show_when_zone_has_no_name(home, hass):
    hass.states.async_set("zone.home", "0", {"friendly_name": "Home", "latitude": AT[0], "longitude": AT[1], "radius": 200})
    home.fl.data["places"] = {"zone.home": {"address": "Maple House"}}
    await home.go(SAM, AT)
    await home.make(kind="leave", zone="zone.home")
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == ["Sam left Maple House"]


async def test_home_zone_name_wins_over_address_to_show(home, hass):
    hass.states.async_set("zone.home", "0", {"friendly_name": "Our house", "latitude": AT[0], "longitude": AT[1], "radius": 200})
    home.fl.data["places"] = {"zone.home": {"address": "Maple House"}}
    await home.go(SAM, AT)
    await home.make(kind="leave", zone="zone.home")
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == ["Sam left Our house"]


async def test_home_alerts_are_translated_when_zone_home_has_no_name(home, hass):
    hass.states.async_set("zone.home", "0", {"friendly_name": "Home", "latitude": AT[0], "longitude": AT[1], "radius": 200})
    await home.go(SAM, AT)
    await home.make(kind="leave", zone="zone.home", lang="de")
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == ["Sam hat Zuhause verlassen"]


async def test_leaving_a_place_theyre_not_at_yet(home):
    await home.make(kind="leave")
    await home.go(SAM, AT)
    await home.later()
    assert home.sent == []
    await home.go(SAM, AWAY)
    await home.later()
    assert home.texts == ["Sam left Airport"]


async def test_several_people_each_set_it_off_once(home):
    await home.go(JO, AT)  # already there
    await home.make(people=(SAM, JO))
    await home.go(SAM, AT)
    await home.later()
    assert home.texts == ["Sam arrived at Airport"] and home.alerts[0]["done"] == [SAM]
    await home.go(SAM, AWAY)
    await home.go(SAM, AT)
    await home.later()
    assert len(home.sent) == 1
    await home.go(JO, AWAY)
    await home.later()
    await home.go(JO, AT)
    await home.later()
    assert home.texts == ["Sam arrived at Airport", "Jo arrived at Airport"] and home.alerts == []


async def test_an_arrival_during_a_restart_counts_once(home):
    await home.make()
    await home.restart(lambda: home.go(SAM, AT))
    await home.later()
    assert home.texts == ["Sam arrived at Airport"]
    await home.restart()
    await home.later()
    assert len(home.sent) == 1 and home.alerts == []


async def test_a_restart_while_it_makes_sure(home):
    await home.make()
    await home.go(SAM, AT)
    await home.restart()
    await home.later()
    assert home.texts == ["Sam arrived at Airport"]


async def test_after_a_restart_it_waits_for_the_phone(home, hass):
    await home.make()
    await home.restart()
    hass.services.async_remove("notify", "mobile_app_mom")  # the phones' own actions come later than Clan Radar
    await home.go(SAM, AT)
    await home.later()
    assert home.sent == [] and home.alerts[0]["due"] == [SAM]
    await home.restart()
    home.phone()
    await home.fl.async_housekeeping()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert home.texts == ["Sam arrived at Airport"] and home.alerts == []


async def test_a_message_nobody_got_is_tried_again(home, hass):
    await home.make()
    home.fail = True
    await home.go(SAM, AT)
    await home.later()
    assert len(home.alerts) == 1
    home.fail = False
    await home.fl.async_housekeeping()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert home.texts == ["Sam arrived at Airport"] and home.alerts == []


async def test_it_goes_away_silently_when_nothing_happens(home):
    now = int(time.time())
    await home.make(until=now + 3600)
    await home.fl.one_time.async_tick(now + 3599)
    assert len(home.alerts) == 1
    await home.fl.one_time.async_tick(now + 3601)
    assert home.alerts == [] and home.sent == []


async def test_changing_one(home):
    await home.make(people=(SAM, JO))
    await home.go(SAM, AT)
    await home.later()
    alert = home.alerts[0]
    await home.make(people=(SAM, JO), alert_id=alert["id"], until=int(time.time()) + 99999)  # just longer: Sam stays done
    assert home.alerts[0]["done"] == [SAM] and home.alerts[0]["id"] == alert["id"]
    await home.make(people=(SAM, JO), alert_id=alert["id"], spot={**AIRPORT, "lat": NEAR[0], "lon": NEAR[1], "name": "Station"})
    assert home.alerts[0]["done"] == []
    await home.go(SAM, NEAR)
    await home.later()
    assert home.texts == ["Sam arrived at Airport", "Sam arrived at Station"]


async def test_two_changes_at_once_keep_both(home):
    await asyncio.gather(home.make(), home.make(people=(JO,)))
    assert sorted(a["people"][0] for a in home.alerts) == [JO, SAM]


async def test_from_the_card_admins_only(home, hass, hass_ws_client, hass_read_only_access_token):
    kid, admin = await hass_ws_client(hass, hass_read_only_access_token), await hass_ws_client(hass)

    async def ask(ws, **msg):
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    until = int(time.time()) + 86400
    new = {"type": "clan_radar/one_time/set", "people": [SAM], "alert": "arrive", "spot": AIRPORT, "subs": {"u": ["mobile_app_mom"]},
           "until": until, "open": "/map", "lang": "en"}
    assert (await ask(kid, **new))["error"]["code"] == "unauthorized"
    alert = (await ask(admin, **new))["result"]["one_time"][0]
    assert alert["spot"] == AIRPORT and alert["until"] == until and "there" not in alert
    assert (await ask(admin, type="clan_radar/members"))["result"]["one_time"] == [alert]
    assert (await ask(kid, type="clan_radar/members"))["result"]["one_time"] is None
    for bad, code in (({"until": 5}, "over"), ({"subs": {}}, "no_phone"), ({"zone": "zone.school"}, "no_place"),
                      ({"spot": None, "zone": "zone.nowhere"}, "no_place"), ({"alert_id": "x"}, "gone"),
                      ({"open": "//elsewhere.example"}, "invalid_format"), ({"alert": "speeding"}, "invalid_format")):
        assert (await ask(admin, **{**new, **bad}))["error"]["code"] == code, bad
    other = {"type": "clan_radar/one_time/phones", "alert_id": alert["id"], "phones": ["mobile_app_dad"]}
    assert (await ask(kid, **other))["error"]["code"] == "unauthorized"
    subs = (await ask(admin, **other))["result"]["one_time"][0]["subs"]
    assert len(subs) == 2 and ["mobile_app_dad"] in subs.values()
    assert (await ask(admin, **{**other, "phones": []}))["result"]["one_time"][0]["subs"] == {"u": ["mobile_app_mom"]}
    gone = {"type": "clan_radar/one_time/remove", "alert_id": alert["id"]}
    assert (await ask(kid, **gone))["error"]["code"] == "unauthorized"
    assert (await ask(admin, **gone))["result"]["one_time"] == []


async def test_tags_fit_on_an_iphone_however_long_the_name(home):
    alert = {"id": "a" * 12, "type": one_time.ARRIVE, "spot": AIRPORT, "zone": None, "lang": "en"}
    tags = {home.fl.one_time._message(alert, "person.the_" + "very_" * 12 + who)["data"]["tag"] for who in ("sam", "jo")}
    assert len(tags) == 2 and all(len(t.encode()) <= 64 for t in tags)


def test_no_command_calls_a_field_id():
    """Home Assistant numbers every message in "id", so a command with a field of that name refuses all of them."""
    source = (Path(__file__).parents[1] / "custom_components" / "clan_radar" / "websocket_api.py").read_text()
    commands = re.findall(r"websocket_command\(\{\n(.*?)\n\}\)", source, re.S)
    assert len(commands) > 20
    assert [c for c in commands if re.search(r'^    vol\.\w+\("id"', c, re.M)] == []
