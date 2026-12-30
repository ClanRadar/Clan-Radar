"""Link this Home Assistant to a Clan Radar account and share people into app-started clans.

This is the Home Assistant side of the server's ``/v2`` linked-device routes. The integration
keeps only what ``home_keys.Home`` needs: no account password, no root key, and no plaintext
clan names or positions on the server. App people and people from other linked homes are
card-only remote people, never Home Assistant entities.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from typing import Any, Callable
from urllib.parse import urlparse

from . import circle_wire, home_keys
from .clans import Refused
from .const import DOMAIN
from .db import FIELDS as DB_FIELDS

_LOGGER = logging.getLogger(__name__)

TICK_S = 10
LINK_TTL_S = 600
MAX_PEOPLE = circle_wire.MAX_PEOPLE
_SEALED_NAME = re.compile(r"^(\d{1,15}):(.+)$", re.S)


def _clean_text(value: Any, most: int) -> str | None:
    if not isinstance(value, str):
        return None
    clean = "".join(ch for ch in value if not unicodedata.category(ch).startswith("C")).strip()
    clean = "".join(list(clean)[:most]).strip()
    return clean or None


def _iso(at: Any) -> str | None:
    from datetime import datetime, timezone  # noqa: PLC0415

    return datetime.fromtimestamp(float(at), timezone.utc).isoformat() if isinstance(at, (int, float)) and not isinstance(at, bool) and at else None


def _state_name(raw: Any) -> str:
    text = str(raw or "").strip()
    if text.startswith("stopped"):
        return "stopped"
    head = text.split(":", 1)[0].strip()
    return head if head in ("ok", "waiting", "compare", "unknown", "gone") else "waiting"


def _new_clan() -> dict[str, Any]:
    return {
        "share": [], "cursor": 0, "sent": None, "state": "waiting", "trouble": None,
        "name": "Clan Radar app", "known": False, "trips": True,
        "app": {}, "people": {}, "homes": {}, "loc": {},
    }


def _new_state() -> dict[str, Any]:
    return {
        "phase": "off", "link": None, "expires": None, "digits": None,
        "account": None, "home": None, "trouble": None, "clans": {},
    }


def _member_points(fl: Any, mid: str, now: float) -> list[dict[str, Any]]:
    db = getattr(fl, "db", None)
    if db is None or not hasattr(db, "track"):
        return []
    try:
        rows = db.track(mid, 0, int(now) + 600, limit=circle_wire.MAX_POINTS)
    except Exception:  # noqa: BLE001
        return []
    out: list[dict[str, Any]] = []
    for row in rows or []:
        if isinstance(row, dict):
            p = row
        else:
            try:
                p = dict(zip(DB_FIELDS, row))
            except Exception:  # noqa: BLE001
                continue
        item = circle_wire.clean_point(p, now)
        if item is not None:
            out.append(item)
    out.sort(key=lambda q: q["tst"])
    return out[-circle_wire.MAX_POINTS:]


class CloudClans:
    """The linked-account manager. ``fl`` is the ClanRadar hub (or the test stand-in)."""

    def __init__(self, fl: Any, *, api: Callable | None = None, base_url: str | None = None,
                 state: dict[str, Any] | None = None, save: Callable[[dict[str, Any]], None] | None = None,
                 home_cls: Any = None) -> None:
        self.fl = fl
        self.hass = getattr(fl, "hass", None)
        self._api = api
        self.base_url = (
            base_url or getattr(fl, "app_url", None) or os.environ.get("CLANRADAR_APP_URL") or "https://clanradar.net"
        ).rstrip("/")
        self._save_cb = save
        self._store = None
        self._unsub = None
        self._busy = False
        self._home_cls = home_cls or home_keys.Home
        self.s = copy.deepcopy(state) if isinstance(state, dict) else _new_state()
        self._normalize()
        self._home = self._make_home()

    # ---------- state and lifecycle ----------
    def _normalize(self) -> None:
        if not isinstance(self.s, dict):
            self.s = _new_state()
        for key, value in _new_state().items():
            self.s.setdefault(key, copy.deepcopy(value))
        if self.s.get("phase") not in ("off", "pending_phone", "pending_confirm", "linked"):
            self.s["phase"] = "off"
        if not isinstance(self.s.get("clans"), dict):
            self.s["clans"] = {}
        for rec in self.s["clans"].values():
            if not isinstance(rec, dict):
                continue
            for key, value in _new_clan().items():
                rec.setdefault(key, copy.deepcopy(value))
            if not isinstance(rec.get("share"), list):
                rec["share"] = []
            for key in ("app", "people", "homes", "loc"):
                if not isinstance(rec.get(key), dict):
                    rec[key] = {}

    def _make_home(self) -> Any:
        home_state = copy.deepcopy(self.s.get("home"))
        return self._home_cls(self._http, state=home_state, save=self._on_home_state, now=lambda: int(time.time()))

    def _on_home_state(self, state: dict[str, Any]) -> None:
        self.s["home"] = copy.deepcopy(state)

    def _capture_home(self) -> None:
        if self._home is not None:
            self.s["home"] = copy.deepcopy(self._home.s)

    async def _save(self) -> None:
        self._normalize()
        if self._save_cb is not None:
            self._save_cb(copy.deepcopy(self.s))
        elif self._store is not None:
            await self._store.async_save(self.s)

    async def async_load(self) -> None:
        from datetime import timedelta  # noqa: PLC0415

        from homeassistant.helpers.event import async_track_time_interval  # noqa: PLC0415
        from homeassistant.helpers.storage import Store  # noqa: PLC0415

        self._store = Store(self.hass, 1, f"{DOMAIN}.cloud_clans")
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self.s = stored
            self._normalize()
            self._home = self._make_home()
        self._unsub = async_track_time_interval(self.hass, self._timer, timedelta(seconds=TICK_S))

    async def async_unload(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        await self._save()

    async def _timer(self, _now: Any = None) -> None:
        try:
            await self._tick()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Clan Radar linked-account tick failed")

    async def _exec(self, fn: Callable, *args: Any) -> Any:
        if self.hass is not None and hasattr(self.hass, "async_add_executor_job"):
            return await self.hass.async_add_executor_job(fn, *args)
        return fn(*args)

    def _kick(self) -> None:
        if self.hass is not None and hasattr(self.hass, "async_create_task"):
            self.hass.async_create_task(self._timer())

    # ---------- HTTP for the Home assistant executor ----------
    def _http(self, method: str, path: str, body: Any, token: str | None) -> tuple[int, Any]:
        if self._api is not None:
            return self._api(method, path, body, token)
        url = self.base_url + path
        parsed = urlparse(url)
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")):
            return 0, None
        headers = {"Accept": "application/json", "User-Agent": "ClanRadar"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if method in ("POST", "PUT", "PATCH"):
            data = json.dumps(body if body is not None else {}, separators=(",", ":"), ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
                raw = resp.read().decode()
                try:
                    answer = json.loads(raw) if raw else None
                except ValueError:
                    answer = None
                return int(resp.status), answer
        except urllib.error.HTTPError as err:
            raw = err.read().decode()
            try:
                answer = json.loads(raw) if raw else None
            except ValueError:
                answer = None
            return int(err.code), answer
        except Exception:  # noqa: BLE001
            return 0, None

    # ---------- identity and admin helpers ----------
    def _is_admin(self, user: Any) -> bool:
        if user is None:
            return False
        if isinstance(user, dict):
            return bool(user.get("is_admin"))
        if getattr(user, "is_admin", False):
            return True
        try:
            from . import access  # noqa: PLC0415
            return bool(access.is_admin(self.fl, user))
        except Exception:  # noqa: BLE001
            return False

    def _require_admin(self, user: Any) -> None:
        if not self._is_admin(user):
            raise Refused("not_allowed")

    def _own(self, user: Any) -> list[str]:
        if user is None:
            return []
        manager = getattr(self.fl, "clans", None)
        if manager is not None and hasattr(manager, "_own"):
            try:
                return list(manager._own(user) or [])
            except Exception:  # noqa: BLE001
                return []
        return []

    def _home_label(self) -> str:
        manager = getattr(self.fl, "clans", None)
        if manager is not None and hasattr(manager, "home_label"):
            try:
                label = _clean_text(manager.home_label(), 60)
            except Exception:  # noqa: BLE001
                label = None
            if label:
                return label
        try:
            return _clean_text(self.hass.config.location_name, 60) or ""
        except Exception:  # noqa: BLE001
            return ""

    # ---------- link state machine ----------
    async def _reset(self) -> None:
        self.s = _new_state()
        self._home = self._make_home()
        await self._save()

    async def _expire_if_needed(self) -> bool:
        if self.s.get("phase") in ("pending_phone", "pending_confirm"):
            expires = self.s.get("expires")
            if isinstance(expires, (int, float)) and time.time() > expires:
                await self._reset()
                return True
        return False

    def _link_info(self) -> dict[str, Any]:
        phase = self.s.get("phase", "off")
        return {
            "phase": phase, "link": self.s.get("link"), "expires": self.s.get("expires"),
            "digits": self.s.get("digits"), "linked": phase == "linked",
            "account": self.s.get("account"), "trouble": self.s.get("trouble"),
        }

    async def async_link_start(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        await self._expire_if_needed()
        if self.s["phase"] == "linked":
            raise Refused("already_linked")
        if self.s["phase"] in ("pending_phone", "pending_confirm"):
            raise Refused("already_pending")

        def start() -> str:
            return self._home.start_link()

        try:
            link = await self._exec(start)
        except home_keys.Refused as err:
            if err.status == 0:
                raise Refused("offline") from None
            raise Refused(err.code or "stopped") from None
        except home_keys.Lie:
            raise Refused("stopped") from None
        except Exception:  # noqa: BLE001
            raise Refused("offline") from None
        self._capture_home()
        self.s.update(
            phase="pending_phone", link=link, expires=int(time.time()) + LINK_TTL_S,
            digits=None, account=None, trouble=None,
        )
        await self._save()
        return {"link": link, "expires": self.s["expires"]}

    async def async_link_poll(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        if self.s["phase"] == "off":
            raise Refused("no_link")
        if await self._expire_if_needed():
            raise Refused("link_expired")
        if self.s["phase"] == "pending_confirm":
            return self._link_info()
        if self.s["phase"] != "pending_phone":
            raise Refused("no_link")

        def poll() -> Any:
            return self._home.finish_link()

        try:
            digits = await self._exec(poll)
        except home_keys.Refused as err:
            if err.code == "cut_off" or err.status == 401:
                await self._reset()
                raise Refused("cut_off") from None
            if err.status == 404 or err.code in ("no_link", "link_expired", "expired"):
                await self._reset()
                raise Refused("link_expired") from None
            if err.status == 0:
                self.s["trouble"] = "offline"
                await self._save()
                return self._link_info()
            self.s["trouble"] = err.code or "stopped"
            await self._save()
            raise Refused(err.code or "stopped") from None
        except home_keys.Lie:
            raise Refused("bad_device") from None
        except Exception:  # noqa: BLE001
            self.s["trouble"] = "offline"
            await self._save()
            return self._link_info()
        self._capture_home()
        if digits is None:
            self.s["trouble"] = None
            await self._save()
            return self._link_info()
        self.s.update(
            phase="pending_confirm", digits=str(digits),
            account=(self._home.s or {}).get("account"), trouble=None,
        )
        await self._save()
        return self._link_info()

    async def async_link_confirm(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        if await self._expire_if_needed():
            raise Refused("link_expired")
        if self.s["phase"] != "pending_confirm" or not self.s.get("digits"):
            raise Refused("no_link")

        def confirm() -> None:
            self._home.confirm()

        try:
            await self._exec(confirm)
        except home_keys.Refused as err:
            if err.status == 0:
                raise Refused("offline") from None
            raise Refused(err.code or "stopped") from None
        self._capture_home()
        self.s.update(
            phase="linked", link=None, expires=None, digits=None,
            account=(self._home.s or {}).get("account") or self.s.get("account"), trouble=None,
        )
        await self._save()
        self._kick()
        return {}

    async def async_link_cancel(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        await self._reset()
        return {}

    async def async_link_remove(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        await self._reset()
        return {}

    # ---------- selection and sync ----------
    async def async_share(self, user: Any, clan: str, members: list[str]) -> dict[str, Any]:
        self._require_admin(user)
        if self.s["phase"] != "linked":
            raise Refused("not_linked")
        rec = self.s["clans"].get(clan)
        if not isinstance(rec, dict) or not rec.get("known") or rec.get("state") == "gone":
            raise Refused("no_clan")
        if not isinstance(members, list) or any(not isinstance(mid, str) for mid in members):
            raise Refused("not_found")
        unique: list[str] = []
        for mid in members:
            if mid in unique:
                continue
            if mid not in (getattr(self.fl, "members", None) or {}):
                raise Refused("not_found")
            unique.append(mid)
        if len(unique) > MAX_PEOPLE:
            raise Refused("too_many_people")
        rec["share"] = unique
        await self._save()
        return {}

    async def async_sync(self, user: Any) -> dict[str, Any]:
        self._require_admin(user)
        if self.s["phase"] != "linked":
            raise Refused("not_linked")
        await self._tick()
        return {}

    def _clear_clan_people(self, rec: dict[str, Any]) -> None:
        rec["app"] = {}
        rec["people"] = {}
        rec["homes"] = {}
        rec["loc"] = {}
        rec["trips"] = True

    def _circle_name(self, cid: str, c: dict[str, Any], k: dict[str, Any]) -> str | None:
        raw = c.get("sealedName")
        match = _SEALED_NAME.match(raw) if isinstance(raw, str) else None
        if not match:
            return None
        epoch = int(match.group(1))
        key = (self._home.s.get("keys") or {}).get(f"{cid}:{epoch}")
        if not key:
            return None
        try:
            opened = home_keys.open_message(match.group(2), cid, epoch, key, k)
            owner = ((k.get("pin") or {}).get("o") or {}).get("a")
            payload = opened.get("m")
            if opened.get("from") != owner or not isinstance(payload, dict) or list(payload.keys()) != ["circleName"]:
                return None
            return _clean_text(payload.get("circleName"), 60)
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _kind_of(k: dict[str, Any], account: str, device: str) -> str | None:
        person = (k.get("people") or {}).get(account)
        if not isinstance(person, dict):
            return None
        for cert in person.get("live") or []:
            if isinstance(cert, dict) and cert.get("d") == device:
                kind = cert.get("k")
                return kind if isinstance(kind, str) else None
        return None

    def _apply_roster(self, cid: str, rec: dict[str, Any], c: dict[str, Any], k: dict[str, Any]) -> None:
        members = {m.get("account"): m for m in (c.get("members") or []) if isinstance(m, dict)}
        app: dict[str, dict[str, Any]] = {}
        valid_ha: set[tuple[str, str]] = set()
        for account, person in (k.get("people") or {}).items():
            if not isinstance(account, str) or not isinstance(person, dict):
                continue
            member = members.get(account) or {}
            name = _clean_text(member.get("username"), 60) or account
            app[account] = {"name": name}
            for cert in person.get("live") or []:
                if isinstance(cert, dict) and cert.get("k") == "ha" and isinstance(cert.get("d"), str):
                    valid_ha.add((account, cert["d"]))
        rec["app"] = app
        rec["loc"] = {account: pos for account, pos in (rec.get("loc") or {}).items() if account in app}
        rec["homes"] = {
            key: home for key, home in (rec.get("homes") or {}).items()
            if (home.get("account"), home.get("device")) in valid_ha
        }
        rec["people"] = {
            pid: person for pid, person in (rec.get("people") or {}).items()
            if (person.get("account"), person.get("device")) in valid_ha
        }
        current = [m for m in members.values() if m.get("account") in app]
        rec["trips"] = all(bool(m.get("trips")) for m in current) if current else True

    def _apply_states(self, states: Any) -> None:
        if not isinstance(states, dict):
            states = {}
        for cid, raw in states.items():
            if not isinstance(cid, str):
                continue
            rec = self.s["clans"].setdefault(cid, _new_clan())
            state = _state_name(raw)
            rec["state"] = state
            rec["known"] = state != "gone"
            text = str(raw or "")
            rec["trouble"] = None if state == "ok" else (
                state if state in ("waiting", "compare") else (text.split(":", 1)[1].strip() if ":" in text else state)
            )
            if state == "gone":
                self._clear_clan_people(rec)
                rec["known"] = False
                continue
            seen = (getattr(self._home, "seen", None) or {}).get(cid)
            if seen and state in ("ok", "waiting", "compare", "unknown"):
                c, k = seen
                if isinstance(c, dict) and isinstance(k, dict):
                    name = self._circle_name(cid, c, k)
                    rec["name"] = name or rec.get("name") or "Clan Radar app"
                    self._apply_roster(cid, rec, c, k)
        for cid, rec in self.s["clans"].items():
            if cid not in states:
                rec["state"] = "gone"
                rec["trouble"] = None
                rec["known"] = False
                self._clear_clan_people(rec)

    def _take_message(self, cid: str, rec: dict[str, Any], msg: dict[str, Any], now: float) -> None:
        seen = (getattr(self._home, "seen", None) or {}).get(cid)
        if not seen:
            return
        _c, k = seen
        account = msg.get("from")
        device = msg.get("device")
        if not isinstance(account, str) or not isinstance(device, str):
            return
        if device == ((self._home.s or {}).get("dev") or {}).get("id"):
            return
        kind = self._kind_of(k, account, device)
        if kind not in ("phone", "ha"):
            return
        stamp = msg.get("t")
        try:
            stamp_i = int(stamp)
        except (TypeError, ValueError):
            return
        message = msg.get("m")
        if kind == "phone":
            pts = circle_wire.read_loc(message, "phone", now)
            if not pts:
                return
            newest = pts[-1]
            loc = (rec.get("loc") or {}).get(account) or {}
            if newest["tst"] >= int(loc.get("tst") or 0):
                rec.setdefault("loc", {})[account] = newest
            return
        parsed = circle_wire.read_home(message, "ha", now)
        if parsed is None:
            return
        homes = rec.setdefault("homes", {})
        people = rec.setdefault("people", {})
        from_key = f"{account}|{device}"
        prev = homes.get(from_key) if isinstance(homes.get(from_key), dict) else None
        prev_t = prev.get("t", -1) if prev else -1
        listed = {p["rid"] for p in parsed["people"]}
        if stamp_i < prev_t:
            for p in parsed["people"]:
                pid = self._remote_pid(cid, device, p["rid"])
                was = people.get(pid)
                if not was:
                    continue
                newest = p["pts"][-1] if p["pts"] else None
                if newest and newest["tst"] >= ((was.get("last") or {}).get("tst") or 0):
                    was["last"] = newest
                    was["snap"] = p["snap"]
            return
        homes[from_key] = {
            "t": stamp_i, "name": parsed["name"], "listed": sorted(listed),
            "account": account, "device": device,
        }
        for pid in list(people):
            person = people[pid]
            if person.get("account") == account and person.get("device") == device and person.get("uid") not in listed:
                people.pop(pid, None)
        for p in parsed["people"]:
            pid = self._remote_pid(cid, device, p["rid"])
            was = people.get(pid)
            newest = p["pts"][-1] if p["pts"] else None
            last = newest if newest and newest["tst"] >= ((was or {}).get("last") or {}).get("tst", 0) else ((was or {}).get("last") if was else None)
            people[pid] = {
                "id": pid, "uid": p["rid"], "name": p["name"], "kid": p["kid"],
                "home": parsed["name"] or "Home Assistant", "account": account, "device": device,
                "snap": p["snap"], "last": last,
            }

    @staticmethod
    def _remote_pid(cid: str, device: str, rid: str) -> str:
        return "clan_" + hashlib.sha256(f"{cid}:{device}:{rid}".encode()).hexdigest()[:12]

    def _build_home_message(self, cid: str, rec: dict[str, Any], now: float, history: bool) -> dict[str, Any]:
        share = [mid for mid in rec.get("share", []) if mid in (getattr(self.fl, "members", None) or {})]
        members = getattr(self.fl, "members", None) or {}
        manager = getattr(self.fl, "clans", None)
        dev_id = ((self._home.s or {}).get("dev") or {}).get("id") or ""
        people: list[dict[str, Any]] = []
        for mid in share[:MAX_PEOPLE]:
            member = members.get(mid)
            if not isinstance(member, dict):
                continue
            name = _clean_text(member.get("name"), 60)
            if not name:
                continue
            pts = _member_points(self.fl, mid, now)
            if not history and pts:
                pts = [pts[-1]]
            last = pts[-1] if pts else None
            raw_snap = None
            if manager is not None and hasattr(manager, "_snap"):
                try:
                    raw_snap = manager._snap(mid)
                except Exception:  # noqa: BLE001
                    raw_snap = None
            if not isinstance(raw_snap, dict):
                raw_snap = {"status": "online", "motion": None, "quiet": None, "since": None,
                            "place": "not_home", "charging": None, "drive_home_miles": None,
                            "drive_home_minutes": None}
            if not raw_snap.get("pin") and last:
                raw_snap = {**raw_snap, "pin": {"lat": last["lat"], "lon": last["lon"], "acc": last.get("acc")}}
            snap = circle_wire.clean_snap(raw_snap, now)
            pid = "clan_" + hashlib.sha256(
                f"circle:{cid}:home:{dev_id}:member:{mid}".encode()
            ).hexdigest()[:12]
            people.append({"id": pid, "name": name, "kid": member.get("kid") is True, "snap": snap, "pts": pts})
        return {"t": "home", "v": 1, "name": self._home_label(), "people": people[:MAX_PEOPLE]}

    async def _maybe_send(self, cid: str, rec: dict[str, Any], now: float) -> None:
        share = [mid for mid in rec.get("share", []) if mid in (getattr(self.fl, "members", None) or {})]
        if rec.get("sent") is None and not share:
            return
        history = bool(rec.get("trips", True))
        message = self._build_home_message(cid, rec, now, history)
        text = home_keys.canonical(message)
        if text == rec.get("sent"):
            return

        def send() -> bool:
            return bool(self._home.send(cid, message))

        try:
            ok = await self._exec(send)
        except home_keys.Refused as err:
            if err.code == "cut_off" or err.status == 401:
                await self._reset()
                raise
            rec["trouble"] = "offline" if err.status == 0 else "waiting"
            return
        except home_keys.Lie:
            rec["trouble"] = "stopped"
            return
        self._capture_home()
        if ok:
            rec["sent"] = text
            rec["trouble"] = None
        else:
            rec["trouble"] = "waiting"

    async def _tick(self) -> None:
        if self._busy:
            return
        if self.s["phase"] in ("pending_phone", "pending_confirm"):
            await self._expire_if_needed()
            return
        if self.s["phase"] != "linked":
            return
        self._busy = True
        try:
            try:
                states = await self._exec(lambda: self._home.sync())
            except home_keys.Refused as err:
                if err.code == "cut_off" or err.status == 401:
                    await self._reset()
                    return
                self.s["trouble"] = "offline" if err.status == 0 else "stopped"
                await self._save()
                return
            except home_keys.Lie:
                self.s["trouble"] = "stopped"
                await self._save()
                return
            except Exception:  # noqa: BLE001
                self.s["trouble"] = "offline"
                await self._save()
                return
            self._capture_home()
            self._apply_states(states)
            now = time.time()
            for cid, rec in list(self.s["clans"].items()):
                if rec.get("state") != "ok" or not rec.get("known"):
                    continue
                cursor = rec.get("cursor", 0)
                try:
                    out = await self._exec(lambda cid=cid, cursor=cursor: self._home.read(cid, cursor))
                except home_keys.Refused as err:
                    if err.code == "cut_off" or err.status == 401:
                        await self._reset()
                        return
                    if err.status == 0:
                        rec["trouble"] = "offline"
                        continue
                    rec["state"] = "stopped"
                    rec["trouble"] = err.code or "stopped"
                    continue
                except Exception:  # noqa: BLE001
                    rec["state"] = "stopped"
                    rec["trouble"] = "stopped"
                    continue
                if not (isinstance(out, tuple) and len(out) >= 4):
                    continue
                messages, _bad, new_cursor, behind = out
                if behind:
                    rec["trouble"] = "waiting"
                    continue
                for msg in messages or []:
                    if isinstance(msg, dict):
                        self._take_message(cid, rec, msg, now)
                try:
                    rec["cursor"] = int(new_cursor)
                except (TypeError, ValueError):
                    pass
                await self._save()
            for cid, rec in list(self.s["clans"].items()):
                if rec.get("state") != "ok" or not rec.get("known"):
                    continue
                try:
                    await self._maybe_send(cid, rec, now)
                except home_keys.Refused as err:
                    if err.code == "cut_off" or err.status == 401:
                        return
                    rec["trouble"] = "offline" if err.status == 0 else "waiting"
            self.s["trouble"] = None
            await self._save()
        finally:
            self._busy = False

    # ---------- card info and synthetic states ----------
    def _visible(self, user: Any, rec: dict[str, Any]) -> bool:
        if self._is_admin(user):
            return True
        own = set(self._own(user))
        return bool(own and own & set(rec.get("share") or []))

    def card_info(self, user: Any) -> dict[str, Any]:
        admin = self._is_admin(user)
        phase = self.s.get("phase", "off")
        out: dict[str, Any] = {"phase": phase, "clans": []}
        if admin:
            out.update(
                link=self.s.get("link"), expires=self.s.get("expires"),
                digits=self.s.get("digits"), account=self.s.get("account"),
                trouble=self.s.get("trouble"),
            )
        members = getattr(self.fl, "members", None) or {}
        clans: list[dict[str, Any]] = []
        for cid, rec in self.s.get("clans", {}).items():
            if not isinstance(rec, dict) or not self._visible(user, rec):
                continue
            if not admin and rec.get("state") == "gone":
                continue
            shared = [
                {"member": mid, "name": (members.get(mid) or {}).get("name") or mid}
                for mid in rec.get("share", []) if mid in members
            ]
            people = [
                {"id": p.get("id"), "name": p.get("name"), "home": p.get("home"), "kid": bool(p.get("kid"))}
                for p in (rec.get("people") or {}).values() if isinstance(p, dict)
            ]
            app = [
                {"account": account, "name": entry.get("name") or account}
                for account, entry in (rec.get("app") or {}).items() if isinstance(entry, dict)
            ]
            clans.append({
                "id": cid, "name": rec.get("name") or "Clan Radar app",
                "state": rec.get("state"), "app": app, "shared": shared,
                "people": people, "trips": bool(rec.get("trips", True)),
                "trouble": rec.get("trouble"),
            })
        clans.sort(key=lambda c: (str(c["name"]).lower(), c["id"]))
        out["clans"] = clans
        return out

    def states(self, user: Any) -> list[dict[str, Any]]:
        """Card-only synthetic states for app people and people from other linked homes."""
        out: list[dict[str, Any]] = []
        now = time.time()
        for cid, rec in (self.s.get("clans") or {}).items():
            if not isinstance(rec, dict) or not rec.get("known") or not self._visible(user, rec):
                continue
            for account, entry in (rec.get("app") or {}).items():
                pos = (rec.get("loc") or {}).get(account)
                if not isinstance(pos, dict) or not isinstance(pos.get("lat"), (int, float)) or not isinstance(pos.get("lon"), (int, float)):
                    continue
                at = pos.get("tst") if isinstance(pos.get("tst"), (int, float)) else now
                out.append({
                    "entity_id": f"device_tracker.{DOMAIN}_cloud_app_{account}",
                    "state": "not_home",
                    "attributes": {
                        "friendly_name": (entry or {}).get("name") or account, "source_type": "gps",
                        "member_id": account, "fl_clan": cid, "fl_remote": True, "fl_home": "Clan Radar app",
                        "status": "online", "motion": None, "latitude": float(pos["lat"]), "longitude": float(pos["lon"]),
                        "gps_accuracy": pos.get("acc") if isinstance(pos.get("acc"), (int, float)) else 0,
                        "last_seen": _iso(at),
                    },
                    "last_changed": _iso(at), "last_updated": _iso(at),
                })
            for pid, p in (rec.get("people") or {}).items():
                if not isinstance(p, dict):
                    continue
                snap = p.get("snap") if isinstance(p.get("snap"), dict) else {}
                last = p.get("last") if isinstance(p.get("last"), dict) else {}
                pin = snap.get("pin")
                if not isinstance(pin, dict):
                    pin = {"lat": last["lat"], "lon": last["lon"], "acc": last.get("acc")} if isinstance(last.get("lat"), (int, float)) and isinstance(last.get("lon"), (int, float)) else None
                a: dict[str, Any] = {
                    "friendly_name": p.get("name") or pid, "source_type": "gps", "member_id": pid,
                    "fl_clan": cid, "fl_remote": True, "fl_home": p.get("home") or "Home Assistant",
                    "status": snap.get("status") or "waiting_for_phone", "motion": snap.get("motion"),
                }
                if pin:
                    a.update(latitude=float(pin["lat"]), longitude=float(pin["lon"]), gps_accuracy=pin.get("acc") or 0)
                if last:
                    a["last_seen"] = _iso(last.get("tst"))
                    if last.get("batt") is not None:
                        a["battery_level"] = last["batt"]
                    if isinstance(last.get("vel"), (int, float)):
                        a["speed"] = round(max(0.0, last["vel"]) / 3.6, 2)
                    if last.get("cog") is not None:
                        a["heading"] = last["cog"]
                for key in ("quiet", "charging", "drive_home_miles", "drive_home_minutes"):
                    if snap.get(key) is not None:
                        a[key] = snap[key]
                if snap.get("since"):
                    a["since"] = _iso(snap["since"])
                changed = _iso((last or {}).get("tst") or p.get("heard") or now)
                out.append({
                    "entity_id": f"device_tracker.{DOMAIN}_cloud_{pid}",
                    "state": (snap.get("place") or "not_home") if pin else "unknown",
                    "attributes": a, "last_changed": changed, "last_updated": _iso((last or {}).get("tst") or changed),
                })
        return out
