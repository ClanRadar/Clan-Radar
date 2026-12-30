"""A long history never keeps Clan Radar from starting (#223).

Everyone's last 30 days were read and gone through before the map could show. With phones that report every few seconds
that took minutes, Home Assistant gave up on it, and since the phones' connections stayed behind, the next try ended in
"Handler is already defined!".
"""

from __future__ import annotations

import asyncio
import random
import threading
import time

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clan_radar import hub, stay
from custom_components.clan_radar.const import DOMAIN
from custom_components.clan_radar.db import PointDB

LAT, LON = 40.0, -80.0
M = 1 / 111_320          # one metre of latitude, in degrees
DAY = 86400
WAIT = 10                # seconds a test waits at most for something that should just happen
PEOPLE = ("ann", "ben", "cleo")


def row(tst, north=0.0, east=0.0, acc=10, vel=0):
    return {"tst": int(tst), "lat": LAT + north * M, "lon": LON + east * M, "acc": acc, "vel": vel, "batt": 80,
            "received": int(tst), "backfilled": 0}


def life(rng: random.Random, start: int, end: int, step: int = 240) -> list[dict]:
    """Made-up days: long stays at a few spots, drives in between, rough readings, short blips and silences."""
    out, t = [], start
    spots = [(0, 0), (3000, 0), (0, 5000), (-2500, 2500), (90, 40)]
    here = spots[0]
    while t < end:
        until = t + rng.choice([600, 3600, 5 * 3600, 9 * 3600])
        while t < min(until, end):
            what = rng.random()
            if what < 0.03:
                out.append(row(t, here[0] + rng.uniform(-900, 900), here[1] + rng.uniform(-900, 900), acc=rng.choice([60, 300, 900])))
            elif what < 0.05:
                out.append(row(t, here[0] + 400, here[1], acc=8, vel=rng.choice([0, 4])))
            else:
                out.append(row(t, here[0] + rng.gauss(0, 8), here[1] + rng.gauss(0, 8), acc=rng.choice([5, 12, 20, 45, 70, None])))
            t += rng.choice([step // 4, step, step, step * 3, step * 20])
        there = rng.choice(spots)
        for i in range(1, 6):
            if t >= end:
                break
            out.append(row(t, here[0] + (there[0] - here[0]) * i / 6, here[1] + (there[1] - here[1]) * i / 6, vel=60))
            t += 60
        here = there
    return out


ZONES = [stay.Zone("zone.home", LAT, LON, 100), stay.Zone("zone.school", LAT + 3000 * M, LON, 120)]


def same(a: stay.StayTracker, b: stay.StayTracker) -> bool:
    def doubt(t):   # a live reading says more (battery and so on) than what's read back for this
        return t._doubt and {k: t._doubt.get(k) for k in ("tst", "lat", "lon", "acc", "vel")}

    return doubt(a) == doubt(b) and all(getattr(a, k) == getattr(b, k) for k in ("now", "_before", "_left", "_drove"))


def reader(points):
    return lambda start, end, limit: [p for p in points if start <= p["tst"] <= end][:limit]


# ---------- the same answer as going through all of it at once ----------
@pytest.mark.parametrize("seed", range(12))
def test_bit_by_bit_gives_the_same_answer(monkeypatch, seed):
    monkeypatch.setattr(stay, "REST_S", 0)
    monkeypatch.setattr(stay, "READ_ROWS", random.Random(seed).choice([1, 7, 100, 1000]))
    pts = life(random.Random(seed), 1_000_000, 1_000_000 + 8 * DAY)
    whole = stay.replay(pts, ZONES)
    t, marks = stay.work_out(reader(pts), ZONES, 0, 9_999_999_999)
    assert same(t, whole) and len(marks) >= 8
    for mark in marks:   # going on from any copy too, and the copy itself stays as it was
        before = mark.copy()
        assert same(stay.work_out(reader(pts), ZONES, 0, 9_999_999_999, mark)[0], whole)
        assert same(mark, before)
        assert same(mark, stay.replay([p for p in pts if p["tst"] <= mark.last], ZONES))


def test_it_can_be_stopped():
    pts = [row(1000 + i) for i in range(5000)]
    read = []

    def slowly(start, end, limit):
        read.append(start)
        return reader(pts)(start, end, limit)

    assert stay.work_out(slowly, ZONES, 0, 9_999_999, stop=lambda: len(read) >= 2) is None
    assert len(read) == 2


# ---------- in Home Assistant ----------
@pytest.fixture
async def home(hass, monkeypatch):
    """Three people with a long history. QUICK_POINTS is small here, so that a few days already count as long."""
    monkeypatch.setattr(hub, "QUICK_POINTS", 50, raising=False)
    for c in ("http", "zone"):
        assert await async_setup_component(hass, c, {})
    for z in ZONES:
        hass.states.async_set(z.id, "0", {"latitude": z.lat, "longitude": z.lon, "radius": z.radius, "passive": False})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    fl = hass.data[DOMAIN]
    for name in PEOPLE:
        await fl.async_add_member(name.title())
        await hass.async_add_executor_job(fl.db.delete_member, name)
    return entry


async def _fill(hass, end_ago=3600, days=12):
    fl, now = hass.data[DOMAIN], int(time.time())
    for i, name in enumerate(PEOPLE):
        pts = life(random.Random(i), now - days * DAY, now - end_ago - 9 * 3600)
        # the last nine hours at one spot, longer than the quick look goes back, and a rough reading to end with
        pts += [row(t, 3000 + (t % 7), t % 5, acc=9) for t in range(now - end_ago - 9 * 3600, now - end_ago, 120)]
        pts.append(row(now - end_ago, 3000 + 260, 0, acc=70))
        await hass.async_add_executor_job(fl.db.add_many, name, pts)


def _hooks(hass, fl):
    return [m["webhook_id"] for m in fl.members.values() if m["webhook_id"] in hass.data["webhook"]]


async def _expected(hass, fl, mid):
    """Everything saved, gone through at once: how it was done until 0.9.8.23."""
    now = int(time.time())
    pts = await hass.async_add_executor_job(fl.db.driving_points, mid, now - 30 * DAY, now + 60)
    return stay.replay(pts, fl._stay_zones)


class Gate:
    """Holds up everyone who reads a history until it's opened."""

    def __init__(self, monkeypatch, name="driving_points"):
        self.open, self.waiting, self.asked = threading.Event(), threading.Event(), []
        real = getattr(PointDB, name)

        def read(db, *args, **kw):
            self.asked.append(args)
            self.waiting.set()
            assert self.open.wait(60)
            return real(db, *args, **kw)

        monkeypatch.setattr(PointDB, name, read)

    async def reached(self, hass):
        assert await hass.async_add_executor_job(self.waiting.wait, WAIT)


@pytest.fixture
def gate(monkeypatch):
    gates = []

    def make(*args):
        gates.append(Gate(monkeypatch, *args))
        return gates[-1]

    yield make
    for g in gates:
        g.open.set()


async def test_the_map_is_there_before_the_long_history_is(hass, home, gate):
    await _fill(hass)
    g = gate()
    reload = hass.async_create_background_task(hass.config_entries.async_reload(home.entry_id), "reload")
    done, _ = await asyncio.wait([reload], timeout=WAIT)
    assert done, "it waited for the whole history"
    assert home.state is ConfigEntryState.LOADED
    fl = hass.data[DOMAIN]
    assert len(_hooks(hass, fl)) == 3
    await g.reached(hass)
    for name in PEOPLE:
        # everyone is on the map, steady: the rough reading they end with doesn't move them, from the first moment on
        st = hass.states.get(f"device_tracker.clan_radar_{name}")
        assert st.attributes["gps_accuracy"] <= 15 and abs(st.attributes["latitude"] - LAT - 3000 * M) < 10 * M
        assert fl.status(name)["since"] is None   # nothing yet, not something wrong
    g.open.set()
    await fl._refresh_stays()
    for name in PEOPLE:
        whole = await _expected(hass, fl, name)
        assert same(fl._stays[name], whole) and fl.status(name)["since"] == whole.now.since


async def test_a_phone_is_answered_and_saved_during_it(hass, home, gate):
    await _fill(hass)
    g = gate()
    done, _ = await asyncio.wait(
        [hass.async_create_background_task(hass.config_entries.async_reload(home.entry_id), "reload")], timeout=WAIT)
    assert done
    await g.reached(hass)
    fl, now = hass.data[DOMAIN], int(time.time())

    class Req:
        headers = {"User-Agent": "OwnTracks/1 Android"}

        def __init__(self, tst, north):
            self.msg = {"_type": "location", "tst": tst, "lat": LAT + north * M, "lon": LON, "acc": 10, "vel": 0}

        async def json(self):
            return self.msg

    for name in PEOPLE:
        # two late ones and three newer than everything, while the long history is being read
        for tst, north in ((now - 5 * DAY + 7, 0), (now - 7200 + 7, 3000), (now - 900, 0), (now - 600, 5), (now - 5, 3)):
            async with asyncio.timeout(WAIT):
                answer = await fl._handle_location_hook(hass, fl.members[name]["webhook_id"], Req(tst, north))
            assert answer.content_type == "application/json"
        assert fl.last[name]["tst"] == now - 5
    g.open.set()
    await fl._refresh_stays()
    await fl._refresh_stays()   # the next round, for the late ones
    for name in PEOPLE:
        rows = await hass.async_add_executor_job(fl.db.track, name, now - 5 * DAY + 7, now)
        assert {now - 5 * DAY + 7, now - 7200 + 7, now - 900, now - 600, now - 5} <= {r[0] for r in rows}
        assert same(fl._stays[name], await _expected(hass, fl, name))
        assert fl.status(name)["since"] == now - 900


@pytest.mark.parametrize("where", ["last_battery", "latest_checkin_ids", "newest_points"])
async def test_a_start_that_was_cancelled_can_be_done_again(hass, home, gate, monkeypatch, where):
    await _fill(hass)
    if not hasattr(PointDB, where):
        where = "driving_points"
    with monkeypatch.context() as broken:
        g = Gate(broken, where)
        try:
            start = hass.async_create_background_task(hass.config_entries.async_reload(home.entry_id), "reload")
            await g.reached(hass)
            start.cancel()   # Home Assistant's own time limit does this
            await asyncio.sleep(0.05)
        finally:
            g.open.set()
        with pytest.raises(asyncio.CancelledError):
            await start
    assert home.state is ConfigEntryState.SETUP_ERROR and DOMAIN not in hass.data
    assert not [h for h, v in hass.data["webhook"].items() if v["domain"] == DOMAIN]
    assert await hass.config_entries.async_reload(home.entry_id)
    assert home.state is ConfigEntryState.LOADED
    assert len(_hooks(hass, hass.data[DOMAIN])) == 3


@pytest.mark.parametrize("where", ["_listen_sources", "_save"])
async def test_a_start_that_failed_can_be_done_again(hass, home, monkeypatch, where):
    def fail(self):
        raise OSError("disk full")

    with monkeypatch.context() as broken:
        broken.setattr(hub.ClanRadar, where, fail)
        assert not await hass.config_entries.async_reload(home.entry_id)
    assert home.state is ConfigEntryState.SETUP_ERROR
    assert not [h for h, v in hass.data["webhook"].items() if v["domain"] == DOMAIN]
    assert await hass.config_entries.async_reload(home.entry_id)
    assert len(_hooks(hass, hass.data[DOMAIN])) == 3


async def test_cancelled_with_everyone_already_on_the_map(hass, home, monkeypatch):
    """The latest it can happen: the entities are there already, and have to go too."""
    import custom_components.clan_radar as clan_radar

    reached = asyncio.Event()

    async def forever(*_a, **_k):
        reached.set()
        await asyncio.Event().wait()

    with monkeypatch.context() as broken:
        broken.setattr(clan_radar, "async_offer", forever)
        start = hass.async_create_background_task(hass.config_entries.async_reload(home.entry_id), "reload")
        async with asyncio.timeout(WAIT):
            await reached.wait()
        start.cancel()
        with pytest.raises(asyncio.CancelledError):
            await start
    assert not [h for h, v in hass.data["webhook"].items() if v["domain"] == DOMAIN]
    assert await hass.config_entries.async_reload(home.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.clan_radar_ann") is not None
    assert len(_hooks(hass, hass.data[DOMAIN])) == 3


async def test_switched_off_and_restarted_in_the_middle_of_it(hass, home, monkeypatch):
    await _fill(hass)
    monkeypatch.setattr(stay, "READ_ROWS", 20)   # many short bits
    assert await hass.config_entries.async_reload(home.entry_id)
    fl = hass.data[DOMAIN]
    task = fl._stays_task
    await hass.async_block_till_done()   # the nightly clean-up runs once at the start too
    assert not task.done() and fl._stays_partly
    async with asyncio.timeout(WAIT):
        assert await hass.config_entries.async_unload(home.entry_id)
    assert task.cancelled() and fl.db._conn is None   # nothing left behind that opens the file again
    await asyncio.sleep(0.1)
    assert fl.db._conn is None
    assert await hass.config_entries.async_setup(home.entry_id)
    fl = hass.data[DOMAIN]
    await fl._refresh_stays()
    assert not fl._stays_partly and not fl._stays_dirty
    for name in PEOPLE:
        assert same(fl._stays[name], await _expected(hass, fl, name))


async def test_removed_in_the_middle_of_it(hass, home, gate):
    await _fill(hass)
    g = gate()
    done, _ = await asyncio.wait(
        [hass.async_create_background_task(hass.config_entries.async_reload(home.entry_id), "reload")], timeout=WAIT)
    assert done
    await g.reached(hass)
    fl = hass.data[DOMAIN]
    who = g.asked[0][0]
    async with asyncio.timeout(WAIT):
        gone = hass.async_create_background_task(fl.async_remove_member(who, False, False), "remove")
        while who in fl.members:
            await asyncio.sleep(0)
    g.open.set()
    await gone
    await fl._refresh_stays()
    for kept in (fl._stays, fl._stays_dirty, fl._stays_new, fl._stays_marks, fl._stays_partly):
        assert who not in kept


async def test_late_locations_dont_start_the_whole_month_again(hass, home, monkeypatch):
    """Each late location had 30 days read again, twice a minute while a phone was sending what it had saved up."""
    await _fill(hass)
    assert await hass.config_entries.async_reload(home.entry_id)
    fl, now = hass.data[DOMAIN], int(time.time())
    await fl._refresh_stays()
    read, real = [], PointDB.driving_points

    def counted(db, *args, **kw):
        rows = real(db, *args, **kw)
        read.append(len(rows))
        return rows

    monkeypatch.setattr(PointDB, "driving_points", counted)
    assert await fl._add_point("ann", row(now - 5400 + 7, 0, 0))
    await fl._refresh_stays()
    total = await hass.async_add_executor_job(real, fl.db, "ann", 0, now)
    assert 0 < sum(read) < len(total) / 5
    assert same(fl._stays["ann"], await _expected(hass, fl, "ann"))
    read.clear()
    await fl._refresh_stays()   # nothing new: nothing read
    assert not read


@pytest.mark.parametrize("seed", range(4))
async def test_any_order_gives_the_same_answer(hass, home, seed):
    """Live ones, late ones and saved places that change, in any order: always the same as all of it at once."""
    rng, now = random.Random(seed), int(time.time())
    fl = hass.data[DOMAIN]
    pts = {name: life(random.Random(seed * 10 + i), now - 4 * DAY, now - 60, 900) for i, name in enumerate(PEOPLE)}
    sent = [(p["tst"] + (rng.randrange(6 * 3600) if rng.random() < 0.1 else 0), name, p) for name in PEOPLE for p in pts[name]]
    for n, (_, name, p) in enumerate(sorted(sent, key=lambda s: s[:2])):
        assert await fl._add_point(name, p)
        if rng.random() < 0.02:
            fl.start_stays()   # goes on by itself, with more coming in
        if n % 400 == 399:
            hass.states.async_set("zone.school", "0", {
                "latitude": LAT + 3000 * M, "longitude": LON, "radius": rng.choice([40, 120, 300]), "passive": False})
    await fl._refresh_stays()
    await fl._refresh_stays()
    for name in PEOPLE:
        assert same(fl._stays[name], await _expected(hass, fl, name)), name
