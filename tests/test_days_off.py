"""Days off for a place, like school holidays (0.9.9b33): "hasn't arrived" alerts stay quiet then, and only those.

The alerts are the automations the card really writes, run in Home Assistant against what Clan Radar saved.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.clan_radar import days_off
from custom_components.clan_radar.const import DOMAIN

from .test_any_place import CARD, SAM, _automation, _method

I18N = Path(__file__).parents[1] / "custom_components/clan_radar/frontend/i18n"
SCHOOL = "zone.school"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def _at(freezer, text: str) -> None:
    freezer.move_to(datetime.fromisoformat(text).replace(tzinfo=dt_util.get_default_time_zone()))


@pytest.fixture
async def fl(hass, freezer):
    _at(freezer, "2027-03-01T09:00")
    assert await async_setup_component(hass, "http", {})
    hass.states.async_set(SCHOOL, "0", {"friendly_name": "School", "latitude": 10, "longitude": 10, "radius": 100})
    hass.states.async_set(SAM, "not_home", {"friendly_name": "Sam Smith", "latitude": 20, "longitude": 20})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN]


async def _add(fl, name, start, end, entry_id=None, zone=SCHOOL):
    await days_off.async_save(fl, zone, days_off.clean(name, start, end), entry_id)


class Alert:
    """One alert's automation: `goes_off` is whether its conditions let it send at that moment."""

    def __init__(self, hass, freezer, sent):
        self.hass, self.freezer, self.sent = hass, freezer, sent

    async def goes_off(self, when: str) -> bool:
        _at(self.freezer, when)
        before, entity = len(self.sent), self.hass.states.async_entity_ids("automation")[0]
        await self.hass.services.async_call("automation", "trigger", {"entity_id": entity, "skip_condition": False}, blocking=True)
        await self.hass.async_block_till_done()
        return len(self.sent) > before


async def _alert(hass, freezer, kind="not_arrived", zone=SCHOOL) -> Alert:
    sent = async_mock_service(hass, "notify", "mobile_app_mom")
    auto = _automation(kind, [SAM], zone, time="08:00:00" if kind.startswith("not_") else None)
    assert await async_setup_component(hass, "automation", {"automation": [auto]})
    await hass.async_block_till_done()
    return Alert(hass, freezer, sent)


# ---------- the alerts ----------
@needs_node
async def test_quiet_on_whole_days_off_and_back_by_itself(hass, freezer, fl):
    alert = await _alert(hass, freezer)
    assert await alert.goes_off("2027-03-05T08:00")
    await _add(fl, "Spring break", "2027-03-08", "2027-03-12")
    assert await alert.goes_off("2027-03-07T23:59")
    assert not await alert.goes_off("2027-03-08T00:00")
    assert not await alert.goes_off("2027-03-12T08:00")  # the last day counts too
    assert not await alert.goes_off("2027-03-12T23:59")
    assert await alert.goes_off("2027-03-13T00:00")


@needs_node
async def test_a_late_start_only_covers_its_own_hours(hass, freezer, fl):
    alert = await _alert(hass, freezer)
    await _add(fl, "Late start", "2027-03-03T00:00", "2027-03-03T10:30")
    assert not await alert.goes_off("2027-03-03T08:00")
    assert not await alert.goes_off("2027-03-03T10:29")
    assert await alert.goes_off("2027-03-03T10:30")


@needs_node
async def test_the_clocks_going_forward_in_a_holiday(hass, freezer, fl):
    alert = await _alert(hass, freezer)
    await _add(fl, "", "2027-03-13", "2027-03-14")  # clocks go forward on the 14th
    assert not await alert.goes_off("2027-03-14T23:30")
    assert await alert.goes_off("2027-03-15T00:30")


@needs_node
@pytest.mark.parametrize("kind", ["arrive", "leave", "not_left"])
async def test_every_other_alert_for_the_place_carries_on(kind):
    assert "days_off" not in json.dumps(_automation(kind, [SAM], SCHOOL, time="08:00:00"))


@needs_node
async def test_another_places_day_off_changes_nothing(hass, freezer, fl):
    alert = await _alert(hass, freezer)
    hass.states.async_set("zone.pool", "0", {"friendly_name": "Pool", "latitude": 11, "longitude": 11, "radius": 100})
    await _add(fl, "", "2027-03-01", "2027-03-31", zone="zone.pool")
    assert await alert.goes_off("2027-03-08T08:00")


@needs_node
async def test_it_starts_and_ends_across_restarts(hass, freezer, fl):
    alert, entry = await _alert(hass, freezer), fl.entry
    await _add(fl, "Spring break", "2027-03-08", "2027-03-12")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await alert.goes_off("2027-03-08T08:00")  # Clan Radar isn't running: better one alert too many than none
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.data[DOMAIN] is not fl
    assert not await alert.goes_off("2027-03-08T08:01")  # started while it was off
    assert await hass.config_entries.async_unload(entry.entry_id)
    _at(freezer, "2027-03-13T07:00")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await alert.goes_off("2027-03-13T08:00")  # ended while it was off


# ---------- what's kept ----------
async def test_over_ones_go_away_and_names_stay_out_of_the_state(hass, freezer, fl):
    await _add(fl, "Dentist day for Sam", "2027-03-02", "2027-03-02")
    await _add(fl, "Spring break", "2027-03-08", "2027-03-12")
    state = hass.states.get(days_off.STATE)
    assert state.attributes["places"] == {SCHOOL: [{"start": "2027-03-02T00:00", "end": "2027-03-03T00:00"},
                                                   {"start": "2027-03-08T00:00", "end": "2027-03-13T00:00"}]}
    assert "Dentist" not in json.dumps(dict(state.attributes))
    _at(freezer, "2027-03-03T12:00")
    await fl.async_housekeeping()
    assert len(days_off.info(fl)[SCHOOL]) == 2  # still there to look at for a day
    _at(freezer, "2027-03-04T00:01")
    await fl.async_housekeeping()
    assert [e["name"] for e in days_off.info(fl)[SCHOOL]] == ["Spring break"]
    _at(freezer, "2027-03-14T00:01")
    await fl.async_housekeeping()
    assert days_off.info(fl) == {} and "days_off" not in fl.data and hass.states.get(days_off.STATE) is None


@pytest.mark.parametrize(("start", "end", "code"), [
    ("2027-03-08", "2027-03-07", "backwards"), ("2027-03-08T12:00", "2027-03-08T12:00", "backwards"),
    ("2027-02-01", "2027-02-28", "over"), ("2027-02-30", "2027-03-02", "bad_date"), ("soon", "2027-03-02", "bad_date"),
    ("9999-12-31", "9999-12-31", "bad_date"), ("2027-03-01", "2028-06-01", "too_long"),
])
async def test_dates_that_make_no_sense_are_refused(fl, start, end, code):
    with pytest.raises(days_off.Refused) as err:
        days_off.clean("x", start, end)
    assert err.value.code == code


async def test_set_change_and_remove_from_the_card_admins_only(hass, fl, hass_ws_client, hass_read_only_access_token):
    kid, admin = await hass_ws_client(hass, hass_read_only_access_token), await hass_ws_client(hass)

    async def ask(ws, **msg):
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    new = {"type": "clan_radar/days_off/set", "zone": SCHOOL, "name": "  Spring   break ", "start": "2027-03-08", "end": "2027-03-12"}
    assert (await ask(kid, **new))["error"]["code"] == "unauthorized"
    entry = (await ask(admin, **new))["result"]["days_off"][SCHOOL][0]
    assert entry["name"] == "Spring break"
    assert (await ask(admin, type="clan_radar/members"))["result"]["days_off"] == {SCHOOL: [entry]}
    assert (await ask(kid, type="clan_radar/members"))["result"]["days_off"] is None
    assert (await ask(admin, **{**new, "zone": "zone.nowhere"}))["error"]["code"] == "not_found"
    assert (await ask(admin, **{**new, "end": "2027-03-01"}))["error"]["code"] == "backwards"
    changed = (await ask(admin, **{**new, "entry": entry["id"], "end": "2027-03-15"}))["result"]["days_off"][SCHOOL]
    assert changed == [{**entry, "end": "2027-03-15"}]
    gone = {"type": "clan_radar/days_off/remove", "zone": SCHOOL, "entry": entry["id"]}
    assert (await ask(kid, **gone))["error"]["code"] == "unauthorized"
    assert (await ask(admin, **gone))["result"]["days_off"] == {}
    assert (await ask(admin, **{**new, "entry": entry["id"]}))["error"]["code"] == "gone"
    await ask(admin, **new)
    assert (await ask(admin, type="clan_radar/days_off/remove", zone=SCHOOL))["result"]["days_off"] == {}  # the place went


# ---------- alerts made before the update ----------
def _quiet(rules: dict, days: dict, fail: bool = False) -> dict:
    at = CARD.index("  const NOT_A_DAY_OFF = ")
    js = CARD[at:CARD.index("\n", at)] + """
const tr = (s, v) => s.replace(/\\{(\\w+)\\}/g, (m, k) => v[k]), alertErr = (e) => e.message;
class Card {
  _keepRule(id, cfg) { kept[id] = cfg; }
  _ruleText() { return 'x'; }
  _flashNow(t) { flash.push(t); }
""" + _method("async _quietRules() {") + """
}
const posts = [], kept = {}, flash = [], c = new Card();
c._hass = {callApi: async (m, u, b) => { posts.push([m, u, b]); if (""" + json.dumps(fail) + """) throw new Error('no'); }};
c._rules = """ + json.dumps(rules) + "; c._daysOff = " + json.dumps(days) + """;
(async () => { await c._quietRules(); await c._quietRules(); console.log(JSON.stringify({posts, kept, flash})); })();"""
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


@needs_node
def test_an_alert_from_before_gets_only_the_check_added():
    now = _automation("not_arrived", [SAM], SCHOOL, days=5, time="08:00:00")
    check = [c for c in now["conditions"] if "days_off" in json.dumps(c)]
    assert len(check) == 1
    rest = [c for c in now["conditions"] if c not in check]
    before = {**now, "conditions": rest, "alias": "In another parent's words"}
    older = {k: v for k, v in before.items() if k != "conditions"} | {"condition": rest}  # as Home Assistant kept it once
    rules = {"automation.a": {"id": "cr_a", "cfg": before}, "automation.b": {"id": "cr_b", "cfg": older},
             "automation.now": {"id": "cr_n", "cfg": now},
             "automation.home": {"id": "cr_h", "cfg": {**before, "variables": {"cr_rule": {**now["variables"]["cr_rule"], "zone": "zone.home"}}}},
             "automation.left": {"id": "cr_l", "cfg": _automation("not_left", [SAM], SCHOOL, time="08:00:00")}}
    out = _quiet(rules, {SCHOOL: [{"id": "1", "start": "2027-03-08", "end": "2027-03-12"}]})
    assert [p[1] for p in out["posts"]] == ["config/automation/config/cr_a", "config/automation/config/cr_b"]
    assert out["posts"][0][2] == {**before, "conditions": rest + check}
    assert out["posts"][1][2] == {**{k: v for k, v in before.items() if k != "conditions"}, "conditions": rest + check}
    assert sorted(out["kept"]) == ["cr_a", "cr_b"] and out["flash"] == []
    assert _quiet(rules, {})["posts"] == []  # no days off: nothing is touched
    failed = _quiet(rules, {SCHOOL: [{"id": "1", "start": "2027-03-08", "end": "2027-03-12"}]}, fail=True)
    assert len(failed["posts"]) == 2 and len(failed["flash"]) == 2 and failed["kept"] == {}  # said once, not over and over


def test_the_new_texts_are_in_every_language():
    texts = set()
    for start in ("_offText(zone", "_daysOffButton(zone", "_daysOffHtml(", "_dayOffFormHtml(", "async _dayOffSave(", "_onceHtml(",
                  "_onceFormHtml(", "async _onceSave("):
        at = CARD.index("\n    " + start)
        code = CARD[at:CARD.index("\n    }\n", at)]
        texts |= {a or b for a, b in re.findall(r"""tr\((?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""", code)}
    texts = {re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), t) for t in texts}
    assert len(texts) > 30
    files = sorted(I18N.glob("*.json"))
    assert len(files) == 13
    for f in files:
        words = json.loads(f.read_text(encoding="utf-8"))
        for text in texts:
            assert words.get(text, "").strip(), (f.stem, text)
            assert sorted(re.findall(r"\{\w+\}", words[text])) == sorted(re.findall(r"\{\w+\}", text)), (f.stem, text)
