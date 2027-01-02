"""The clan_radar.watch action tells whoever ran it that it's waiting for the phone."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized

from custom_components.clan_radar.const import DOMAIN, MODE_MOVE

from .test_access import _call, _client, family  # noqa: F401 - the same made-up family
from .test_home_updates import _Req
from .test_home_updates_iphone import home  # noqa: F401

ROOT = Path(__file__).parents[1]
WAIT = "Waiting for {name}'s phone."


async def watch(hass, member, minutes=20, **kw):
    return await hass.services.async_call(
        DOMAIN, "watch", {"member": member, "minutes": minutes}, blocking=True, return_response=True, **kw)


async def report(phone):
    """The phone sends where it is. Gives the modes it's told to go to, and how often it's asked for a new location."""
    body = {"_type": "location", "lat": 41.0, "lon": -102.0, "tst": int(phone.clock.now), "t": "u", "acc": 12, "batt": 80, "bs": 1}
    r = await phone.fl._handle_location_hook(phone.hass, phone.fl.members[phone.mid]["webhook_id"], _Req(body, phone.ua))
    await phone.hass.async_block_till_done()
    cmds = [c for c in json.loads(r.text) if c.get("_type") == "cmd"]
    modes = [c["configuration"]["monitoring"] for c in cmds if c["action"] == "setConfiguration"]
    return modes, sum(c["action"] == "reportLocation" for c in cmds)


async def test_a_phone_lying_still(hass, home):
    """It waits, says so, and is live once the phone has sent something."""
    phone = await home.add_phone(pick=None, app=False)
    await phone.wait(60)
    r = await watch(hass, "nana")
    assert r["waiting"] is True and r["message"].startswith(WAIT.format(name=home.members["nana"]["name"]))
    assert home.clock(phone.clock.now + 20 * 60) in r["message"]
    await phone.wait(5)
    assert (await watch(hass, "nana"))["waiting"] is True  # asked again: it still hasn't heard it
    assert await report(phone) == ([MODE_MOVE], 1)
    r = await watch(hass, "nana")
    assert r["waiting"] is False and "already live" in r["message"]


async def test_the_time_is_over_before_the_phone_hears_it(hass, home):
    """What the message says then: one new location, and not live."""
    phone = await home.add_phone(pick=None, app=False)
    await phone.wait(60)
    await watch(hass, "nana")
    await phone.wait(21)
    modes, asked = await report(phone)
    assert MODE_MOVE not in modes and asked == 1
    assert home.members["nana"]["mode"] != MODE_MOVE


async def test_live_but_gone_quiet(hass, home):
    phone = await home.add_phone(pick=None, app=False)
    await watch(hass, "nana")
    await report(phone)
    await phone.wait(5)
    assert (await watch(hass, "nana"))["waiting"] is True


async def test_not_connected_and_not_owntracks(hass, home):
    phone = await home.add_phone(pick=None, app=False)
    m = home.members["nana"]
    m["connected"] = False
    r = await watch(hass, "nana")
    assert r["waiting"] is True and "setup link" in r["message"]
    m.update(connected=True, source="device_tracker.nanas_tag")
    r = await watch(hass, "nana")
    assert r["waiting"] is False and "isn't located by OwnTracks" in r["message"]


async def test_who_can_run_it(hass, hass_admin_user, family):
    fl, kid = family
    with pytest.raises(Unauthorized):
        await watch(hass, "mom", context=Context(user_id=kid.id))
    assert "mom" not in fl.watch_until
    assert (await watch(hass, "mom", context=Context(user_id=hass_admin_user.id)))["waiting"] is True
    # Automations and scripts from before don't ask for a response, and go on as they did.
    await hass.services.async_call(DOMAIN, "watch", {"member": "dad"}, blocking=True)
    assert "dad" in fl.watch_until


async def test_the_way_developer_tools_run_it(hass, hass_ws_client, hass_admin_user, family):
    ws = await _client(hass, hass_ws_client, hass_admin_user)
    services = (await _call(ws, type="get_services"))["result"]
    assert services[DOMAIN]["watch"]["response"] == {"optional": True}
    r = await _call(ws, type="execute_script", sequence=[
        {"action": "clan_radar.watch", "data": {"member": "mom", "minutes": 20}, "response_variable": "service_result"},
        {"stop": "done", "response_variable": "service_result"}])
    assert r["success"], r
    assert r["result"]["response"]["waiting"] is True and "Mom" in r["result"]["response"]["message"]


def test_in_every_language():
    src = (ROOT / "custom_components/clan_radar/hub.py").read_text(encoding="utf-8")
    body = src[src.index("def watch_from_action"):src.index("def _reply")]
    texts = ["".join(re.findall(r'"([^"]*)"', t)) for t in re.findall(r'tr\(\s*((?:"[^"]*"\s*)+)', body)]
    assert len(texts) == 4
    for f in (ROOT / "custom_components/clan_radar/frontend/i18n").glob("*.json"):
        words = json.loads(f.read_text(encoding="utf-8"))
        for t in texts:
            assert words.get(t) and words[t] != t, (f.name, t)
            assert sorted(re.findall(r"\{\w+\}", words[t])) == sorted(re.findall(r"\{\w+\}", t)), (f.name, t)
