"""The help line under a timed alert says what that alert really does (0.9.8.15 and older).

"Hasn't arrived" showed the line written for "Hasn't left": it promised to skip weeks they're somewhere else, which is
exactly when it alerts. The alerts themselves run here in Home Assistant, so the words are held against what happens.
"""
from __future__ import annotations

from datetime import timedelta
import html
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .test_any_place import CARD, JO, SAM, _automation, _method

I18N = Path(__file__).parents[1] / "custom_components/clan_radar/frontend/i18n"
LEFT = ("It only alerts if they're actually at that place at that time, so weeks they're somewhere else are skipped on "
        "their own.")
ARRIVED = ("It alerts if they're not at that place at that time, even if they were there earlier or weren't going that "
           "day. Pick only the days you expect them there.")
SCHOOL, AWAY = (10.0, 10.0), (20.0, 20.0)
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def _hints(kind: str, words: dict | None = None) -> list[str]:
    """The help lines in the alert form the card draws, for one kind of alert."""
    js = """
const W = """ + json.dumps(words or {}) + """;
const tr = (s, v) => String(W[s] || s).replace(/\\{(\\w+)\\}/g, (m, k) => (v && k in v ? v[k] : m));
const esc = (s) => String(s ?? ''), ANY_PLACE = 'any', ANY_TYPES = ['arrive', 'leave', 'arrive_leave'];
const DAYS = ['mon', 'tue'], DAY_NAME = {mon: 'Mon', tue: 'Tue'};
class Card {
  _myPhones() { return [{svc: 'mobile_app_mom', name: 'Phone'}]; }
  _familyPhones() { return []; }
  _zones() { return [{id: 'zone.home', name: 'Home'}, {id: 'zone.school', name: 'School'}]; }
  _first() { return 'Sam'; }
  _isRemote() { return false; }
  _speedingText() { return '80 mph'; }
""" + _method("_alertFormHtml() {") + """
}
const c = new Card(); c._persons = ['person.sam']; c._hass = {states: {}};
c._form = {kind: 'alert', people: ['person.sam'], type: '""" + kind + """', zone: 'zone.school', time: '08:00', days: ['mon'], notify: []};
console.log(c._alertFormHtml());"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    return [html.unescape(h) for h in re.findall(r'<div class="hint">(.*?)</div>', out)]


def test_each_timed_alert_has_its_own_help_line():
    arrived, left = _hints("not_arrived"), _hints("not_left")
    assert ARRIVED in arrived and LEFT not in arrived
    assert LEFT in left and ARRIVED not in left
    for kind in ("arrive", "leave", "arrive_leave", "speeding"):
        assert not {LEFT, ARRIVED} & set(_hints(kind)), kind


def test_the_help_lines_are_in_every_language():
    files = sorted(I18N.glob("*.json"))
    assert len(files) == 13
    for f in files:
        words = json.loads(f.read_text(encoding="utf-8"))
        assert len({LEFT, ARRIVED, words.get(LEFT), words.get(ARRIVED)} - {None}) == 4, f.stem
        assert words[ARRIVED] in _hints("not_arrived", words), f.stem
        assert words[LEFT] in _hints("not_left", words), f.stem


async def _put(hass, who: str, at: tuple | None, state: str | None = None) -> None:
    """Someone is somewhere, the way Home Assistant shows it. The place keeps the list of who is there itself."""
    attrs = {"friendly_name": {SAM: "Sam Smith", JO: "Jo Jones"}[who]}
    if at:
        attrs.update(latitude=at[0], longitude=at[1], gps_accuracy=10)
    hass.states.async_set(who, state or ("School" if at == SCHOOL else "not_home"), attrs)
    await hass.async_block_till_done()  # the place updates its list of who is there just after


async def _start(hass, kind: str, people: list[str], days: int = 7) -> list:
    sent = async_mock_service(hass, "notify", "mobile_app_mom")
    assert await async_setup_component(hass, "zone", {"zone": [
        {"name": "School", "latitude": SCHOOL[0], "longitude": SCHOOL[1], "radius": 100}]})
    for p in (SAM, JO):
        await _put(hass, p, AWAY)
    assert await async_setup_component(hass, "automation", {"automation": [
        _automation(kind, people, "zone.school", days, "08:00")]})
    await hass.async_block_till_done()
    return sent


async def _until(hass, freezer, day: int, clock: str) -> None:
    """December 2026: the 7th is a Monday."""
    hour, minute = map(int, clock.split(":"))
    when = dt_util.now().replace(year=2026, month=12, day=day, hour=hour, minute=minute, second=0, microsecond=0)
    freezer.move_to(when)
    async_fire_time_changed(hass, when + timedelta(milliseconds=600))
    await hass.async_block_till_done()


@pytest.fixture
def monday(freezer):
    freezer.move_to("2026-12-07T08:00:00+00:00")  # Monday, before 8 in the morning in the test home
    return freezer


@pytest.mark.parametrize("people", [[SAM], [SAM, JO]], ids=["one", "several"])
async def test_hasnt_arrived_looks_once_at_that_time(hass, monday, people):
    sent = await _start(hass, "not_arrived", people)
    said = lambda: [c.data["message"].split(" yet")[0] for c in sent if c.data["message"].startswith("Sam")]  # noqa: E731
    want = "Sam hasn't arrived at School"

    await _put(hass, SAM, SCHOOL)
    await _until(hass, monday, 7, "07:59")
    await _until(hass, monday, 7, "08:00")
    assert said() == []  # there at that time: quiet
    await _put(hass, SAM, AWAY)
    await _until(hass, monday, 7, "12:00")
    assert said() == []  # leaving later that day says nothing

    await _put(hass, SAM, SCHOOL)
    await _until(hass, monday, 8, "07:30")
    await _put(hass, SAM, AWAY)
    await _until(hass, monday, 8, "08:00")
    assert said() == [want]  # there earlier, and left again

    await _until(hass, monday, 9, "08:00")
    assert said() == [want] * 2  # not going at all that day
    await _put(hass, SAM, SCHOOL)
    await _until(hass, monday, 9, "08:20")
    assert said() == [want] * 2  # late: no second message


@pytest.mark.parametrize("people", [[SAM], [SAM, JO]], ids=["one", "several"])
async def test_hasnt_arrived_only_on_the_picked_days(hass, monday, people):
    sent = await _start(hass, "not_arrived", people, days=5)
    for day in (12, 13):  # Saturday and Sunday
        await _until(hass, monday, day, "08:00")
    assert sent == []
    await _until(hass, monday, 14, "08:00")
    assert len(sent) == len(people)


@pytest.mark.parametrize("people", [[SAM], [SAM, JO]], ids=["one", "several"])
async def test_a_silent_phone_counts_where_it_was_last(hass, monday, people):
    sent = await _start(hass, "not_arrived", people)
    said = lambda: [c for c in sent if c.data["message"].startswith("Sam")]  # noqa: E731
    await _put(hass, SAM, SCHOOL)
    for day in (7, 8, 9):  # nothing heard for days: still at the place it was last seen
        await _until(hass, monday, day, "08:00")
    assert said() == []
    await _put(hass, SAM, None, "unknown")  # no place known at all counts as not there
    await _until(hass, monday, 10, "08:00")
    assert len(said()) == 1


@pytest.mark.parametrize("people", [[SAM], [SAM, JO]], ids=["one", "several"])
async def test_hasnt_left_still_skips_days_somewhere_else(hass, monday, people):
    sent = await _start(hass, "not_left", people)
    await _until(hass, monday, 7, "08:00")
    assert sent == []
    await _put(hass, SAM, SCHOOL)
    await _until(hass, monday, 8, "08:00")
    assert [c.data["message"].split(" yet")[0] for c in sent] == ["Sam hasn't left School"]
