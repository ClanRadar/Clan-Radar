"""Share a home's clans with people using the Clan Radar app.

This is the Home Assistant side of the server's ``/v1/home*`` routes. The home makes and keeps
the clan keys; the server only passes signed lists and locked keys on. App users join with an
invite link whose secret the server never sees. The home signs who is in the clan, locks the
clan key for each of their phones, and reads and sends sealed messages through the server.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import time
from typing import Any, Callable

from . import circles, home_keys
from .clans import Refused, person_id
from .const import DOMAIN
from .db import FIELDS as DB_FIELDS

_LOGGER = logging.getLogger(__name__)

TICK_S = 10
MAX_INVITE_HOURS = 48


class _Offline(Exception):
    """The app server could not be reached."""


class _ApiError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


def _new_state() -> dict[str, Any]:
    return {
        "enabled": False,
        "dev": None,
        "token": None,
        "account": None,
        "limit": 16,
        "used": 0,
        "clans": {},
        "keys": {},
        "seen": {},
        "trouble": None,
    }


class AppClans:
    """The home's app-sharing clans. ``fl`` is the ClanRadar hub (or the test harness's stand-in)."""

    def __init__(self, fl: Any, *, api: Callable | None = None, base_url: str | None = None,
                 state: dict[str, Any] | None = None, save: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.fl = fl
        self.hass = getattr(fl, "hass", None)
        self._api = api
        self.base_url = (base_url or getattr(fl, "app_url", None) or os.environ.get("CLANRADAR_APP_URL") or "https://clanradar.net").rstrip("/")
        self._save_cb = save
        self._store = None
        self._unsub = None
        self._synced = 0.0
        self._next = 0.0
        self.s = copy.deepcopy(state) if state is not None else _new_state()
        self._normalize()
        self.keys = self  # tests and callers read `c.keys.s`

    def _normalize(self) -> None:
        base = _new_state()
        if not isinstance(self.s, dict):
            self.s = base
        for k, v in base.items():
            self.s.setdefault(k, copy.deepcopy(v))
        for k in ("clans", "keys", "seen"):
            if not isinstance(self.s.get(k), dict):
                self.s[k] = {}
        if not isinstance(self.s.get("clans"), dict):
            self.s["clans"] = {}

    # ---------- lifecycle ----------
    async def async_load(self) -> None:
        """Real Home Assistant: load the saved state and run every few seconds."""
        from datetime import timedelta

        from homeassistant.helpers.event import async_track_time_interval
        from homeassistant.helpers.storage import Store

        self._store = Store(self.hass, 1, f"{DOMAIN}.app_clans")
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self.s = stored
            self._normalize()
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
            _LOGGER.exception("Clan Radar app sharing tick failed")

    async def _save(self) -> None:
        self._normalize()
        if self._save_cb is not None:
            self._save_cb(copy.deepcopy(self.s))
        elif self._store is not None:
            await self._store.async_save(self.s)

    # ---------- HTTP ----------
    async def _request(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        token = self.s.get("token")
        if self._api is not None:
            status, answer = await self._api(method, path, body, token)
        else:
            import aiohttp  # noqa: PLC0415
            from homeassistant.helpers.aiohttp_client import async_get_clientsession  # noqa: PLC0415

            headers: dict[str, str] = {}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            # Fastify refuses a POST/PUT with no content type (415); send an empty JSON object for body-less writes.
            json_body = body if body is not None else ({} if method in ("POST", "PUT", "PATCH") else None)
            if json_body is not None:
                headers["Content-Type"] = "application/json"
                json_kw = {"json": json_body}
            else:
                json_kw = {}
            session = async_get_clientsession(self.hass)
            async with session.request(method, self.base_url + path, headers=headers, **json_kw,
                                       timeout=aiohttp.ClientTimeout(total=30)) as response:
                status = response.status
                text = await response.text()
                try:
                    answer = json.loads(text) if text else None
                except ValueError:
                    answer = None
        if status == 0 or (answer is None and status != 200):
            raise _Offline()
        return status, answer

    async def _ok(self, method: str, path: str, body: Any = None) -> Any:
        status, answer = await self._request(method, path, body)
        if status != 200:
            raise _ApiError(status, (answer or {}).get("error", "server"))
        return answer

    # ---------- local clan helpers ----------
    def _local_clan(self, cid: str) -> dict[str, Any] | None:
        manager = getattr(self.fl, "clans", None)
        clans = getattr(manager, "clans", None) or {}
        return clans.get(cid)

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

    def _record(self, cid: str) -> dict[str, Any] | None:
        for rec in self.s.get("clans", {}).values():
            if rec.get("local") == cid:
                return rec
        return None

    async def _ensure_home(self) -> None:
        if not self.s.get("dev"):
            self.s["dev"] = home_keys.new_device()
        if self.s.get("token") and self.s.get("account"):
            return
        dev = self.s["dev"]
        at = int(time.time())
        text = f"clanradar/home/1|{dev['i']}|{dev['x']}|{at}"
        body = {"signPublic": dev["i"], "boxPublic": dev["x"], "at": at, "sig": circles.sign_text(dev, text)}
        answer = await self._ok("POST", "/v1/homes", body)
        self.s.update(token=answer["token"], account=answer["id"], limit=int(answer.get("limit", 16)))
        await self._save()

    async def _ensure_clan(self, cid: str) -> dict[str, Any]:
        rec = self._record(cid)
        if rec is not None:
            return rec
        local = self._local_clan(cid)
        if local is None:
            raise Refused("no_clan")
        answer = await self._ok("POST", "/v1/home/clans")
        sid = answer["id"]
        epoch = int(answer.get("epoch", 1))
        key = circles.new_key()
        rec = {
            "local": cid, "sid": sid, "epoch": epoch, "ver": 1, "key": key,
            "phones": {}, "accounts": {}, "invites": {}, "cursor": 0,
            "name": local.get("name") or "Clan", "sent_ver": None, "sent_epoch": None, "sent_name": None,
        }
        self.s["clans"][sid] = rec
        self.s["keys"][f"{sid}:{epoch}"] = key
        await self._save()
        return rec

    def _rotate(self, rec: dict[str, Any]) -> None:
        rec["epoch"] = int(rec["epoch"]) + 1
        rec["key"] = circles.new_key()
        rec["ver"] = int(rec.get("ver", 1)) + 1
        self.s["keys"][f"{rec['sid']}:{rec['epoch']}"] = rec["key"]

    # ---------- signed state and keys ----------
    def _state_parts(self, rec: dict[str, Any], local: dict[str, Any]) -> tuple[str, str, str, list[dict[str, Any]]]:
        dev = self.s["dev"]
        phones = []
        keys = []
        for account, devices in (rec.get("phones") or {}).items():
            listed = []
            for device_id, pair in devices.items():
                listed.append({"i": pair["i"], "x": pair["x"]})
                keys.append({"device": device_id, "epoch": int(rec["epoch"]), "sealed": circles.seal_key(rec["key"], pair["x"])})
            if listed:
                phones.append({"a": account, "d": listed})
        state = {
            "v": 1, "t": "clan", "c": rec["sid"],
            "h": {"i": dev["i"], "x": dev["x"]},
            "n": int(rec["ver"]), "e": int(rec["epoch"]),
            "k": {str(rec["epoch"]): circles.key_hash(rec["key"])},
            "p": phones, "x": [],
        }
        state_text = home_keys.canonical(state)
        sig = circles.sign_text(dev, state_text)
        envelope = circles.seal_envelope(rec["sid"], rec["epoch"], rec["key"], dev,
                                         {"name": local.get("name") or "Clan"}, int(time.time()))
        sealed_name = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False)
        return state_text, sig, sealed_name, keys

    async def _put_clan(self, rec: dict[str, Any], local: dict[str, Any], done: list[int]) -> None:
        state_text, sig, sealed_name, keys = self._state_parts(rec, local)
        await self._ok("PUT", f"/v1/home/clans/{rec['sid']}", {
            "epoch": int(rec["epoch"]), "state": state_text, "sig": sig,
            "sealedName": sealed_name, "keys": keys, "done": done,
        })
        rec["sent_ver"] = int(rec["ver"])
        rec["sent_epoch"] = int(rec["epoch"])
        rec["sent_name"] = local.get("name") or "Clan"
        rec["name"] = local.get("name") or "Clan"

    # ---------- points and messages ----------
    def _member_points(self, mid: str, now: float) -> list[dict[str, Any]]:
        try:
            rows = self.fl.db.track(mid, 0, int(now) + 600, limit=circles.MAX_POINTS)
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
            try:
                tst = int(p.get("tst"))
                lat = float(p.get("lat"))
                lon = float(p.get("lon"))
            except (TypeError, ValueError):
                continue
            if tst < 0 or tst > int(now) + 600 or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            item: dict[str, Any] = {"tst": tst, "lat": lat, "lon": lon}
            for field in ("acc", "vel", "alt", "cog", "batt", "bs", "conn", "trig"):
                if p.get(field) is not None:
                    item[field] = p[field]
            item["backfilled"] = 1 if p.get("backfilled") else 0
            out.append(item)
        out.sort(key=lambda q: q["tst"])
        return out[-circles.MAX_POINTS:]

    def _home_message(self, rec: dict[str, Any], local: dict[str, Any], now: float) -> dict[str, Any]:
        history = all(bool(a.get("trips")) for a in (rec.get("accounts") or {}).values())
        people = []
        members = getattr(self.fl, "members", {}) or {}
        for mid, entry in (local.get("people") or {}).items():
            if not isinstance(entry, dict) or not entry.get("ok"):
                continue
            member = members.get(mid)
            if not member:
                continue
            pts = self._member_points(mid, now)
            if not history and pts:
                pts = [pts[-1]]
            last = pts[-1] if pts else None
            snap = {
                "status": "online", "motion": None, "quiet": None, "since": None,
                "place": "not_home", "charging": None, "drive_home_miles": None,
                "drive_home_minutes": None,
                "pin": {"lat": last["lat"], "lon": last["lon"], "acc": last.get("acc")} if last else None,
            }
            people.append({
                "id": person_id(rec["sid"], self.s.get("account") or "home", mid),
                "name": member.get("name") or mid,
                "kid": bool(member.get("kid")),
                "snap": snap, "pts": pts,
            })
        return {"t": "home", "v": 1, "name": local.get("name") or "Clan", "people": people}

    async def _send_home(self, rec: dict[str, Any], local: dict[str, Any], force: bool = False) -> None:
        if not rec.get("accounts"):
            return
        message = self._home_message(rec, local, time.time())
        text = home_keys.canonical(message)
        if not force and rec.get("sent_home") == text:
            return
        dev = self.s["dev"]
        envelope = circles.seal_envelope(rec["sid"], rec["epoch"], rec["key"], dev, message, int(time.time()))
        await self._ok("POST", f"/v1/home/clans/{rec['sid']}/envelopes", [{
            "epoch": int(rec["epoch"]), "device": dev["id"], "sealed": envelope["sealed"],
        }])
        rec["sent_home"] = text

    async def _read_clan(self, rec: dict[str, Any]) -> None:
        sid = rec["sid"]
        devices = {dev_id: pair["i"] for phones in (rec.get("phones") or {}).values() for dev_id, pair in phones.items()}
        for _ in range(50):
            answer = await self._ok("GET", f"/v1/home/clans/{sid}/envelopes?after={int(rec.get('cursor', 0))}")
            envelopes = answer.get("envelopes") or []
            if not envelopes:
                break
            moved = False
            for env in envelopes:
                try:
                    seq = int(env.get("seq"))
                except (TypeError, ValueError):
                    continue
                if seq > int(rec.get("cursor", 0)):
                    rec["cursor"] = seq
                    moved = True
                if env.get("device") == self.s["dev"]["id"]:
                    continue
                key = self.s["keys"].get(f"{sid}:{env.get('epoch')}")
                if not key:
                    continue
                try:
                    message, dev_id, tst = circles.open_envelope(env, sid, int(env.get("epoch")), key, devices)
                except Exception:  # noqa: BLE001
                    continue
                account = next((a for a, phones in (rec.get("phones") or {}).items() if dev_id in phones), None)
                if not account:
                    continue
                if isinstance(message, dict) and message.get("t") == "loc" and isinstance(message.get("pts"), list):
                    pts = [p for p in message["pts"] if isinstance(p, dict)
                           and isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lon"), (int, float))
                           and isinstance(p.get("tst"), (int, float))]
                    if pts:
                        newest = max(pts, key=lambda p: p["tst"])
                        seen = self.s["seen"].setdefault(account, {})
                        if float(newest["tst"]) >= float(seen.get("tst") or 0):
                            seen.update(lat=float(newest["lat"]), lon=float(newest["lon"]), tst=int(newest["tst"]),
                                        state="not_home", name=(rec.get("accounts", {}).get(account) or {}).get("username")
                                        or seen.get("name") or account)
                elif isinstance(message, dict) and message.get("t") == "loc":
                    pass
            if not answer.get("more") or not moved:
                break

    async def _sync_clan(self, rec: dict[str, Any], local: dict[str, Any], sc: dict[str, Any]) -> dict[str, Any]:
        sid = rec["sid"]
        work = copy.deepcopy(rec)
        members = {m["account"]: m for m in (sc.get("members") or []) if isinstance(m, dict) and m.get("account")}
        work.setdefault("accounts", {})
        work.setdefault("phones", {})
        work.setdefault("invites", {})
        changed = rotate = False
        done: list[int] = []

        # New phones leave a locked hello with the invite's secret.
        for hello in sc.get("hellos") or []:
            if not isinstance(hello, dict):
                continue
            lookup = hello.get("link")
            invite = (work.get("invites") or {}).get(lookup)
            account = hello.get("account")
            if not invite or not account:
                continue
            try:
                opened = circles.unlock_with(invite["secret"], hello.get("sealed", ""))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(opened, dict) or opened.get("v") != 1 or opened.get("clan") != sid or opened.get("account") != account:
                continue
            pair = opened.get("d") or {}
            try:
                i, x = str(pair["i"]), str(pair["x"])
                if len(home_keys.unb64(i)) != 32 or len(home_keys.unb64(x)) != 32:
                    continue
                dev_id = home_keys.device_id(i)
            except Exception:  # noqa: BLE001
                continue
            work["phones"].setdefault(account, {})[dev_id] = {"i": i, "x": x}
            work["invites"].pop(lookup, None)
            if isinstance(hello.get("n"), int):
                done.append(hello["n"])
            changed = rotate = True

        # Who the server says is in the clan now.
        for account in list(work["accounts"]):
            if account not in members:
                work["accounts"].pop(account, None)
                work["phones"].pop(account, None)
                self.s["seen"].pop(account, None)
                changed = rotate = True
        for account, member in members.items():
            prev = work["accounts"].get(account)
            active = set(member.get("devices") or [])
            if prev is None:
                changed = rotate = True
            else:
                if set(prev.get("devices") or []) != active:
                    changed = rotate = True
                if bool(prev.get("trips")) != bool(member.get("trips")):
                    changed = True
            phones = work["phones"].get(account, {})
            for dev_id in list(phones):
                if dev_id not in active:
                    phones.pop(dev_id, None)
                    changed = rotate = True
            if phones:
                work["phones"][account] = phones
            else:
                work["phones"].pop(account, None)
            username = member.get("username") or account
            work["accounts"][account] = {"username": username, "trips": bool(member.get("trips")), "devices": sorted(active)}
            seen = self.s["seen"].setdefault(account, {})
            seen["name"] = username
            seen.setdefault("state", "not_home")

        if rotate:
            self._rotate(work)
        name = local.get("name") or "Clan"
        if work.get("name") != name:
            work["name"] = name
            work["ver"] = int(work.get("ver", 1)) + 1
            changed = True
        need_put = bool(done or changed or rotate or work.get("sent_ver") != work.get("ver")
                        or work.get("sent_epoch") != work.get("epoch") or work.get("sent_name") != name)
        if need_put:
            await self._put_clan(work, local, done)
        self.s["clans"][sid] = work
        await self._save()
        await self._read_clan(work)
        await self._send_home(work, local, force=bool(done))
        await self._save()
        return work

    # ---------- periodic round ----------
    async def _tick(self, _now: Any = None) -> None:
        if not self.s.get("enabled"):
            self._synced = time.time()
            return
        try:
            await self._ensure_home()
            info = await self._ok("GET", "/v1/home")
            self.s["used"] = int(info.get("used", 0))
            self.s["limit"] = int(info.get("limit", self.s.get("limit", 16)))
            server_clans = {c["id"]: c for c in (info.get("clans") or []) if isinstance(c, dict) and c.get("id")}
            for sid, rec in list(self.s["clans"].items()):
                local = self._local_clan(rec.get("local", ""))
                if local is None:
                    await self._ok("DELETE", f"/v1/home/clans/{sid}")
                    self.s["clans"].pop(sid, None)
                    continue
                sc = server_clans.get(sid)
                if sc is None:
                    # The server no longer has this clan: make it again; the next round sends its state.
                    self.s["clans"].pop(sid, None)
                    await self._ensure_clan(rec["local"])
                    continue
                await self._sync_clan(rec, local, sc)
            self.s["trouble"] = None
        except _Offline:
            self.s["trouble"] = "app_unreachable"
        except _ApiError as err:
            self.s["trouble"] = "app_unreachable" if err.status == 0 else err.code
        await self._save()
        self._synced = time.time()

    # ---------- card / tests helpers ----------
    def info(self) -> dict[str, Any] | None:
        if not self.s.get("enabled"):
            return None
        users: dict[str, dict[str, Any]] = {}
        invites: list[dict[str, Any]] = []
        clans: dict[str, dict[str, Any]] = {}
        now = time.time()
        for rec in self.s.get("clans", {}).values():
            local = rec.get("local")
            clan_users: list[dict[str, Any]] = []
            clan_invites: list[dict[str, Any]] = []
            for account, member in (rec.get("accounts") or {}).items():
                name = member.get("username") or account
                ready = bool((rec.get("phones") or {}).get(account))
                user = users.setdefault(account, {"id": account, "name": name, "ready": False, "trips": False})
                user["trips"] = bool(user["trips"] or member.get("trips"))
                user["ready"] = bool(user["ready"] or ready)
                clan_users.append({"id": account, "name": name, "ready": ready, "trips": bool(member.get("trips"))})
            for invite in (rec.get("invites") or {}).values():
                if float(invite.get("expires", 0)) > now:
                    item = {"link": invite["link"], "expires": int(invite["expires"])}
                    invites.append(item)
                    clan_invites.append(item)
            if local:
                clans[local] = {"users": clan_users, "invites": clan_invites}
        result: dict[str, Any] = {
            "used": int(self.s.get("used", len(users))),
            "limit": int(self.s.get("limit", 16)),
            "users": list(users.values()),
            "invites": invites,
            "enabled": True,
            "clans": clans,
        }
        if self.s.get("trouble"):
            result["trouble"] = self.s["trouble"]
        return result

    def card_info(self, user: Any) -> dict[str, Any] | None:
        """What the card shows an admin: app sharing status for the home and for each local clan."""
        if not self._is_admin(user):
            return None
        result = self.info()
        if result is not None:
            return result
        return {
            "used": 0, "limit": int(self.s.get("limit", 16)), "users": [], "invites": [],
            "enabled": False, "clans": {},
        }

    def seen(self) -> dict[str, dict[str, Any]]:
        return self.s.get("seen", {})

    # ---------- actions ----------
    async def async_turn_on(self, user: Any, cid: str) -> None:
        self._require_admin(user)
        if self._local_clan(cid) is None:
            raise Refused("no_clan")
        self.s["enabled"] = True
        try:
            await self._ensure_home()
            rec = await self._ensure_clan(cid)
            await self._put_clan(rec, self._local_clan(cid) or {}, [])
        except _Offline as err:
            raise Refused("offline") from err
        except _ApiError as err:
            raise Refused(err.code) from err
        await self._save()

    async def async_turn_off(self, user: Any, cid: str) -> None:
        self._require_admin(user)
        try:
            if self.s.get("token"):
                await self._ok("DELETE", "/v1/home")
        except _Offline:  # the server forgets a home after a while anyway; turning off locally still works
            pass
        except _ApiError:
            pass
        limit = int(self.s.get("limit", 16))
        self.s = _new_state()
        self.s["limit"] = limit
        self.keys = self
        await self._save()

    async def async_app_invite(self, user: Any, cid: str) -> dict[str, str]:
        self._require_admin(user)
        if not self.s.get("enabled"):
            raise Refused("app_off")
        if int(self.s.get("used", 0)) >= int(self.s.get("limit", 16)):
            raise Refused("app_full")
        try:
            await self._ensure_home()
            rec = await self._ensure_clan(cid)
            local = self._local_clan(cid)
            if local is None:
                raise Refused("no_clan")
            secret = circles.new_secret()
            payload = circles.lock_with(secret, {
                "v": 1, "clan": rec["sid"], "name": local.get("name") or "Clan",
                "home": {"i": self.s["dev"]["i"], "x": self.s["dev"]["x"]},
            })
            answer = await self._ok("POST", f"/v1/home/clans/{rec['sid']}/links", {"payload": payload, "hours": MAX_INVITE_HOURS})
        except _Offline as err:
            raise Refused("offline") from err
        except _ApiError as err:
            raise Refused("app_full" if err.code == "home_full" else err.code) from err
        raw_id = answer["id"]
        lookup = answer["link"]
        link = f"{self.base_url}/join/{raw_id}#{secret}"
        expires = int(answer.get("expires", time.time() + MAX_INVITE_HOURS * 3600))
        rec.setdefault("invites", {})[lookup] = {"secret": secret, "link": link, "expires": expires}
        if "used" in answer:
            self.s["used"] = int(answer["used"])
        if "limit" in answer:
            self.s["limit"] = int(answer["limit"])
        await self._save()
        return {"link": link}

    async def async_app_cancel(self, user: Any, cid: str) -> None:
        self._require_admin(user)
        rec = self._record(cid)
        if not rec:
            return
        try:
            await self._ok("DELETE", f"/v1/home/clans/{rec['sid']}/links")
        except _Offline as err:
            raise Refused("offline") from err
        except _ApiError as err:
            raise Refused(err.code) from err
        rec["invites"] = {}
        await self._save()

    async def async_app_remove(self, user: Any, cid: str, account: str) -> None:
        self._require_admin(user)
        rec = self._record(cid)
        if not rec:
            raise Refused("no_clan")
        try:
            await self._ok("DELETE", f"/v1/home/clans/{rec['sid']}/members/{account}")
        except _Offline as err:
            raise Refused("offline") from err
        except _ApiError as err:
            raise Refused(err.code) from err
        await self._tick()

    async def async_app_trips(self, user: Any, cid: str, account: str, allowed: bool) -> None:
        self._require_admin(user)
        rec = self._record(cid)
        if not rec:
            raise Refused("no_clan")
        try:
            await self._ok("PUT", f"/v1/home/clans/{rec['sid']}/members/{account}/trips", {"allowed": bool(allowed)})
        except _Offline as err:
            raise Refused("offline") from err
        except _ApiError as err:
            raise Refused(err.code) from err
        await self._tick()
