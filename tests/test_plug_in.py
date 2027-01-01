"""One check-in when an iPhone is plugged in, sent by a shortcut: through the Home Assistant app or through OwnTracks."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from .test_home_updates import ANDROID, _count, _run, needs_node
from .test_home_updates_iphone import home  # noqa: F401 - the same made-up family
from .test_iphone_at_home import _no_lookup

ROOT = Path(__file__).parents[1]
STEADY = {"bs": 2, "conn": "w"}


async def restart(hass, fl, phone):
    assert await hass.config_entries.async_reload(fl.entry.entry_id)
    await hass.async_block_till_done()
    fl = phone.fl = hass.data["clan_radar"]
    fl._drive_home = _no_lookup
    return fl


async def send_now(phone, **msg):
    """OwnTracks' Send Now on an iPhone lying still: the last location it knew, old time and all."""
    return await phone.post(**{**phone.sent, "t": "u", "created_at": int(phone.clock.now), **STEADY, **msg})


# ---------- the Home Assistant app ----------

async def test_the_app_by_itself_at_home(home):
    """Never asked, and it still counts: location, battery level and last heard."""
    phone = await home.add_phone(pick=30)
    assert await phone.wait(5) == 0
    await phone.answer(north=4, batt=33)
    assert phone.last["tst"] == int(phone.clock.now) and phone.last["vel"] == 0
    assert home.battery("nana")[0] == 33 and home.status("nana")["age"] < 2
    assert await phone.wait(29) == 0 and await phone.wait(1) == 1  # and the next question waits for it


async def test_the_app_again_and_again(home):
    """Plugged in and out a few times: every one is fine, and nothing starts."""
    phone = await home.add_phone(pick=30)
    await phone.wait(5)
    for n in range(5):
        phone.clock.later(0.05)
        await phone.answer(north=n, batt=30 + n)
    assert home.battery("nana")[0] == 34 and await _count(home, "nana") == 6
    assert home.motion("nana") in (None, "stop") and home.members["nana"]["mode"] != "move"


@pytest.mark.parametrize("north, acc", [(5000, 10), (160, 400)])
async def test_the_app_away_or_too_rough(home, north, acc):
    phone = await home.add_phone(pick=30)
    await phone.wait(5)
    tst = phone.last["tst"]
    await phone.answer(north=north, acc=acc, batt=33)
    assert phone.last["tst"] == tst and phone.last["lat"] == 41.0 and await _count(home, "nana") == 1


async def test_the_app_while_they_are_away(home):
    """Away from home OwnTracks says where they are."""
    phone = await home.add_phone(pick=30, north=5000)
    await phone.wait(5)
    await phone.answer(north=5003)
    assert await _count(home, "nana") == 1


async def test_the_app_of_someone_not_picked(home):
    phone = await home.add_phone(pick=None)
    await phone.wait(5)
    await phone.answer(north=4)
    assert await _count(home, "nana") == 1


async def test_the_app_after_a_restart(home, hass):
    """An old position brought back by the start isn't a check-in. A real one afterwards is."""
    phone = await home.add_phone(pick=30)
    await phone.wait(5)
    fl = await restart(hass, home, phone)
    await fl.async_housekeeping()
    tst = phone.last["tst"]
    await phone.answer(north=5)
    assert phone.last["tst"] == tst
    await phone.wait(4)
    await phone.answer(north=6, batt=44)
    assert phone.last["tst"] == int(phone.clock.now) and fl.battery("nana")[0] == 44


# ---------- OwnTracks ----------

@pytest.mark.parametrize("north", [0, 5000])
async def test_owntracks_by_itself(home, north):
    """At home and away, without the Home Assistant app and without being picked."""
    phone = await home.add_phone(app=False, pick=None, north=north)
    await phone.wait(14 * 60, step=15)
    if north:
        assert home.member_info("nana")["silent_hours"] == 14 and home.status("nana")["quiet"] == "no_signal"
    await send_now(phone, batt=37)
    info = home.member_info("nana")
    assert home.battery("nana") == (37, True) and info["check_in"] == int(phone.clock.now) and info["silent_hours"] is None
    assert home.status("nana")["status"] != "no_signal" and home.status("nana")["quiet"] is None
    assert home.status("nana")["checked"] == int(phone.clock.now)
    assert phone.last["tst"] == phone.sent["tst"] and await _count(home, "nana") == 1  # the location is as old as it was
    await phone.wait(13 * 60, step=15)
    assert home.member_info("nana")["silent_hours"] == (13 if north else None)  # and then it counts from the check-in


async def test_owntracks_again_and_again_and_late(home):
    phone = await home.add_phone(app=False, pick=None)
    await phone.wait(60, step=15)
    first = int(phone.clock.now)
    for n in range(4):
        phone.clock.later(0.05)
        await send_now(phone, batt=40 + n)
    assert home.battery("nana")[0] == 43
    await send_now(phone, batt=12, created_at=first)  # held back on the phone: older than what's known
    assert home.battery("nana")[0] == 43


async def test_owntracks_over_a_restart(home, hass):
    phone = await home.add_phone(app=False, pick=None, batt=70)
    await phone.wait(60, step=15)
    await send_now(phone, batt=37)
    fl = await restart(hass, home, phone)
    assert fl.battery("nana") == (37, True) and fl.status("nana")["checked"] == int(phone.clock.now)
    phone.clock.later(30)
    await send_now(phone, batt=52)
    assert fl.battery("nana") == (52, True)
    phone.clock.later(30)
    await phone.at(3, trig="t", batt=49, bs=1)  # a newer report wins again
    assert fl.battery("nana") == (49, False)


async def test_a_location_clan_radar_never_got(home):
    """It can also hold a newer spot than the last report, with the speed of back then."""
    phone = await home.add_phone(app=False, pick=None)
    phone.clock.later(10)
    phone.sent = {**phone.sent, "tst": int(phone.clock.now), "lat": 41.00003}
    phone.clock.later(120)
    await send_now(phone, batt=37, vel=60)
    assert phone.last["tst"] == phone.sent["tst"] and phone.last["vel"] == 0 and home.battery("nana") == (37, True)
    assert home._iphone_at_home("nana") and home.members["nana"]["mode"] != "move"


async def test_android_stays_as_it_was(home):
    phone = await home.add_phone(ua=ANDROID, app=False, pick=None)
    phone.clock.later(60)
    await send_now(phone, batt=37)
    assert "check_in" not in home.members["nana"] and home.battery("nana")[0] == 80


@pytest.mark.parametrize("bs, said", [(1, "phone_dead"), (2, "no_signal")])
async def test_nearly_empty_but_charging(home, bs, said):
    """Plugged in at 3% and then quiet says nothing about the battery being empty."""
    phone = await home.add_phone(app=False, pick=None, north=5000, batt=3, bs=bs)
    await phone.wait(13 * 60, step=15)
    assert home.status("nana")["quiet"] == said


# ---------- the steps ----------

def _beta():
    return "b" in json.loads((ROOT / "custom_components/clan_radar/manifest.json").read_text())["version"]


@needs_node
def test_the_steps_are_in_settings_and_the_guide():
    r = _run("""
      c._foldHtml = (k, t, _s, body) => `<h4 id="${k}">${t}</h4>` + body();
      const admin = c._plugInHtml(); c.admin = false; return { admin, kid: c._plugInHtml() };""")
    guide = re.sub(r"\s+", " ", (ROOT / "docs/more-updates-at-home.md").read_text(encoding="utf-8"))
    names = ["Shortcuts", "Update location", "Update sensors", "Charger", "Is Connected", "Run Immediately", "Allow Running When Locked",
             "New Blank Automation"]
    if _beta():
        names += ["Allow Intent Control", "Send Now", "Intent Auth Key"]
    for name in names:
        assert f"<b>{name}</b>" in r["admin"] and f"<b>{name}</b>" in r["kid"] and f"**{name}**" in guide, name
    assert "picked above" in r["admin"] and "picked above" not in r["kid"]
    assert ("openPlugOt" in r["admin"]) is ("still being tested" in guide) is _beta()
    assert "undefined" not in r["admin"] and "{" not in r["admin"]


def test_they_are_in_every_language():
    card = (ROOT / "custom_components/clan_radar/frontend/clan-radar.js").read_text(encoding="utf-8")
    part = card[card.index("    _plugInHtml() {") : card.index("    _walksHtml() {")]
    said = [json.loads(x) for x in re.findall(r'tr\(("(?:[^"\\]|\\.)*")', part)]
    assert len(said) >= 17
    for f in (ROOT / "custom_components/clan_radar/frontend/i18n").glob("*.json"):
        words = json.loads(f.read_text(encoding="utf-8"))
        assert not [x for x in said if x not in words], f.stem

