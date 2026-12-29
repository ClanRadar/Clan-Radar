"""Stand-ins for the parts of Home Assistant that app_clans.py uses, plus a small home for the app interop test.

The real acceptance test is the app's ``tests/homeclans.test.ts`` with ``CR_TEST_HOME`` pointing at this repository.
The server is replaced by ``Home(folder, server, monkeypatch)``; the app test's ``home_side.py`` uses it.
"""

from __future__ import annotations

import copy
import json
import pathlib
import time
from types import SimpleNamespace
from typing import Any

from custom_components.clan_radar.app_clans import AppClans


class _DB:
    """Point store: just the points the test adds for the home's people."""

    def __init__(self) -> None:
        self.points: dict[str, list[dict[str, Any]]] = {}

    def add(self, mid: str, tst: float, lat: float, lon: float = -82.3) -> None:
        self.points.setdefault(mid, []).append({"tst": int(tst), "lat": float(lat), "lon": float(lon), "acc": 5.0})

    def track(self, mid: str, start: float = 0, end: float = 0, limit: int = 1000) -> list[dict[str, Any]]:
        rows = [copy.deepcopy(p) for p in self.points.get(mid, []) if int(start) <= p["tst"] <= int(end)]
        rows.sort(key=lambda p: p["tst"])
        return rows[-limit:]


class Home:
    """One home's local clan and its app-sharing manager, with disk saved under ``folder``."""

    def __init__(self, folder: pathlib.Path, server: Any, monkeypatch: Any = None) -> None:
        self.folder = pathlib.Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "clan_radar.app_clans.json"
        self.server = server
        self.monkeypatch = monkeypatch
        self.clock = time.time()
        self.user = {"dad": SimpleNamespace(is_admin=True, id="dad", name="Dad")}
        self.disk: dict[str, Any] = {}
        self.fl = SimpleNamespace(
            hass=None,
            members={
                "dad": {"name": "Dad", "kid": False},
                "gran": {"name": "Gran", "kid": False},
                "kid": {"name": "Kid", "kid": True},
            },
            clans=SimpleNamespace(clans={"lake": {
                "name": "Lake",
                "people": {"dad": {"ok": True}, "gran": {"ok": True}, "kid": {"ok": False}},
            }}),
            db=_DB(),
        )
        state = None
        if self.path.exists():
            state = json.loads(self.path.read_text())
            self.disk["clan_radar.app_clans"] = copy.deepcopy(state)
        self.c = self._make(state)

    def _save(self, state: dict[str, Any]) -> None:
        saved = copy.deepcopy(state)
        self.disk["clan_radar.app_clans"] = saved
        self.path.write_text(json.dumps(saved))

    def _make(self, state: dict[str, Any] | None) -> AppClans:
        c = AppClans(self.fl, api=self.server.answer, base_url="http://127.0.0.1", state=state, save=self._save)
        c._synced = c._next = 0.0
        return c

    async def again(self) -> None:
        state = json.loads(self.path.read_text()) if self.path.exists() else None
        self.c = self._make(state)

    def at(self, name: str, tst: float, lat: float) -> None:
        self.fl.db.add(name, tst, lat)

    def app(self) -> dict[str, Any] | None:
        return self.c.info()

    def sees(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for account, seen in self.c.seen().items():
            if seen.get("lat") is None:
                continue
            name = seen.get("name") or account
            out[name] = {
                "attributes": {"latitude": seen.get("lat"), "longitude": seen.get("lon")},
                "state": seen.get("state") or "not_home",
            }
        return out


def test_card_info_groups_app_users_and_invites_by_local_clan() -> None:
    fl = SimpleNamespace(members={}, clans=SimpleNamespace(clans={"lake": {"name": "Lake"}}))
    expires = int(time.time()) + 3600
    c = AppClans(fl, state={
        "enabled": True, "limit": 16, "used": 2,
        "clans": {"sid": {
            "sid": "sid", "local": "lake", "name": "Lake",
            "accounts": {"acct_ann": {"username": "Ann", "trips": True},
                         "acct_ben": {"username": "Ben", "trips": False}},
            "phones": {"acct_ann": {"dev1": {"i": "i", "x": "x"}}},
            "invites": {"lookup": {"link": "https://clanradar.net/join/inv#secret", "expires": expires},
                         "old": {"link": "https://clanradar.net/join/old#secret", "expires": expires - 7200}},
        }},
    })
    info = c.info()
    assert info["enabled"] is True and info["used"] == 2 and info["invites"] == [
        {"link": "https://clanradar.net/join/inv#secret", "expires": expires}
    ]
    assert info["clans"]["lake"] == {
        "users": [
            {"id": "acct_ann", "name": "Ann", "ready": True, "trips": True},
            {"id": "acct_ben", "name": "Ben", "ready": False, "trips": False},
        ],
        "invites": [{"link": "https://clanradar.net/join/inv#secret", "expires": expires}],
    }
    assert c.card_info({"is_admin": True}) == info
    assert c.card_info({"is_admin": False}) is None
    off = AppClans(fl)
    assert off.info() is None
    assert off.card_info({"is_admin": True}) == {
        "used": 0, "limit": 16, "users": [], "invites": [], "enabled": False, "clans": {},
    }
