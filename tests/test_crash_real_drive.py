"""The crash check only counts a stop after a real drive.

A phone lying at home sent one wrong GPS speed (105 km/h) with a good accuracy, then a normal one. That looked
like a crash: 1.3 g, then "still stopped" a minute later. A real crash leaves the phone somewhere it wasn't half
a minute before, however short the drive was and however seldom the phone reports.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from custom_components.clan_radar import safety
from tests.test_access import _setup

T0 = 1_800_000_000
LAT, LON = 10.0, 20.0
M = 1 / 111_195            # one metre north, in degrees


class Phone:
    """What a phone sent: seconds, metres north of home, km/h and accuracy."""

    def __init__(self) -> None:
        self.pts: list[dict] = []

    def at(self, t: float, m: float, kmh: float | None, acc: float = 12) -> "Phone":
        self.pts.append({"tst": T0 + t, "lat": LAT + m * M, "lon": LON, "acc": acc, "vel": kmh})
        return self

    def parked(self, start: int, end: int, step: int, m: float = 0, acc: float = 12) -> "Phone":
        """Lying still: GPS wanders a few metres either way."""
        for n, t in enumerate(range(start, end, step)):
            self.at(t, m + (4, -3, 0, 6, -5)[n % 5], 0, acc)
        return self

    def drive(self, start: int, end: int, step: int, kmh: float, m: float = 0) -> "Phone":
        for t in range(start, end, step):
            self.at(t, m + (t - start) * kmh / 3.6, kmh)
        return self

    def crash(self, after: int = 2, slide: float = 12, kmh: float = 0) -> "Phone":
        """`after` seconds later it has stopped, a little further on."""
        last = self.pts[-1]
        self.pts.append({**last, "tst": last["tst"] + after, "lat": last["lat"] + slide * M, "vel": kmh})
        return self


def crashed(phone: Phone, held: int = 0) -> bool:
    """Send the points one by one; the first `held` are from before a restart (sure readings of the stay)."""
    fl = SimpleNamespace(
        hass=SimpleNamespace(bus=SimpleNamespace(async_listen=lambda *a: None)), members={"dad": {}},
        _mph=lambda p: p["vel"] / 1.609344 if (p.get("vel") or 0) > 0 else 0.0,
    )
    watch, recent = safety.CrashWatch(fl), []
    for p in phone.pts[held:]:
        prev = recent[-1] if recent else None
        recent.append(p)
        watch.on_point("dad", prev, p, [*phone.pts[:held], *recent])
        if "dad" in watch.cases:
            return True
    return False


# ----- nobody was driving -----
def test_one_wrong_speed_at_home():
    # As reported: parked for hours with a report now and then, then 4, 105 and 4 km/h within seconds.
    p = Phone().parked(0, 4 * 3600, 1800).at(4 * 3600, 5, 4).at(4 * 3600 + 2, 9, 105).at(4 * 3600 + 4, 3, 4)
    assert not crashed(p)


def test_a_wrong_speed_right_after_a_long_silence():
    p = Phone().parked(0, 4 * 3600, 1800).at(4 * 3600, 9, 105).at(4 * 3600 + 2, 3, 4)
    assert not crashed(p)


def test_a_wrong_speed_with_a_jump_in_position():
    p = Phone().parked(0, 3600, 600).at(3600, 60, 105).at(3602, 95, 105).at(3604, 2, 0)
    assert not crashed(p)
    p = Phone().parked(0, 300, 2).at(300, 70, 105).at(302, 72, 0)   # and it stays where it jumped to
    assert not crashed(p)


def test_a_wrong_speed_on_an_iphone_that_said_speed_unknown():
    p = Phone().parked(0, 300, 2)
    for q in p.pts:
        q["vel"] = -1
    assert not crashed(p.at(300, 70, 105).at(302, 72, -1))


def test_a_few_wrong_speeds_in_a_row_while_live():
    p = Phone().parked(0, 300, 2).at(300, 4, 105).at(302, 8, 98).at(304, 3, 101).at(306, 0, 0)
    assert not crashed(p)


def test_a_wrong_speed_that_builds_up_while_the_phone_lies_still():
    p = Phone().parked(0, 300, 2).at(302, 4, 30).at(304, 8, 65).at(306, 3, 95).at(308, 0, 0)
    assert not crashed(p)


def test_a_wrong_speed_a_minute_after_getting_home():
    p = Phone().drive(0, 120, 2, 50, m=-1700).parked(125, 185, 2).at(185, 4, 105).at(187, 2, 0)
    assert not crashed(p)


def test_a_wrong_speed_after_a_restart():
    # Only the stay's sure readings are known then, the newest of them an hour old.
    p = Phone().parked(0, 4 * 3600, 1800).at(5 * 3600, 5, 105).at(5 * 3600 + 2, 3, 0)
    assert not crashed(p, held=8)


# ----- real crashes: still asked about -----
@pytest.mark.parametrize("after", [1, 2, 3])
def test_a_crash_at_speed(after):
    assert crashed(Phone().drive(0, 600, 2, 100).crash(after))


def test_a_crash_just_after_pulling_away_from_a_light():
    p = Phone().parked(0, 60, 2, m=500)
    for t, m, kmh in ((60, 502, 8), (62, 509, 18), (64, 522, 30), (66, 542, 42)):
        p.at(t, m, kmh)
    assert crashed(p.crash(1, slide=6))


def test_a_crash_just_after_leaving_home():
    # Parked all night with a report now and then; the first readings of the drive are already at speed.
    p = Phone().parked(0, 8 * 3600, 3600)
    assert crashed(p.at(8 * 3600, 150, 45).at(8 * 3600 + 2, 176, 50).crash(1))
    # ...or it only got one reading out before it.
    p = Phone().parked(0, 8 * 3600, 3600)
    assert crashed(p.at(8 * 3600, 150, 45).crash(1))


def test_a_crash_after_a_restart_mid_drive():
    p = Phone().parked(0, 4 * 3600, 1800).drive(4 * 3600 + 300, 4 * 3600 + 310, 2, 60, m=2000).crash(1)
    assert crashed(p, held=8)


def test_a_crash_on_a_phone_that_reports_seldom():
    assert crashed(Phone().drive(0, 600, 35, 90).crash(2, slide=20))


def test_a_crash_after_a_tunnel():
    assert crashed(Phone().drive(0, 300, 2, 90).at(420, 10_500, 90).crash())


def test_a_crash_with_a_wrong_zero_just_before_it():
    p = Phone().drive(0, 100, 2, 80).at(100, 2222, 0)
    p.pts = [q for q in p.pts if q["tst"] <= T0 + 98]
    p.at(100, 2222, -1).at(102, 2266, 80).crash()   # speed unknown for a moment
    assert crashed(p)
    p = Phone().drive(0, 100, 2, 80).at(100, 2222, 3).at(105, 2333, 80).crash()
    assert crashed(p)


def test_a_crash_on_an_iphone_that_left_with_speed_unknown():
    p = Phone().parked(0, 60, 2)
    for t, m, kmh in ((60, 3, -1), (62, 12, -1), (64, 27, -1), (66, 48, 45), (68, 74, 50)):
        p.at(t, m, kmh)
    assert crashed(p.crash(1))


def test_a_crash_with_a_middling_accuracy():
    p = Phone().drive(0, 60, 2, 60)
    for q in p.pts:
        q["acc"] = 38
    assert crashed(p.crash(1))


def test_a_crash_with_nothing_known_before_it():
    assert crashed(Phone().at(0, 0, 80).crash())


# ----- through the hub, as a phone sends them -----
async def _send(fl, ago, m, kmh, acc=12):
    await fl._add_point("dad", {"tst": int(time.time()) - ago, "lat": LAT + m * M, "lon": LON, "acc": acc, "vel": kmh, "t": "u"})


async def test_hub_tells_a_wrong_speed_from_a_crash(hass):
    fl = await _setup(hass)
    for ago in range(58, 8, -10):
        await _send(fl, ago, 3, 0)
    await _send(fl, 6, 8, 4)
    await _send(fl, 4, 10, 105)
    await _send(fl, 2, 4, 4)
    assert "dad" not in fl.safety.cases

    fl._recent["dad"].clear()
    fl._held_spots.pop("dad", None)
    for ago in range(40, 0, -4):   # the last one two seconds before the stop
        await _send(fl, ago, 5000 - ago * 25, 90)
    await _send(fl, 2, 4910, 0)
    assert fl.safety.cases["dad"]["stage"] == "watch"


async def test_hub_uses_what_it_knew_before_a_restart(hass):
    fl = await _setup(hass)
    old = {"tst": int(time.time()) - 3 * 3600, "lat": LAT, "lon": LON, "acc": 10, "vel": 0}
    fl._held_spots["dad"] = [old]
    await _send(fl, 4, 10, 105)
    await _send(fl, 2, 4, 0)
    assert "dad" not in fl.safety.cases
