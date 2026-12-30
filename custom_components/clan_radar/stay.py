"""Where someone is staying and since when, worked out from their saved points.

"At School since 8:00 AM" has to stay true until they leave: through hours of silence (a phone that isn't moving
has nothing to report), walks around the building, a GPS blip and a Home Assistant restart. So the arrival time
comes from the points themselves, never from when a status happened to change.

Pure Python: no Home Assistant here.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

from .const import DRIVING_MPH

KMH_TO_MPH = 0.621371
SPOT_M = 150        # away from saved places: this close to where they arrived is still the same place
ACC_MAX_M = 200     # ...plus how unsure the phone is, up to this much
BLIP_S = 5 * 60     # gone and back within this, without driving: they never left
GOOD_ACC_M = 50     # readings less sure than this don't say where someone is on their own
STILL_MPH = 3       # slower than this counts as parked, not moving
READ_ROWS = 1000    # points read at a time when working it out again
REST_S = 0.005      # a breath between those, so a long history never keeps Home Assistant itself waiting
MARK_S = 6 * 3600   # how far apart the kept copies are (see StayTracker.copy)


@dataclass(frozen=True, slots=True)
class Zone:
    """A saved place."""

    id: str
    lat: float
    lon: float
    radius: float


@dataclass(slots=True)
class Stay:
    """One place someone is at. zone is None away from saved places."""

    zone: str | None
    lat: float
    lon: float
    since: int
    last: int


def meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12_742_000 * math.asin(math.sqrt(h))


def zone_at(p: dict[str, Any], zones: Iterable[Zone]) -> str | None:
    """The saved place a point is in, by Home Assistant's own rule (closest centre, accuracy counted in)."""
    best: tuple[float, float, str] | None = None
    for z in zones:
        d = meters(p["lat"], p["lon"], z.lat, z.lon)
        if d - z.radius < (p.get("acc") or 0) and (best is None or (d, z.radius) < best[:2]):
            best = (d, z.radius, z.id)
    return best[2] if best else None


class StayTracker:
    """Feed it one person's points, oldest first; `now` is where they are and since when."""

    def __init__(self) -> None:
        self.now: Stay | None = None
        self._before: Stay | None = None  # where they were just before, in case this turns out to be a blip
        self._left = 0                    # when they were first seen somewhere else
        self._drove = False               # they've been at driving speed since then: really left
        self._doubt: dict[str, Any] | None = None  # one rough reading somewhere else, waiting for a second

    def add(self, p: dict[str, Any], zones: Iterable[Zone]) -> None:
        zone, tst = zone_at(p, zones), int(p["tst"])
        driving = (p.get("vel") or 0) * KMH_TO_MPH >= DRIVING_MPH
        cur, before = self.now, self._before
        if cur is not None and tst <= cur.last:
            return
        if cur is not None and self._same(cur, p, zone, driving):
            cur.last = tst
            self._doubt = None  # readings agree with the stay again: the rough one was nothing
            return
        if cur is not None and (p.get("acc") is None or (p.get("acc") or 0) > GOOD_ACC_M) \
                and (p.get("vel") or 0) * KMH_TO_MPH < STILL_MPH \
                and not (before is not None and self._same(before, p, zone, driving)):
            # One rough, still reading never ends a stay: a parked phone's first fix as it wakes can be a
            # cell/wifi-scan guess kilometres off with a zero speed, home again within seconds (#233). A real
            # departure is a burst: it ends the stay when a second rough reading also lands somewhere else, or
            # as soon as any reading is sure or moving. One that fits where they were before is no doubt at all:
            # it's a homecoming, and the blip logic below decides.
            if self._doubt is None or tst == self._doubt["tst"]:
                self._doubt = p
                cur.last = tst  # the stay is still current; the tracker has seen through this reading
                return
        self._doubt = None
        self._drove = self._drove or driving
        recent = before is not None and tst - self._left <= BLIP_S
        if recent and not self._drove and self._same(before, p, zone, driving):
            before.last = tst
            self.now, self._before = before, None
            return
        if not recent or self._drove or cur.last - cur.since > BLIP_S:
            self._before, self._left, self._drove = cur, tst, driving
        self.now = Stay(zone, p["lat"], p["lon"], tst, tst)

    @property
    def last(self) -> int:
        """The newest point it has seen."""
        return self.now.last if self.now else 0

    def copy(self) -> StayTracker:
        """As it is now, to go on from later. A point that comes in late then only needs what came after a copy from
        before it, not the whole month again (#223)."""
        t = StayTracker()
        t.now, t._before = self.now and replace(self.now), self._before and replace(self._before)
        t._left, t._drove, t._doubt = self._left, self._drove, self._doubt
        return t

    @staticmethod
    def _same(s: Stay, p: dict[str, Any], zone: str | None, driving: bool) -> bool:
        if s.zone or zone:
            return s.zone == zone
        # Not at a saved place: near where they arrived. Driving past isn't staying.
        return not driving and meters(s.lat, s.lon, p["lat"], p["lon"]) <= SPOT_M + min(p.get("acc") or 0, ACC_MAX_M)


def replay(points: Iterable[dict[str, Any]], zones: Iterable[Zone]) -> StayTracker:
    """Work it out again from saved points."""
    zones, t = list(zones), StayTracker()
    for p in points:
        t.add(p, zones)
    return t


def work_out(
    read: Callable[[int, int, int], list[dict[str, Any]]], zones: Iterable[Zone], start: int, end: int,
    go_on: StayTracker | None = None, stop: Callable[[], bool] = lambda: False,
) -> tuple[StayTracker, list[StayTracker]] | None:
    """The same as replay, for a history of any length: a bit at a time, resting in between, and it can be stopped
    (then there is no answer). `read(start, end, limit)` gives saved points, oldest first. `go_on` is a copy to go on
    from. Also returns the copies it kept on the way."""
    zones, t, marks = list(zones), go_on.copy() if go_on else StayTracker(), []
    if go_on:
        start = max(start, go_on.last + 1)
    marked = t.last
    while not stop():
        points = read(start, end, READ_ROWS)
        for p in points:
            if t.last and p["tst"] - marked >= MARK_S:
                marks.append(t.copy())
                marked = t.last
            t.add(p, zones)
        if len(points) < READ_ROWS:
            return t, marks
        start = points[-1]["tst"] + 1
        time.sleep(REST_S)
    return None
