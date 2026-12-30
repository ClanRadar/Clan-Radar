"""Location forwarding (#178): new locations are passed on to the family's own OwnTracks Recorder or Dawarich.

A stand-in server takes the place of both. It answers the way their own source says they do; no real one was used.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clan_radar import forward
from custom_components.clan_radar.const import CONF_PRIVATE_MODE, DOMAIN
from custom_components.clan_radar.db import PointDB

from .test_access import _call, _client

COMPONENT = Path(__file__).parents[1] / "custom_components/clan_radar"
KEY_SAM, KEY_ALEX = "made-up-key-for-sam-1", "made-up-key-for-alex-2"
PASSWORD = "made-up-password"
REC, DAW = "recorder", "dawarich"


@pytest.fixture
async def server(aiohttp_server, socket_enabled):
    """`mode` says how it behaves, `bad` which locations it refuses, `got` holds what it took."""
    async def take(request):
        body = await request.json()
        s.asked.append(body["tst"])
        who = request.query.get("u") or request.headers.get("Authorization", "")
        if s.mode == "hold":
            await s.free.wait()
        if s.mode == "gone":
            request.transport.abort()
            return web.Response()
        if s.mode == "moved":
            raise web.HTTPTemporaryRedirect("/elsewhere")
        if s.mode == "page":
            return web.Response(text="<html>Sign in</html>", content_type="text/html")
        if s.mode == "busy":
            return web.Response(status=429, headers={"Retry-After": "120"})
        if isinstance(s.mode, int):
            return web.Response(status=s.mode, text=f"no {who} {PASSWORD}")
        if who in s.refused_people:
            return web.json_response({"error": "unauthorized"}, status=401)
        if body["tst"] in s.bad:
            return web.json_response({"error": "bad"}, status=500)
        s.got.append((request.path, dict(request.query), request.headers.get("Authorization"), body))
        return web.json_response([])

    async def elsewhere(request):
        s.leaked.append(request.path)
        return web.json_response([])

    app = web.Application()
    app.router.add_post("/pub", take)
    app.router.add_post("/api/v1/owntracks/points", take)
    app.router.add_route("*", "/elsewhere", elsewhere)
    s = await aiohttp_server(app)
    s.mode, s.bad, s.refused_people, s.asked, s.got, s.leaked, s.free = "ok", set(), set(), [], [], [], asyncio.Event()
    s.url = str(s.make_url("/")).rstrip("/")
    s.tsts = lambda: [b["tst"] for *_x, b in s.got]
    yield s
    s.free.set()


async def _start(hass, options=None):
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN]


@pytest.fixture
async def fl(hass, server):
    fl = await _start(hass)
    for name in ("Sam", "Alex"):
        await fl.async_add_member(name)
    yield fl
    if hass.data.get(DOMAIN):
        await hass.data[DOMAIN].forward.async_stop()


async def _settle(fl):
    """Until nothing is being sent any more."""
    for _ in range(100):
        await fl.hass.async_block_till_done()
        if not (tasks := list(fl.forward._tasks.values())):
            return
        await asyncio.gather(*tasks, return_exceptions=True)
    raise AssertionError("still sending")


async def _set(fl, target, url, people=("sam",), on=True, **more):
    keys = {"sam": KEY_SAM, "alex": KEY_ALEX}
    rows = [p if isinstance(p, dict) else {"id": p, **({"key": keys[p]} if target == DAW else {})} for p in people]
    await fl.forward.async_set(target, {"on": on, "url": url, "people": rows, **more})


async def _point(fl, mid="sam", ago=0, **more):
    tst = int(time.time()) - ago
    await fl._add_point(mid, {"lat": 41.0 + ago / 1e5, "lon": -102.0, "tst": tst, "acc": 10, "t": "u", **more})
    return tst


async def _info(fl, target=REC, mid="sam"):
    row = next(t for t in (await fl.forward.async_info())["targets"] if t["id"] == target)
    return row, next(p for p in row["people"] if p["id"] == mid)


async def _waiting(fl, target=REC, mid="sam"):
    return (await fl.hass.async_add_executor_job(fl.db.forward_counts)).get((target, mid), 0)


# ---------- off until an admin sets it up ----------
async def test_off_at_first(fl, server):
    await _point(fl)
    await _settle(fl)
    assert forward.KEY not in fl.data and server.asked == [] and fl.forward.card_info() == {"on": [], "outside": False}
    assert await fl.hass.async_add_executor_job(fl.db.forward_counts) == {}


async def test_only_admins(hass, hass_ws_client, hass_admin_user, fl, server):
    kid = await hass.auth.async_create_user("Kid", group_ids=["system-users"])
    ws, kws = await _client(hass, hass_ws_client, hass_admin_user), await _client(hass, hass_ws_client, kid)
    change = {"type": "clan_radar/forward/set", "target": REC, "on": True, "url": server.url, "people": [{"id": "sam"}]}
    for msg in (change, {"type": "clan_radar/forward/get"}, {"type": "clan_radar/forward/retry"},
                {"type": "clan_radar/forward/remove", "target": REC}):
        r = await _call(kws, **msg)
        assert r["success"] is False and r["error"]["code"] == "unauthorized", msg
    assert forward.KEY not in fl.data
    assert (await _call(ws, **change))["success"]
    assert (await _call(kws, type="clan_radar/members"))["result"]["forward"] is None
    assert (await _call(ws, type="clan_radar/members"))["result"]["forward"] == {"on": [REC], "outside": False, "down": []}


async def test_everyone_sees_where_their_own_go(hass, hass_ws_client, fl, server):
    kid = await hass.auth.async_create_user("Kid", group_ids=["system-users"])
    hass.states.async_set("person.kid", "home", {"user_id": kid.id, "friendly_name": "Kid"})
    m = await fl.async_add_member("Kid", person="person.kid")
    kws = await _client(hass, hass_ws_client, kid)
    await _set(fl, REC, server.url)
    assert (await _call(kws, type="clan_radar/members"))["result"]["forward_me"] == []
    await _set(fl, REC, server.url, ["sam", m["id"]])
    r = (await _call(kws, type="clan_radar/members"))["result"]
    assert r["forward_me"] == [REC] and server.url not in str(r)


# ---------- what is sent ----------
async def test_a_new_location_reaches_the_recorder(fl, server):
    earlier = await _point(fl, ago=600)
    await _set(fl, REC, server.url + "/pub", [{"id": "sam", "as": "Sammy"}], user="family", password=PASSWORD)
    tst = await _point(fl, vel=43, batt=81, bs=1, alt=180, cog=90, conn="m", SSID="our wifi", BSSID="aa:bb", inregions=["Home"])
    await _settle(fl)
    [(path, query, login, body)] = server.got
    assert path == "/pub" and query == {"u": "sammy", "d": "clanradar"}
    assert login == "Basic " + base64.b64encode(f"family:{PASSWORD}".encode()).decode()
    tid = fl.members["sam"]["tid"]
    assert body == {"_type": "location", "lat": 41.0, "lon": -102.0, "tst": tst, "acc": 10, "alt": 180, "vel": 43, "cog": 90,
                    "batt": 81, "bs": 1, "conn": "m", "t": "u", "tid": tid, "topic": "owntracks/sammy/clanradar"}
    assert earlier not in server.tsts() and await _waiting(fl) == 0
    row, sam = await _info(fl)
    assert sam["ok_at"] and sam["error"] is None and sam["waiting"] == 0 and row["has_login"]


async def test_both_at_once_and_only_who_was_picked(fl, server):
    await _set(fl, REC, server.url)
    await _set(fl, DAW, server.url, ["sam", "alex"])
    a, b = await _point(fl), await _point(fl, "alex", ago=5)
    await _settle(fl)
    assert sorted((p, login, body["tst"]) for p, _q, login, body in server.got if p != "/pub") == sorted(
        [("/api/v1/owntracks/points", f"Bearer {KEY_SAM}", a), ("/api/v1/owntracks/points", f"Bearer {KEY_ALEX}", b)])
    assert [body["tst"] for p, *_x, body in server.got if p == "/pub"] == [a]
    assert all(body["topic"].startswith("owntracks/") for *_x, body in server.got)  # Dawarich: the speed is km/h


async def test_the_same_location_goes_once(fl, server):
    await _set(fl, REC, server.url)
    tst = await _point(fl)
    await _settle(fl)
    await fl._add_point("sam", {"lat": 41.0, "lon": -102.0, "tst": tst, "acc": 10, "t": "p"})
    await _settle(fl)
    assert server.tsts() == [tst]


async def test_never_people_from_other_homes_or_an_import(fl, server):
    await _set(fl, REC, server.url)
    with pytest.raises(forward.Refused, match="not_found"):
        await _set(fl, REC, server.url, ["sam", "clan_someone_from_another_home"])
    now = int(time.time())
    rows = [{"tst": now - 9000 + i, "lat": 41.0, "lon": -102.0, "received": now, "backfilled": 1} for i in range(5)]
    assert await fl.hass.async_add_executor_job(fl.db.add_many, "sam", rows) == 5  # what the import from a Recorder does
    await _point(fl)
    await _settle(fl)
    assert len(server.got) == 1  # so nothing goes round in circles when it's the same Recorder


def test_odd_values_stay_out():
    p = {"tst": 1_800_000_000, "lat": 1.5, "lon": 2.5, "acc": -1, "alt": float("inf"), "vel": float("nan"), "cog": None,
         "batt": -1, "bs": 9, "conn": "x", "trig": "findmy"}
    assert forward.payload(p, "", "sam") == {
        "_type": "location", "lat": 1.5, "lon": 2.5, "tst": 1_800_000_000, "topic": "owntracks/sam/clanradar"}
    json.dumps(forward.payload(p, "SA", "sam"), allow_nan=False)


# ---------- a server that's slow, down or says no ----------
async def test_a_slow_server_holds_nothing_up(hass, fl, server):
    class Req:
        headers = {"User-Agent": "Owntracks-Android/gms/420504003"}

        async def json(self):
            return {"_type": "location", "lat": 41.0, "lon": -102.0, "tst": int(time.time()), "acc": 10, "batt": 50}

    await _set(fl, REC, server.url)
    await _set(fl, DAW, server.url)
    server.mode = "hold"
    r = await asyncio.wait_for(fl._handle_location_hook(hass, fl.members["sam"]["webhook_id"], Req()), 3)
    assert r.status == 200 and fl.last["sam"]["batt"] == 50  # answered, and on the map, with the server still thinking
    for _ in range(100):
        if len(server.asked) == 2:
            break
        await asyncio.sleep(0.02)
    assert len(server.asked) == 2 and server.got == []
    for i in range(1, 4):
        await asyncio.wait_for(_point(fl, ago=-i), 3)
    server.mode = "ok"
    server.free.set()
    await _settle(fl)
    assert len(server.got) == 8  # everything, once


async def test_too_slow_is_tried_again(fl, server, monkeypatch):
    monkeypatch.setattr(forward, "TIMEOUT", aiohttp.ClientTimeout(total=0.2))
    await _set(fl, REC, server.url)
    server.mode = "hold"
    tst = await _point(fl)
    await _settle(fl)
    _row, sam = await _info(fl)
    assert sam["error"] == "slow" and sam["waiting"] == 1 and sam["since"]
    server.mode = "ok"
    server.free.set()
    fl.forward.retry()
    await _settle(fl)
    assert server.tsts()[-1] == tst and (await _info(fl))[1]["error"] is None


@pytest.mark.parametrize(("mode", "error"), [
    ("gone", "unreachable"), ("moved", "redirect"), ("page", "not_this"), ("busy", "busy"), (401, "login"), (403, "login"),
    (404, "not_this"), (500, "refused"), (502, "broken"), (503, "broken"),
])
async def test_nothing_is_lost_while_it_fails(fl, server, mode, error, caplog):
    await _set(fl, REC, server.url, user="family", password=PASSWORD)
    await _set(fl, DAW, server.url)
    server.mode = mode
    sent = [await _point(fl, ago=n) for n in (40, 30, 20, 10)]
    await _settle(fl)
    for target in (REC, DAW):
        _row, sam = await _info(fl, target)
        assert (sam["error"], sam["waiting"]) == (error, 4), target
    assert server.got == [] and server.leaked == []
    asked = len(server.asked)
    await _point(fl, ago=5)  # it isn't asked again for every new location
    await _settle(fl)
    assert len(server.asked) == asked
    server.mode = "ok"
    fl.forward.retry()
    await _settle(fl)
    for path in ("/pub", "/api/v1/owntracks/points"):
        got = [b["tst"] for p, *_x, b in server.got if p == path]
        assert sorted(got) == got and set(sent) <= set(got) and len(got) == len(set(got)) == 5
    for secret in (PASSWORD, KEY_SAM, server.url, "41.0"):
        assert not [r for r in caplog.records if "forward" in r.name and secret in r.getMessage()]


async def test_waits_longer_each_time_and_as_long_as_asked(fl, server):
    await _set(fl, REC, server.url)
    server.mode = "gone"
    await _point(fl)
    await _settle(fl)
    lane = fl.forward._lanes[(REC, "sam")]
    waits = []
    for _ in range(8):
        waits.append(round(lane.until - time.time()))
        fl.forward.retry()
        await _settle(fl)
    assert waits == sorted(waits) and waits[0] in (29, 30) and waits[-1] in (899, 900)
    assert REC in fl.forward._timers  # the next try comes by itself
    fl.forward._worked(REC, lane)
    server.mode = "busy"
    fl.forward.retry()
    await _settle(fl)
    assert round(lane.until - time.time()) in (119, 120)


async def test_it_tries_again_by_itself(fl, server, monkeypatch):
    monkeypatch.setattr(forward, "WAITS", (0,))
    await _set(fl, REC, server.url)
    server.mode = "gone"
    tst = await _point(fl)
    await _settle(fl)
    server.mode = "ok"
    for _ in range(100):
        if server.got:
            break
        await asyncio.sleep(0.05)
    assert server.tsts() == [tst]


async def test_woken_too_early_it_still_goes_on_later(fl, server):
    """Home Assistant starts a background task at once, so with nothing to send yet it's finished before it's stored."""
    await _set(fl, REC, server.url)
    server.mode = "gone"
    tst = await _point(fl)
    await _settle(fl)
    fl.forward._wake(REC)
    assert not fl.forward._tasks
    server.mode = "ok"
    fl.forward.retry()
    await _settle(fl)
    assert server.tsts() == [tst]


async def test_nothing_left_to_send_means_no_more_tries(fl, server):
    await _set(fl, REC, server.url)
    server.mode = "gone"
    await _point(fl)
    await _settle(fl)
    assert fl.forward._timers
    await fl.hass.async_add_executor_job(fl.db.forward_keep, REC, [])
    fl.forward.retry()
    await _settle(fl)
    assert not fl.forward._timers and (await _info(fl, REC))[1]["error"] is None


async def test_one_wrong_key_doesnt_hold_up_the_others(fl, server):
    await _set(fl, DAW, server.url, ["sam", "alex"])
    server.refused_people = {f"Bearer {KEY_SAM}"}
    await _point(fl)
    b = await _point(fl, "alex")
    await _settle(fl)
    assert server.tsts() == [b]
    assert (await _info(fl, DAW, "sam"))[1]["error"] == "login" and (await _info(fl, DAW, "alex"))[1]["error"] is None


async def test_locations_it_never_takes_are_left_out_in_the_end(fl, server):
    await _set(fl, REC, server.url)
    server.mode = "gone"
    sent = [await _point(fl, ago=100 - n) for n in range(30)]
    await _settle(fl)
    server.mode, server.bad = "ok", set(sent[:4])  # four in a row, and more than one batch
    for n in range(forward.TRIES):
        assert (await _info(fl))[0]["dropped"] == 0, n
        fl.forward.retry()
        await _settle(fl)
        assert sorted(server.tsts()) == sent[4:], n  # the good ones went, each once
        await _point(fl, ago=-n - 1)
        await _settle(fl)
        sent[4:] = sorted(server.tsts())
    row, sam = await _info(fl)
    assert not fl.forward._lanes[(REC, "sam")].skip
    assert row["dropped"] == 4 and sam["waiting"] == 0 and sam["error"] is None
    await _set(fl, REC, server.url)
    assert (await _info(fl))[0]["dropped"] == 0  # saving starts the count again


async def test_a_problem_shows_after_an_hour(fl, server):
    await _set(fl, REC, server.url)
    server.mode = "gone"
    await _point(fl)
    await _settle(fl)
    assert fl.forward.down_now() == []
    fl.forward._lanes[(REC, "sam")].since -= 3700
    assert fl.forward.down_now() == [REC]


# ---------- restart, removing and turning off ----------
async def test_a_restart_loses_nothing(hass, fl, server):
    await _set(fl, REC, server.url, user="family", password=PASSWORD)
    server.mode = "gone"
    tst = await _point(fl)
    await _settle(fl)
    assert await hass.config_entries.async_unload(fl.entry.entry_id)
    server.mode = "ok"
    assert await hass.config_entries.async_setup(fl.entry.entry_id)
    await hass.async_block_till_done()
    new = hass.data[DOMAIN]
    assert new is not fl
    await _settle(new)
    assert server.tsts() == [tst] and await _waiting(new) == 0


async def test_stopping_doesnt_wait_for_the_server(hass, fl, server):
    await _set(fl, REC, server.url)
    server.mode = "hold"
    await _point(fl)
    await asyncio.sleep(0.05)
    assert await asyncio.wait_for(hass.config_entries.async_unload(fl.entry.entry_id), 5)


@pytest.mark.parametrize("delete_history", [True, False])
async def test_someone_removed(hass, fl, server, delete_history):
    await _set(fl, DAW, server.url, ["sam", "alex"])
    server.mode = "gone"
    await _point(fl)
    b = await _point(fl, "alex")
    await _settle(fl)
    await fl.async_remove_member("sam", delete_history=delete_history)
    assert "sam" not in fl.data[forward.KEY][DAW]["people"] and KEY_SAM not in str(fl.data)
    server.mode = "ok"
    fl.forward.retry()
    await _settle(fl)
    assert server.tsts() == [b] and await _waiting(fl, DAW) == 0
    await fl.async_remove_member("alex")
    assert fl.data[forward.KEY][DAW]["on"] is False  # nobody left: it's off, not on for whoever comes next


async def test_not_picked_any_more_or_off(fl, server):
    await _set(fl, REC, server.url, ["sam", "alex"])
    server.mode = "gone"
    await _point(fl)
    b = await _point(fl, "alex")
    await _settle(fl)
    await _set(fl, REC, server.url, ["alex"])
    assert (await _waiting(fl), await _waiting(fl, REC, "alex")) == (0, 1)
    await _settle(fl)  # the post to the dead server has to finish failing before the retry
    server.mode = "ok"
    fl.forward.retry()
    await _settle(fl)
    assert server.tsts() == [b]
    await _set(fl, REC, server.url, ["alex"], on=False)
    await _point(fl, "alex", ago=-5)
    await _set(fl, REC, server.url, ["alex"])  # on again: from now on, not from where it stopped
    await _settle(fl)
    assert server.tsts() == [b]
    await fl.forward.async_remove(REC)
    assert forward.KEY not in fl.data and await _waiting(fl, REC, "alex") == 0


async def test_deleted_here_is_never_sent(fl, server):
    await _set(fl, REC, server.url)
    server.mode = "gone"
    await _point(fl)
    await _settle(fl)
    await fl.hass.async_add_executor_job(lambda: (fl.db._db().execute("DELETE FROM points"), fl.db._db().commit()))
    server.mode = "ok"
    fl.forward.retry()
    await _settle(fl)
    assert server.got == [] and await _waiting(fl) == 0


def test_what_waits_too_long(tmp_path):
    db = PointDB(tmp_path / "points.db")
    now = int(time.time())
    for days in (40, 31, 3, 2, 1):
        assert db.add("sam", {"tst": now - days * 86400, "lat": 1, "lon": 2, "received": now, "backfilled": 0}, (REC, DAW))
    db.forward_done(DAW, "sam", [now - 40 * 86400])
    assert db.forward_prune(30, 100) == {REC: 2, DAW: 1}
    assert db.forward_prune(30, 100) == {}
    assert sum(db.forward_prune(30, 4).values()) == 2 and db.forward_counts() == {(REC, "sam"): 2, (DAW, "sam"): 2}
    assert [p["tst"] for p in db.forward_next(REC, "sam", 0, 9)] == [now - 2 * 86400, now - 86400]
    assert len(db.track("sam", 0, 2**31)) == 5  # Clan Radar's own history keeps everything
    db.delete_member("sam")
    assert db._db().execute("SELECT COUNT(*) FROM forward_queue").fetchone() == (0,)
    db.close()


async def test_left_out_is_counted(fl, server, monkeypatch):
    monkeypatch.setattr(forward, "MAX_WAITING", 1)
    await _set(fl, REC, server.url)
    server.mode = "gone"
    for n in (30, 20, 10):
        await _point(fl, ago=n)
    await _settle(fl)
    await fl.async_prune()
    row, sam = await _info(fl)
    assert row["dropped"] == 2 and sam["waiting"] == 1


# ---------- private mode ----------
async def test_private_mode_keeps_it_at_home(hass, hass_ws_client, hass_admin_user, fl, server, monkeypatch):
    sent = []

    async def post(self, target, mid, p):
        sent.append((target, p["tst"]))
        return None, 0

    monkeypatch.setattr(forward.Forwarder, "_post", post)  # nothing here may go online
    await _set(fl, REC, server.url)
    await _set(fl, DAW, "https://track.example.com")
    assert fl.forward.card_info() == {"on": [REC, DAW], "outside": True}
    ws = await _client(hass, hass_ws_client, hass_admin_user)
    assert (await _call(ws, type="clan_radar/settings/set", private_mode=True))["success"]
    a = await _point(fl)
    await _settle(fl)
    assert sent == [(REC, a)] and await _waiting(fl, DAW) == 0
    assert [t["paused"] for t in (await fl.forward.async_info())["targets"]] == [False, True]
    assert fl.forward.passed_on(["sam"]) == [REC]
    with pytest.raises(forward.Refused, match="private_mode"):
        await _set(fl, DAW, "https://track.example.com")
    assert (await _call(ws, type="clan_radar/settings/set", private_mode=False))["success"]
    b = await _point(fl, ago=-5)
    await _settle(fl)
    assert sent[1:] in ([(REC, b), (DAW, b)], [(DAW, b), (REC, b)])


# ---------- what an admin types ----------
@pytest.mark.parametrize(("typed", "target", "url", "home"), [
    ("192.168.1.10:8083", REC, "http://192.168.1.10:8083", True),
    ("http://192.168.1.10:8083/pub", REC, "http://192.168.1.10:8083", True),
    ("http://homeassistant.local:8083/", REC, "http://homeassistant.local:8083", True),
    ("track.example.com", DAW, "https://track.example.com", False),
    ("https://example.com/recorder/pub/", REC, "https://example.com/recorder", False),
    (f"https://track.example.com/api/v1/owntracks/points?api_key={KEY_SAM}", DAW, "https://track.example.com", False),
])
def test_addresses(typed, target, url, home):
    assert forward.clean_address(typed, target) == (url, home)


@pytest.mark.parametrize(("typed", "code"), [
    ("", "bad_address"), ("ftp://192.168.1.10", "bad_address"), ("http://", "bad_address"), ("http://a:b@192.168.1.10", "bad_address"),
    ("http://192.168.1.10/?x=1", "bad_address"), ("http://192.168.1.10:99999", "bad_address"),
    ("http://track.example.com", "needs_https"), ("http://8.8.8.8", "needs_https"),
])
def test_addresses_that_arent(typed, code):
    with pytest.raises(forward.Refused) as err:
        forward.clean_address(typed, REC)
    assert err.value.code == code


async def test_what_cant_be_saved_changes_nothing(fl, server):
    await _set(fl, REC, server.url, user="family", password=PASSWORD)
    await _set(fl, DAW, server.url, ["sam", "alex"])
    before = json.dumps(fl.data[forward.KEY], sort_keys=True)
    other = "http://192.168.1.99"
    for code, target, url, people, more in (
        ("nobody", REC, server.url, [], {}),
        ("not_found", REC, server.url, ["sam", {"id": "nobody"}], {}),
        ("bad_name", REC, server.url, [{"id": "sam", "as": "../up"}], {}),
        ("same_name", REC, server.url, [{"id": "sam", "as": "us"}, {"id": "alex", "as": "US"}], {}),
        ("bad_login", REC, server.url, ["sam"], {"user": "a:b", "password": PASSWORD}),
        ("bad_login", REC, server.url, ["sam"], {"user": "family"}),
        ("bad_login", REC, server.url, ["sam"], {"user": "fam\nily", "password": PASSWORD}),
        ("login_again", REC, other, ["sam"], {}),  # a saved login or key never goes to another server
        ("key_missing", DAW, other, [{"id": "sam"}], {}),
        ("same_key", DAW, server.url, [{"id": "sam", "key": KEY_ALEX}, {"id": "alex"}], {}),
        ("bad_key", DAW, server.url, [{"id": "sam", "key": "a b c d e f"}], {}),
    ):
        with pytest.raises(forward.Refused) as err:
            await _set(fl, target, url, people, **more)
        assert err.value.code == code
        assert json.dumps(fl.data[forward.KEY], sort_keys=True) == before, code


async def test_logins_and_keys_never_come_back(hass, hass_ws_client, hass_admin_user, fl, server, caplog):
    ws = await _client(hass, hass_ws_client, hass_admin_user)
    said = [await _call(ws, type="clan_radar/forward/set", target=REC, on=True, url=server.url, people=[{"id": "sam"}],
                        user="family", password=PASSWORD),
            await _call(ws, type="clan_radar/forward/set", target=DAW, on=True, url=server.url, people=[{"id": "sam", "key": KEY_SAM}]),
            await _call(ws, type="clan_radar/forward/set", target=DAW, on=True, url=server.url, people=[{"id": "sam", "key": KEY_SAM + " x"}])]
    assert [r["success"] for r in said] == [True, True, False] and said[2]["error"]["code"] == "bad_key"
    # Saved again without typing them: they stay.
    said.append(await _call(ws, type="clan_radar/forward/set", target=REC, on=True, url=server.url, people=[{"id": "sam"}]))
    said.append(await _call(ws, type="clan_radar/forward/set", target=DAW, on=True, url=server.url, people=[{"id": "sam"}]))
    said += [await _call(ws, type="clan_radar/forward/get"), await _call(ws, type="clan_radar/members")]
    assert fl.data[forward.KEY][REC]["password"] == PASSWORD and fl.data[forward.KEY][DAW]["people"] == {"sam": KEY_SAM}
    text = json.dumps(said)
    assert PASSWORD not in text and KEY_SAM not in text and "family" not in json.dumps(said[5])
    said = [await _call(ws, type="clan_radar/forward/set", target=REC, on=True, url=server.url, people=[{"id": "sam"}], no_login=True)]
    assert "user" not in fl.data[forward.KEY][REC] and "password" not in fl.data[forward.KEY][REC]
    await _point(fl)
    await _settle(fl)
    assert not [r for r in caplog.records if r.name.startswith("custom_components") and (PASSWORD in r.getMessage() or KEY_SAM in r.getMessage())]


def test_odd_things_in_the_store():
    for odd in (None, [], "x", {REC: None}, {REC: {"url": ""}}, {REC: {"url": "http://192.168.1.10", "people": ["sam"]}}):
        assert forward.stored(odd, REC) is None


# ---------- the card ----------
def _card() -> str:
    return (COMPONENT / "frontend/clan-radar.js").read_text(encoding="utf-8")


def test_the_card_has_a_sentence_for_every_answer():
    code = (COMPONENT / "forward.py").read_text(encoding="utf-8")
    known = _card().split("    _fwdErr(e, f) {", 1)[1].split("\n    }\n", 1)[0]
    codes = set(re.findall(r'Refused\("(\w+)"', code)) | set(re.findall(r'"(\w+)" if target == RECORDER else "(\w+)"\)', code)[0])
    assert len(codes) >= 11
    for c in codes - {"not_found"}:
        assert f"{c}: tr(" in known, c


def test_texts_are_in_every_language():
    src = _card()
    card = src[src.index("/* ---------- location forwarding"):src.index("    _flAddFormHtml() {")]
    keys = {a or b for a, b in re.findall(r"""\btr\((?:'((?:[^'\\]|\\.)*)'|"([^"]*)")""", card)}
    keys |= {a or b for pair in re.findall(r"""\btn\([^,]+, (?:'([^']*)'|"([^"]*)"), (?:'([^']*)'|"([^"]*)")""", card)
             for a, b in (pair[:2], pair[2:])}
    keys |= {"Experimental. Pass new locations on to your own OwnTracks Recorder or Dawarich.",
             "Everywhere the people you pick go is then kept on the other server too. Deleting it in Clan Radar doesn't delete it there.",
             "Location forwarding isn't working", "Location forwarding to a server outside your home is paused.",
             "{server} hasn't taken locations for over an hour. They wait in Clan Radar. See Settings \u2192 Advanced."}
    assert len(keys) > 50
    files = list((COMPONENT / "frontend/i18n").glob("*.json"))
    assert len(files) == 13
    for f in files:
        have = json.loads(f.read_text(encoding="utf-8"))
        for k in keys:
            assert have.get(k), (f.stem, k)
            assert set(re.findall(r"\{\w+\}", have[k])) == set(re.findall(r"\{\w+\}", k)), (f.stem, k)
