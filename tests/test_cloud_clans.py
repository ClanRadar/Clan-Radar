"""Linked-account manager: link state, sync/read/send, selections, privacy and card states."""

from __future__ import annotations

import copy
import hashlib
import time
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.clan_radar import home_keys
from custom_components.clan_radar.clans import Refused
from custom_components.clan_radar.cloud_clans import CloudClans


def _home_cls(server: dict[str, Any]) -> Any:
    class FakeHome:
        def __init__(self, api: Any, state: Any = None, save: Any = lambda s: None, now: Any = lambda: int(time.time())) -> None:
            self.api, self.s, self.save, self.now = api, copy.deepcopy(state), save, now
            self.seen: dict[str, Any] = {}
            self.looked = 0
            self.calls: list[Any] = []

        def start_link(self) -> str:
            self.calls.append("start")
            if server.get("start_error") == "offline":
                raise home_keys.Refused(0, "offline")
            self.s = {"dev": {"id": "ha1", "i": "i", "x": "x"}, "poll": "poll1", "token": None}
            return "clanradar://link/link1#check1"

        def finish_link(self) -> str | None:
            self.calls.append("poll")
            err = server.get("poll_error")
            if err == "offline":
                raise home_keys.Refused(0, "offline")
            if err == "lie":
                raise home_keys.Lie("bad device list")
            if err == "no_link":
                raise home_keys.Refused(404, "no_link")
            if not server.get("approved"):
                return None
            if not self.s.get("idSign"):
                self.s.update(token="tok", account="acct-me", idSign="i", idBox="x", ok=False, keys={}, book={}, own={})
                self.save(self.s)
            return server.get("digits", "12345 67890 12345 67890")

        def confirm(self) -> None:
            self.calls.append("confirm")
            self.s["ok"] = True
            self.s.pop("poll", None)
            self.save(self.s)

        def sync(self, again: bool = True) -> dict[str, Any]:
            self.calls.append("sync")
            if server.get("sync_error") == "offline":
                raise home_keys.Refused(0, "offline")
            if server.get("cut_off"):
                self.s["keys"] = {}
                self.seen = {}
                self.save(self.s)
                raise home_keys.Refused(401, "cut_off")
            self.seen = copy.deepcopy(server.get("seen") or {})
            self.save(self.s)
            return copy.deepcopy(server.get("states") or {})

        def read(self, circle: str, after: int = 0) -> Any:
            self.calls.append(("read", circle, after))
            err = server.get("read_error")
            if err == "cut_off":
                raise home_keys.Refused(401, "cut_off")
            if err == "offline":
                raise home_keys.Refused(0, "offline")
            return copy.deepcopy((server.get("reads") or {}).get(circle, ([], 0, after, False)))

        def send(self, circle: str, message: Any) -> bool:
            self.calls.append(("send", circle, copy.deepcopy(message)))
            if server.get("send_cut_off"):
                raise home_keys.Refused(401, "cut_off")
            if server.get("send_result") is False:
                return False
            return True

    return FakeHome


class FakeDB:
    def __init__(self) -> None:
        self.points: dict[str, list[dict[str, Any]]] = {}

    def add(self, mid: str, tst: float, lat: float, lon: float = -82.3) -> None:
        self.points.setdefault(mid, []).append({"tst": int(tst), "lat": float(lat), "lon": float(lon), "acc": 5.0})

    def track(self, mid: str, start: float = 0, end: float = 0, limit: int = 1000) -> list[dict[str, Any]]:
        rows = [copy.deepcopy(p) for p in self.points.get(mid, []) if int(start) <= p["tst"] <= int(end)]
        rows.sort(key=lambda p: p["tst"])
        return rows[-limit:]


def _env() -> tuple[Any, FakeDB]:
    db = FakeDB()
    members = {
        "dad": {"name": "Dad", "kid": False},
        "gran": {"name": "Gran", "kid": False},
        "kid": {"name": "Kid", "kid": True},
    }

    def snap(mid: str) -> dict[str, Any]:
        pts = db.points.get(mid) or []
        last = pts[-1] if pts else None
        return {
            "status": "online", "motion": None, "quiet": None, "since": None, "place": "home", "charging": True,
            "drive_home_miles": None, "drive_home_minutes": None,
            "pin": {"lat": last["lat"], "lon": last["lon"], "acc": last.get("acc")} if last else None,
        }

    fl = SimpleNamespace(members=members, hass=None, db=db, data={}, app_clans=None)
    fl.clans = SimpleNamespace(
        _own=lambda user: list(user.get("own") or []) if isinstance(user, dict) else [],
        _snap=snap,
        home_label=lambda: "The Lakes",
    )
    return fl, db


def _circle_k(*, with_bea: bool = True, trips: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
    people: dict[str, Any] = {
        "acct-me": {"a": "acct-me", "live": [{"d": "ha1", "k": "ha", "i": "i"}, {"d": "phone-me", "k": "phone", "i": "i"}]},
        "acct-ann": {"a": "acct-ann", "live": [{"d": "phone1", "k": "phone", "i": "i"}]},
    }
    members = [
        {"account": "acct-me", "username": "Me", "trips": True},
        {"account": "acct-ann", "username": "Ann", "trips": trips},
    ]
    if with_bea:
        people["acct-bea"] = {"a": "acct-bea", "live": [{"d": "ha-bea", "k": "ha", "i": "i"}]}
        members.append({"account": "acct-bea", "username": "Bea", "trips": True})
    k = {"people": people, "former": {}, "pin": {"o": {"a": "acct-owner"}}}
    circle = {"id": "cid1", "sealedName": None, "members": members, "epochs": []}
    return circle, k


def _server(now: int | None = None) -> dict[str, Any]:
    now = int(now or time.time())
    circle, k = _circle_k()
    return {
        "states": {"cid1": "ok"}, "seen": {"cid1": (circle, k)}, "reads": {}, "approved": False,
        "messages": [], "now": now,
    }


def _home_msg(device: str, account: str, t: int, people: list[dict[str, Any]], name: str = "Bea's Home") -> dict[str, Any]:
    return {"from": account, "device": device, "t": t, "m": {"t": "home", "v": 1, "name": name, "people": people}}


def _person(rid: str, name: str, *, kid: bool = False, lat: float = 41.6, lon: float = -82.3, tst: int | None = None) -> dict[str, Any]:
    tst = int(tst or time.time()) - 60
    return {
        "id": rid, "name": name, "kid": kid,
        "snap": {"status": "online", "place": "home", "pin": {"lat": lat, "lon": lon, "acc": 5}},
        "pts": [{"tst": tst, "lat": lat, "lon": lon, "acc": 5}],
    }


async def _linked(server: dict[str, Any], fl: Any) -> CloudClans:
    c = CloudClans(fl, home_cls=_home_cls(server), state=None, save=lambda s: None)
    admin = {"is_admin": True}
    await c.async_link_start(admin)
    server["approved"] = True
    await c.async_link_poll(admin)
    await c.async_link_confirm(admin)
    return c


async def test_link_state_machine_and_refusals() -> None:
    fl, _db = _env()
    server = _server()
    c = CloudClans(fl, home_cls=_home_cls(server), save=lambda s: None)
    admin, kid = {"is_admin": True}, {"is_admin": False, "own": ["kid"]}

    with pytest.raises(Refused) as err:
        await c.async_link_start(kid)
    assert err.value.code == "not_allowed"
    with pytest.raises(Refused) as err:
        await c.async_link_poll(admin)
    assert err.value.code == "no_link"

    started = await c.async_link_start(admin)
    assert started["link"] == "clanradar://link/link1#check1" and started["expires"] > int(time.time()) + 500
    assert c.s["phase"] == "pending_phone" and c.s["link"] == started["link"]
    with pytest.raises(Refused) as err:
        await c.async_link_start(admin)
    assert err.value.code == "already_pending"
    assert not any(call in ("sync", "confirm") for call in c._home.calls)
    assert not any(isinstance(call, tuple) and call[0] in ("read", "send") for call in c._home.calls)

    server["poll_error"] = "offline"
    info = await c.async_link_poll(admin)
    assert info["phase"] == "pending_phone" and info["trouble"] == "offline" and c.s["phase"] == "pending_phone"
    server["poll_error"] = "lie"
    with pytest.raises(Refused) as err:
        await c.async_link_poll(admin)
    assert err.value.code == "bad_device" and c.s["phase"] == "pending_phone" and not c.s["home"].get("token")
    server["poll_error"] = None
    info = await c.async_link_poll(admin)
    assert info["phase"] == "pending_phone" and info["digits"] is None
    server["approved"] = True
    info = await c.async_link_poll(admin)
    assert info["phase"] == "pending_confirm" and info["digits"] == "12345 67890 12345 67890"
    assert c.s["account"] == "acct-me" and c.s["phase"] != "linked"
    assert not any(call == "sync" for call in c._home.calls)

    with pytest.raises(Refused) as err:
        await c.async_link_confirm(kid)
    assert err.value.code == "not_allowed"
    await c.async_link_confirm(admin)
    assert c.s["phase"] == "linked" and c.s["digits"] is None and c.s["link"] is None
    assert c._home.s.get("ok") is True

    with pytest.raises(Refused) as err:
        await c.async_link_start(admin)
    assert err.value.code == "already_linked"
    await c.async_link_remove(admin)
    assert c.s["phase"] == "off" and c.s["home"] is None and c.s["clans"] == {}

    # Cancel pending and expiry both wipe the pending state.
    await c.async_link_start(admin)
    await c.async_link_cancel(admin)
    assert c.s["phase"] == "off" and c.s["link"] is None
    await c.async_link_start(admin)
    c.s["expires"] = int(time.time()) - 5
    with pytest.raises(Refused) as err:
        await c.async_link_poll(admin)
    assert err.value.code == "link_expired" and c.s["phase"] == "off" and c.s["link"] is None


async def test_sync_reads_home_and_loc_and_sends_selected_people() -> None:
    fl, db = _env()
    server = _server()
    now = server["now"]
    c = await _linked(server, fl)
    admin = {"is_admin": True}
    db.add("dad", now - 120, 41.1)
    db.add("gran", now - 60, 41.2, -82.2)

    own_home = _home_msg("ha1", "acct-me", now, [_person("clan_" + "c" * 12, "Local", tst=now - 10)])
    wrong_kind = _home_msg("phone1", "acct-ann", now, [_person("clan_" + "d" * 12, "Bad", tst=now - 10)])
    wrong_loc = {"from": "acct-bea", "device": "ha-bea", "t": now, "m": {"t": "loc", "pts": [{"tst": now - 5, "lat": 1, "lon": 2}]}}
    malformed = {"from": "acct-bea", "device": "ha-bea", "t": now, "m": {"t": "home", "v": 9, "people": []}}
    home = _home_msg("ha-bea", "acct-bea", now, [
        _person("clan_" + "a" * 12, "Bea", lat=41.6, lon=-82.3, tst=now - 60),
        _person("clan_" + "b" * 12, "Chris", kid=True, lat=41.7, lon=-82.4, tst=now - 120),
    ])
    loc = {"from": "acct-ann", "device": "phone1", "t": now, "m": {"t": "loc", "pts": [{"tst": now - 30, "lat": 40.1, "lon": -81.2, "acc": 8}]}}
    server["reads"]["cid1"] = ([own_home, wrong_kind, wrong_loc, malformed, home, loc], 0, 7, False)

    await c.async_sync(admin)
    rec = c.s["clans"]["cid1"]
    assert rec["state"] == "ok" and rec["known"] is True and rec["cursor"] == 7
    assert rec["name"] == "Clan Radar app"
    assert {a["name"] for a in c.card_info(admin)["clans"][0]["app"]} == {"Me", "Ann", "Bea"}
    assert {p["name"] for p in c.card_info(admin)["clans"][0]["people"]} == {"Bea", "Chris"}
    assert len(rec["people"]) == 2 and all(p["home"] == "Bea's Home" for p in rec["people"].values())
    assert rec["loc"]["acct-ann"]["lat"] == 40.1 and "acct-bea" not in rec["loc"]

    # Replace read output with empty pages for the send checks.
    server["reads"]["cid1"] = ([], 0, 7, False)
    info = c.card_info(admin)
    assert info["phase"] == "linked" and "link" in info and "digits" in info and "account" in info
    states = {s["attributes"]["member_id"]: s for s in c.states(admin)}
    assert states["acct-ann"]["entity_id"] == "device_tracker.clan_radar_cloud_app_acct-ann"
    assert states["acct-ann"]["attributes"]["fl_home"] == "Clan Radar app"
    assert states["acct-ann"]["attributes"]["latitude"] == 40.1
    assert states["acct-ann"]["attributes"]["fl_clan"] == "cid1"
    bea = next(s for s in c.states(admin) if s["attributes"]["friendly_name"] == "Bea")
    assert bea["attributes"]["fl_home"] == "Bea's Home" and bea["attributes"]["fl_remote"] is True

    # No people shared yet: no home message.
    assert not any(isinstance(call, tuple) and call[0] == "send" for call in c._home.calls)
    await c.async_share(admin, "cid1", ["dad", "gran"])
    await c.async_sync(admin)
    sends = [call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]
    assert len(sends) == 1
    msg = sends[0][2]
    assert msg["t"] == "home" and msg["v"] == 1 and msg["name"] == "The Lakes"
    assert [p["name"] for p in msg["people"]] == ["Dad", "Gran"]
    dev_id = c._home.s["dev"]["id"]
    expected = "clan_" + hashlib.sha256(f"circle:cid1:home:{dev_id}:member:dad".encode()).hexdigest()[:12]
    assert msg["people"][0]["id"] == expected and msg["people"][1]["kid"] is False
    assert len(msg["people"][0]["pts"]) == 1 and msg["people"][0]["snap"]["charging"] is True
    assert msg["people"][0]["snap"]["pin"]["lat"] == 41.1
    sent_count = len(sends)
    await c.async_sync(admin)  # unchanged message is not sent twice
    assert len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]) == sent_count

    # Trips off for any app member: only the newest point per person goes.
    server["seen"]["cid1"] = _circle_k(trips=False)
    db.add("dad", now - 5, 41.3)
    await c.async_sync(admin)
    last = [call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"][-1][2]
    assert c.s["clans"]["cid1"]["trips"] is False
    assert len(last["people"][0]["pts"]) == 1 and last["people"][0]["pts"][0]["tst"] == now - 5
    assert len(last["people"][1]["pts"]) == 1

    # Sharing less sends a complete smaller list; sharing nobody sends one empty list.
    await c.async_share(admin, "cid1", ["dad"])
    await c.async_sync(admin)
    last = [call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"][-1][2]
    assert [p["name"] for p in last["people"]] == ["Dad"]
    await c.async_share(admin, "cid1", [])
    await c.async_sync(admin)
    last = [call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"][-1][2]
    assert last["people"] == []
    count = len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"])
    await c.async_sync(admin)
    assert len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]) == count


async def test_roster_and_home_list_removals_and_retries() -> None:
    fl, db = _env()
    server = _server()
    now = server["now"]
    c = await _linked(server, fl)
    admin = {"is_admin": True}
    db.add("dad", now - 60, 41.1)
    with pytest.raises(Refused) as err:
        await c.async_share(admin, "cid1", ["dad"])
    assert err.value.code == "no_clan"

    home = _home_msg("ha-bea", "acct-bea", now, [
        _person("clan_" + "a" * 12, "Bea", tst=now - 60),
        _person("clan_" + "b" * 12, "Chris", tst=now - 120),
    ])
    server["reads"]["cid1"] = ([home], 0, 1, False)
    await c.async_sync(admin)
    assert len(c.s["clans"]["cid1"]["people"]) == 2
    await c.async_share(admin, "cid1", ["dad"])
    await c.async_sync(admin)
    sends = len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"])

    # A newest home list keeps the whole list; the dropped person and their place go.
    newer = _home_msg("ha-bea", "acct-bea", now + 1, [_person("clan_" + "a" * 12, "Bea", tst=now - 10)])
    server["reads"]["cid1"] = ([newer], 0, 2, False)
    await c.async_sync(admin)
    names = {p["name"] for p in c.s["clans"]["cid1"]["people"].values()}
    assert names == {"Bea"}

    # An older list cannot bring Chris back.
    older = _home_msg("ha-bea", "acct-bea", now - 5, [
        _person("clan_" + "a" * 12, "Bea", tst=now - 60),
        _person("clan_" + "b" * 12, "Chris", tst=now - 120),
    ])
    server["reads"]["cid1"] = ([older], 0, 3, False)
    await c.async_sync(admin)
    assert {p["name"] for p in c.s["clans"]["cid1"]["people"].values()} == {"Bea"}

    # Dropping the other home from the verified roster removes their people and list.
    server["seen"]["cid1"] = _circle_k(with_bea=False)
    server["reads"]["cid1"] = ([], 0, 3, False)
    await c.async_sync(admin)
    rec = c.s["clans"]["cid1"]
    assert rec["people"] == {} and rec["homes"] == {}
    assert "acct-bea" not in rec["app"]

    # A failed send keeps the latest message and retries after the next sync.
    server["send_result"] = False
    db.add("dad", now - 2, 41.4)
    await c.async_sync(admin)
    rec = c.s["clans"]["cid1"]
    assert rec["trouble"] == "waiting" and rec["sent"] is not None
    failed_sends = len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"])
    server["send_result"] = True
    await c.async_sync(admin)
    assert c.s["clans"]["cid1"]["trouble"] is None
    assert len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]) == failed_sends + 1
    await c.async_sync(admin)
    assert len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]) == failed_sends + 1

    # A newer key behind the cursor waits instead of guessing.
    server["reads"]["cid1"] = ([], 0, 3, True)
    await c.async_sync(admin)
    assert c.s["clans"]["cid1"]["trouble"] == "waiting" and c.s["phase"] == "linked"

    # Offline trouble keeps the data; cut-off wipes it.
    server["reads"]["cid1"] = ([], 0, 3, False)
    server["sync_error"] = "offline"
    await c.async_sync(admin)
    assert c.s["trouble"] == "offline" and c.s["phase"] == "linked" and "cid1" in c.s["clans"]
    assert len([call for call in c._home.calls if isinstance(call, tuple) and call[0] == "send"]) == failed_sends + 1
    server["sync_error"] = None
    server["cut_off"] = True
    await c.async_sync(admin)
    assert c.s["phase"] == "off" and c.s["clans"] == {} and c._home.s is None
    assert c._home.calls == []


async def test_too_many_people_and_no_state_change() -> None:
    fl, _db = _env()
    server = _server()
    c = await _linked(server, fl)
    admin = {"is_admin": True}
    await c.async_sync(admin)
    for i in range(31):
        fl.members[f"extra{i}"] = {"name": f"Extra {i}", "kid": False}
    with pytest.raises(Refused) as err:
        await c.async_share(admin, "cid1", [f"extra{i}" for i in range(31)])
    assert err.value.code == "too_many_people" and c.s["clans"]["cid1"]["share"] == []
    with pytest.raises(Refused) as err:
        await c.async_share(admin, "cid1", ["dad", "missing"])
    assert err.value.code == "not_found" and c.s["clans"]["cid1"]["share"] == []


async def test_card_info_privacy_and_visibility() -> None:
    fl, _db = _env()
    server = _server()
    c = await _linked(server, fl)
    admin = {"is_admin": True}
    await c.async_sync(admin)
    await c.async_share(admin, "cid1", ["dad"])
    full = c.card_info(admin)
    assert {"phase", "clans", "link", "expires", "digits", "account", "trouble"} <= set(full)
    assert full["clans"][0]["shared"] == [{"member": "dad", "name": "Dad"}]

    dad = {"is_admin": False, "own": ["dad"]}
    kid = {"is_admin": False, "own": ["kid"]}
    seen_dad = c.card_info(dad)
    assert seen_dad["phase"] == "linked" and len(seen_dad["clans"]) == 1
    assert not ({"link", "expires", "digits", "account", "trouble"} & set(seen_dad))
    assert seen_dad["clans"][0]["id"] == "cid1"
    seen_kid = c.card_info(kid)
    assert seen_kid["clans"] == []
    assert c.states(kid) == []

    # A non-admin only sees remote people in a clan they share, never the admin link data.
    rec = c.s["clans"]["cid1"]
    rec["loc"] = {"acct-ann": {"tst": int(time.time()), "lat": 40.1, "lon": -81.2, "acc": 8}}
    rec["people"] = {"clan_" + "a" * 12: {
        "id": "clan_" + "a" * 12, "uid": "clan_" + "a" * 12, "name": "Bea", "kid": False,
        "home": "Bea's Home", "account": "acct-bea", "device": "ha-bea",
        "snap": {"status": "online", "place": "home", "pin": {"lat": 41.6, "lon": -82.3, "acc": 5}},
        "last": {"tst": int(time.time()) - 10, "lat": 41.6, "lon": -82.3, "acc": 5},
    }}
    assert {s["attributes"]["member_id"] for s in c.states(dad)} == {"acct-ann", "clan_" + "a" * 12}
    assert c.states(kid) == []
