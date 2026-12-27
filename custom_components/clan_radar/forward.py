"""Location forwarding (#178): pass each new location on to the family's own OwnTracks Recorder, Dawarich, or both.

Off until an admin turns it on. The phones keep sending to Clan Radar only; Clan Radar sends the copy. What it does:

- Only people of this home whom an admin picked, never people from another home in a clan.
- Only locations that are new from then on, as Clan Radar keeps them. Imported history and check-ins are never sent.
- The copy goes out later and by itself: the phone's answer, live mode and the crash check never wait for it. What still
  has to go is a list in points.db, so a restart loses nothing. The list holds who and when, never where: a location
  that is deleted in Clan Radar is never sent afterwards.
- A server that is down gets everything once it's back, oldest first, for up to MAX_DAYS days or as long as Clan Radar
  keeps history. Older ones are dropped, and the admin sees how many.
- A location counts as delivered only when the server gave the answer that server gives. Dawarich skips one it already
  has. The Recorder doesn't, so a location whose answer got lost can be in there twice.
- Logins and keys are write-only: no log line, error or answer to the card ever has them.

How the two take a location, from their own source: the Recorder's http.c (POST /pub?u=user&d=device, a login only from
the web server in front of it) and Dawarich's Api::V1::Owntracks::PointsController (the API key as a Bearer token; one key
is one account, so one person). Dawarich reads the speed as km/h only when the location has a "topic".
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from typing import TYPE_CHECKING, Any

import aiohttp
from yarl import URL

from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later

from . import valhalla

if TYPE_CHECKING:
    from .hub import ClanRadar

_LOGGER = logging.getLogger(__name__)

KEY = "forward"  # in the saved data: {"recorder": {...}, "dawarich": {...}}, only the ones that were set up
RECORDER, DAWARICH = "recorder", "dawarich"
TARGETS = (RECORDER, DAWARICH)
LABEL = {RECORDER: "OwnTracks Recorder", DAWARICH: "Dawarich"}
PATH = {RECORDER: "/pub", DAWARICH: "/api/v1/owntracks/points"}
DEVICE = "clanradar"  # the device name in the Recorder, apart from what a phone sent there itself

TIMEOUT = aiohttp.ClientTimeout(total=15, connect=6)
ANSWER_MAX = 256 * 1024
BATCH = 20
MAX_DAYS = 30          # a server that's down longer than this misses what's older
MAX_WAITING = 200_000  # and at most this many wait, for all people and servers together
WAITS = (30, 60, 120, 300, 600, 900)  # seconds until the next try, after one failure, two, ...
RETRY_AFTER_MAX = 3600
SAME_TROUBLE = 3       # this many refused one after another: it's the server, not the location
TRIES = 5              # a location that's refused this often while others are taken is left out
SKIP_S = 600
DOWN_AFTER = 3600      # failing this long: shown at the top of an admin's map

# Why a location didn't get through. The card has a sentence for each.
UNREACHABLE, SLOW, CERTIFICATE, LOGIN, REDIRECT, NOT_THIS, BUSY, REFUSED, BROKEN = (
    "unreachable", "slow", "certificate", "login", "redirect", "not_this", "busy", "refused", "broken")
PRIVATE = "private"


class Refused(Exception):
    """Settings that can't be saved. The code says why; the card has the sentence."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# ---------- what an admin types ----------
def clean_address(value: str, target: str) -> tuple[str, bool]:
    """The server's address without the path of its API, and whether it's inside the home. Outside the home only https:
    a location, a login or a key must never cross the internet in the open."""
    v = (value or "").strip()
    if v and "://" not in v:
        host = re.split(r"[/:?#]", v, maxsplit=1)[0]
        v = ("http://" if v.startswith("[") or valhalla.is_home_host(host) else "https://") + v
    try:
        u = URL(v)
        port_ok = u.port is not None
    except ValueError:
        raise Refused("bad_address") from None
    # Dawarich shows its address with the key behind it. The key belongs in its own box, so it's left off here.
    extra = set(u.query) - ({"api_key"} if target == DAWARICH else set())
    if u.scheme not in ("http", "https") or not u.host or not port_ok or u.user or u.password or u.fragment or extra:
        raise Refused("bad_address")
    home = valhalla.is_home_host(u.host)
    if not home and (u.scheme != "https" or re.fullmatch(r"[0-9.]*|0x.*", u.host)):
        raise Refused("needs_https")
    path = u.path.rstrip("/").removesuffix(PATH[target]).rstrip("/")
    return str(u.with_query(None).with_path(path or "/")).rstrip("/"), home


def _is_home(url: str) -> bool:
    return valhalla.is_home_host(URL(url).host)


def _origin(url: str) -> URL:
    return URL(url).origin()


def clean_name(value: Any) -> str:
    """A user name the Recorder takes. It keeps them in small letters and uses them as a folder name."""
    name = str(value or "").strip().lower()
    if not name or len(name) > 64 or ".." in name or name.startswith(".") or re.search(r"[/\\*?\[\]+#%&\s\x00-\x1f\x7f]", name):
        raise Refused("bad_name")
    return name


def clean_key(value: Any) -> str:
    key = str(value or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{8,200}", key):
        raise Refused("bad_key")
    return key


def clean_login(value: Any, most: int = 200) -> str:
    text = str(value or "")
    if len(text) > most or re.search(r"[\x00-\x1f\x7f]", text):
        raise Refused("bad_login")
    return text


def stored(data: Any, target: str) -> dict[str, Any] | None:
    """One server as it was saved, or None when it isn't set up."""
    conf = data.get(target) if isinstance(data, dict) else None
    return conf if isinstance(conf, dict) and conf.get("url") and isinstance(conf.get("people"), dict) else None


# ---------- one location, as OwnTracks would send it ----------
def payload(p: dict[str, Any], tid: str, user: str) -> dict[str, Any]:
    """Only what OwnTracks itself sends. Never a network name, an address or a place."""
    out: dict[str, Any] = {"_type": "location", "lat": p["lat"], "lon": p["lon"], "tst": int(p["tst"])}
    for key in ("acc", "alt", "vel", "cog", "batt"):
        if isinstance(p.get(key), (int, float)) and math.isfinite(p[key]):
            out[key] = round(p[key])
    if out.get("acc", 0) < 0:
        out.pop("acc")
    if not 0 <= out.get("batt", 0) <= 100:  # -1 is how a phone says it doesn't know
        out.pop("batt")
    if p.get("bs") in (0, 1, 2, 3):
        out["bs"] = p["bs"]
    if p.get("conn") in ("w", "m", "o"):
        out["conn"] = p["conn"]
    if isinstance(p.get("trig"), str) and len(p["trig"]) == 1:  # not our own "tracker", "findmy", "enter"
        out["t"] = p["trig"]
    if tid:
        out["tid"] = tid
    out["topic"] = f"owntracks/{user}/{DEVICE}"
    return out


def taken(target: str, status: int, body: bytes) -> str | None:
    """None when the server took the location, otherwise what's wrong."""
    if status in (401, 402, 403, 407):
        return LOGIN
    if 300 <= status < 400:
        return REDIRECT
    if status == 429:
        return BUSY
    if status in (400, 413, 422, 500):
        return REFUSED  # may be about this one location: _send_waiting finds out
    if status > 500:
        return BROKEN
    if status != 200:
        return NOT_THIS
    try:
        answer = json.loads(body)
    except ValueError:
        return NOT_THIS  # a sign-in page, or some other site
    if isinstance(answer, list) or (target == RECORDER and isinstance(answer, dict) and answer.get("_type") == "encrypted"):
        return None
    return NOT_THIS


def _retry_after(value: str | None) -> int:
    try:
        return max(0, min(RETRY_AFTER_MAX, int(value or 0)))
    except ValueError:
        return 0


class Lane:
    """How it goes for one person at one server. A wrong key of one person never holds up the others."""

    def __init__(self) -> None:
        self.fails = 0
        self.until = 0.0            # no try before this
        self.error: str | None = None
        self.since: float | None = None  # failing since
        self.ok_at: float | None = None
        self.skip: dict[int, tuple[int, float, float]] = {}  # refused locations: how often, when to try again, last time

    def skipped(self, tst: int) -> bool:
        return tst in self.skip and self.skip[tst][1] > time.time()

    def refused(self, tst: int, taken_since: bool) -> bool:
        """This one was refused. It only counts when others were taken meanwhile. True when it's been enough."""
        now, tries = time.time(), self.skip[tst][0] if tst in self.skip else 0
        tries += taken_since
        self.skip[tst] = (tries, now + SKIP_S * max(1, tries), now)
        return tries >= TRIES


class Forwarder:
    def __init__(self, hub: ClanRadar) -> None:
        self.hub = hub
        self.hass = hub.hass
        self._lanes: dict[tuple[str, str], Lane] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._timers: dict[str, Any] = {}
        self._again: set[str] = set()
        self._halted: set[str] = set(TARGETS)  # nothing goes out before async_start
        self._lock = asyncio.Lock()

    # ---------- settings ----------
    def _conf(self, target: str) -> dict[str, Any] | None:
        return stored(self.hub.data.get(KEY), target)

    def _open(self, target: str) -> dict[str, Any] | None:
        """The server's settings while something may go to it. In private mode nothing leaves the home."""
        conf = self._conf(target)
        if conf is None or not conf.get("on") or (self.hub.private_mode and not _is_home(conf["url"])):
            return None
        return conf

    def targets(self, mid: str) -> tuple[str, ...]:
        """Where a new location of this person has to go."""
        if not self.hub.data.get(KEY):
            return ()
        return tuple(t for t in TARGETS if (c := self._open(t)) and mid in c["people"] and mid in self.hub.members)

    def card_info(self) -> dict[str, Any]:
        """For every admin's card: which ones are on, and whether anything leaves the home."""
        on = [t for t in TARGETS if (c := self._conf(t)) and c.get("on")]
        return {"on": on, "outside": any(not _is_home(self._conf(t)["url"]) for t in on)}

    def passed_on(self, mids: list[str]) -> list[str]:
        """The servers these people's locations go to. Everyone may know that about themselves."""
        return [t for t in TARGETS if any(t in self.targets(mid) for mid in mids)]

    def down_now(self) -> list[str]:
        """Servers that haven't taken anything for an hour, for the note at the top of an admin's map."""
        now = time.time()
        return [t for t in TARGETS if (c := self._open(t)) and any(
            (lane := self._lanes.get((t, mid))) and lane.since and now - lane.since > DOWN_AFTER for mid in c["people"])]

    async def async_info(self) -> dict[str, Any]:
        """Everything the settings screen shows. Whether there is a login or a key, never what it is."""
        waiting = await self.hass.async_add_executor_job(self.hub.db.forward_counts)
        out = []
        for target in TARGETS:
            conf = self._conf(target)
            picked = conf["people"] if conf else {}
            people = []
            for mid, m in self.hub.members.items():
                row: dict[str, Any] = {"id": mid, "name": m["name"], "picked": mid in picked}
                if target == RECORDER:
                    row["as"] = picked.get(mid) or self._default_name(mid)
                else:
                    row["has_key"] = bool(picked.get(mid))
                if mid in picked and conf.get("on"):
                    lane = self._lanes.get((target, mid)) or Lane()
                    row.update(waiting=waiting.get((target, mid), 0), ok_at=lane.ok_at, error=lane.error, since=lane.since)
                people.append(row)
            out.append({
                "id": target, "set_up": conf is not None, "on": bool(conf and conf.get("on")),
                "url": conf["url"] if conf else "", "outside": bool(conf) and not _is_home(conf["url"]),
                "paused": bool(conf and conf.get("on") and self._open(target) is None),
                "has_login": bool(conf and (conf.get("user") or conf.get("password"))),
                "dropped": int(conf.get("dropped") or 0) if conf else 0, "people": people,
            })
        return {"targets": out, "max_days": min(MAX_DAYS, self.hub.retention_days), "private_mode": self.hub.private_mode}

    def _default_name(self, mid: str) -> str:
        """The same name the import from a Recorder looks for."""
        return (self.hub.members[mid].get("person") or mid).split(".", 1)[-1].lower()

    def _checked(self, target: str, want: dict[str, Any]) -> dict[str, Any]:
        """The new settings, or Refused. Nothing is changed or stored before all of it is right."""
        old = self._conf(target) or {}
        url, home = clean_address(want.get("url") or "", target)
        if want["on"] and not home and self.hub.private_mode:
            raise Refused("private_mode")
        # A saved login or key never goes to another server than the one it was typed for.
        same = bool(old) and _origin(old["url"]) == _origin(url)
        conf: dict[str, Any] = {"on": want["on"], "url": url, "people": {}}
        for person in want["people"]:
            mid = person["id"]
            if mid not in self.hub.members or mid in self.hub._removing:  # noqa: SLF001 - part of the hub
                raise Refused("not_found")
            if target == RECORDER:
                conf["people"][mid] = clean_name(person.get("as") or self._default_name(mid))
            elif person.get("key"):
                conf["people"][mid] = clean_key(person["key"])
            elif same and old["people"].get(mid):
                conf["people"][mid] = old["people"][mid]
            else:
                raise Refused("key_missing")
        if len(set(conf["people"].values())) != len(conf["people"]):
            raise Refused("same_name" if target == RECORDER else "same_key")  # two people would become one
        if want["on"] and not conf["people"]:
            raise Refused("nobody")
        if target == RECORDER and not want.get("no_login"):
            if want.get("user") or want.get("password"):
                user, password = clean_login(want.get("user")), clean_login(want.get("password"))
                if not user or not password or ":" in user:
                    raise Refused("bad_login")
                conf.update(user=user, password=password)
            elif old.get("user"):
                if not same:
                    raise Refused("login_again")
                conf.update(user=old["user"], password=old.get("password") or "")
        return conf

    async def async_set(self, target: str, want: dict[str, Any]) -> None:
        async with self._lock:
            conf = self._checked(target, want)
            old = self._conf(target) or {}
            await self._halt(target)
            try:
                self.hub.data[KEY] = {**(self.hub.data.get(KEY) or {}), target: conf}
                await self.hub.async_save()
                # Someone who's picked now and wasn't before starts with an empty list.
                await self._tidy(target, [m for m in conf["people"] if conf["on"] and old.get("on") and m in old["people"]])
            finally:
                self._resume(target)

    async def async_remove(self, target: str) -> None:
        """Forget the server: its address, logins, keys and what was still waiting for it."""
        async with self._lock:
            await self._halt(target)
            try:
                left = {t: c for t, c in (self.hub.data.get(KEY) or {}).items() if t != target}
                if left:
                    self.hub.data[KEY] = left
                else:
                    self.hub.data.pop(KEY, None)
                await self.hub.async_save()
                await self._tidy(target, [])
            finally:
                self._resume(target)

    async def _tidy(self, target: str, keep: list[str]) -> None:
        """A fresh start for the people who stay picked, and what waits for anyone else is dropped."""
        for lane in [k for k in self._lanes if k[0] == target]:
            ok_at = self._lanes.pop(lane).ok_at
            if lane[1] in keep:
                self._lanes[lane] = Lane()
                self._lanes[lane].ok_at = ok_at
        await self.hass.async_add_executor_job(self.hub.db.forward_keep, target, keep)

    async def async_forget(self, mid: str) -> None:
        """Someone is removed from Clan Radar: nothing of theirs goes out any more, also not what still waits."""
        if not self.hub.data.get(KEY):
            return
        async with self._lock:
            for target in TARGETS:
                conf = self._conf(target)
                if conf is None or mid not in conf["people"]:
                    continue
                await self._halt(target)
                try:
                    people = {k: v for k, v in conf["people"].items() if k != mid}
                    self.hub.data[KEY] = {**self.hub.data[KEY], target: {**conf, "people": people, "on": conf["on"] and bool(people)}}
                    self._lanes.pop((target, mid), None)
                    await self.hass.async_add_executor_job(self.hub.db.forward_keep, target, list(people))
                finally:
                    self._resume(target)

    # ---------- running ----------
    @callback
    def async_start(self) -> None:
        for target in TARGETS:
            self._resume(target)

    async def async_stop(self) -> None:
        """Before the points file closes. What's still waiting is sent after the restart."""
        for target in TARGETS:
            await self._halt(target)

    async def _halt(self, target: str) -> None:
        self._halted.add(target)
        if stop := self._timers.pop(target, None):
            stop()
        if (task := self._tasks.get(target)) is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    @callback
    def _resume(self, target: str) -> None:
        self._halted.discard(target)
        self._wake(target)

    @callback
    def retry(self) -> None:
        """An admin fixed something: don't wait for the next try."""
        for lane in self._lanes.values():
            lane.until = 0
            lane.skip = {t: (n, 0, last) for t, (n, _at, last) in lane.skip.items()}
        for target in TARGETS:
            self._wake(target)

    @callback
    def new_point(self, mid: str, targets: tuple[str, ...]) -> None:
        """A location was just stored with its place on the list. Returns at once."""
        now = time.time()
        for target in targets:
            lane = self._lanes.get((target, mid))
            if lane is None or lane.until <= now:
                self._wake(target)

    @callback
    def _wake(self, target: str) -> None:
        if target in self._halted or self._open(target) is None:
            return
        if target in self._tasks:
            self._again.add(target)
            return
        if stop := self._timers.pop(target, None):
            stop()
        task = self.hub.entry.async_create_background_task(self.hass, self._run(target), f"clan_radar forward {target}")
        if not task.done():  # it starts right here, so with nothing to send yet it has already finished
            self._tasks[target] = task

    async def _run(self, target: str) -> None:
        """Send what waits for one server, then stop. A timer or the next location starts it again."""
        try:
            while True:
                self._again.discard(target)
                conf = self._open(target)
                for mid in list(conf["people"]) if conf else []:
                    if self._lanes.setdefault((target, mid), Lane()).until <= time.time():
                        await self._send_waiting(target, mid)
                if target not in self._again:
                    break
        except Exception as err:  # noqa: BLE001 - only what kind: its text could name the server
            _LOGGER.error("Clan Radar: location forwarding to %s stopped (%s). It tries again later.",
                          LABEL[target], type(err).__name__)
            for (t, _mid), lane in self._lanes.items():
                if t == target and lane.until <= time.time():
                    self._failed(target, lane, BROKEN)
        finally:
            self._tasks.pop(target, None)
            if target not in self._halted:
                self._set_timer(target)

    @callback
    def _set_timer(self, target: str) -> None:
        now = time.time()
        waits = [at for (t, _mid), lane in self._lanes.items() if t == target
                 for at in ([lane.until] if lane.fails else [at for _n, at, _last in lane.skip.values()])]
        if not waits:
            return

        @callback
        def again(_now: Any) -> None:
            self._timers.pop(target, None)
            self._wake(target)

        self._timers[target] = async_call_later(self.hass, max(1.0, min(waits) - now + 0.5), again)

    async def _send_waiting(self, target: str, mid: str) -> None:
        """One person's waiting locations, oldest first, until all are gone or the server is in trouble."""
        db, lane = self.hub.db, self._lanes[(target, mid)]
        after = 0
        doubt: list[int] = []  # refused, and nothing was taken after them yet: the location or the server?
        while True:
            rows = await self.hass.async_add_executor_job(db.forward_next, target, mid, after, BATCH)
            done: list[int] = []
            left_out: list[int] = []
            trouble: str | None = None
            wait = 0
            try:
                for p in rows:
                    after = p["tst"]
                    if after in done or lane.skipped(after):
                        continue
                    sent = after
                    error, wait = await self._post(target, mid, p)
                    if error == REFUSED:
                        doubt.append(after)
                        if sum(tst not in lane.skip for tst in doubt) < SAME_TROUBLE:
                            continue
                        # A few bad ones in a row must not hold up the rest: does it take the newest?
                        newest = await self.hass.async_add_executor_job(db.forward_newest, target, mid)
                        if newest and newest["tst"] > after:
                            sent = newest["tst"]
                            error, wait = await self._post(target, mid, newest)
                    if error:
                        trouble = error
                        break
                    done.append(sent)
                    lane.skip.pop(sent, None)
                    self._worked(target, lane)
                    left_out += [tst for tst in doubt if lane.refused(tst, True)]  # others are taken, so it's this one
                    doubt = []
                if not trouble and len(rows) < BATCH and all(tst in lane.skip for tst in doubt):
                    # Only ones it refused before: not news about the server.
                    left_out += [tst for tst in doubt if lane.refused(tst, (lane.ok_at or 0) > lane.skip[tst][2])]
                    doubt = []
            finally:
                for tst in left_out:
                    lane.skip.pop(tst, None)
                if done or left_out:
                    await self.hass.async_add_executor_job(db.forward_done, target, mid, done + left_out)
            if left_out:
                await self._dropped({target: len(left_out)})
            if trouble is None and len(rows) < BATCH:
                if not doubt:
                    lane.fails, lane.until, lane.error, lane.since = 0, 0.0, None, None  # nothing left to try again
                    return
                trouble = REFUSED
            if trouble:
                return self._failed(target, lane, trouble, wait)

    async def _post(self, target: str, mid: str, p: dict[str, Any]) -> tuple[str | None, int]:
        """Send one location. None when the server took it, otherwise why not, and how long it asked to be left alone."""
        conf, m = self._open(target), self.hub.members.get(mid)
        if conf is None or m is None or mid not in conf["people"]:
            return PRIVATE, 0  # turned off a moment ago
        who = conf["people"][mid]
        url = URL(conf["url"] + PATH[target])
        opts: dict[str, Any] = {}
        if target == RECORDER:
            name = who
            url = url.with_query({"u": who, "d": DEVICE})
            if conf.get("user"):
                opts["auth"] = aiohttp.BasicAuth(conf["user"], conf.get("password") or "", encoding="utf-8")
        else:
            name = self._default_name(mid)
            opts["headers"] = {"Authorization": f"Bearer {who}"}
        try:
            # No redirects: the login, the key and the location only go to the server that was typed in.
            async with async_get_clientsession(self.hass).post(
                url, json=payload(p, m.get("tid") or "", name), timeout=TIMEOUT, allow_redirects=False, **opts,
            ) as r:
                body = bytearray()
                async for chunk in r.content.iter_chunked(16384):
                    body += chunk
                    if len(body) > ANSWER_MAX:
                        return NOT_THIS, 0
                return taken(target, r.status, bytes(body)), _retry_after(r.headers.get("Retry-After"))
        except TimeoutError:
            return SLOW, 0
        except (aiohttp.ClientConnectorCertificateError, aiohttp.ClientConnectorSSLError, aiohttp.ServerFingerprintMismatch):
            return CERTIFICATE, 0
        except (aiohttp.ClientError, OSError, ValueError):
            return UNREACHABLE, 0

    @callback
    def _worked(self, target: str, lane: Lane) -> None:
        if lane.fails >= SAME_TROUBLE:
            _LOGGER.info("Clan Radar: %s takes locations again", LABEL[target])
        lane.fails, lane.until, lane.error, lane.since, lane.ok_at = 0, 0.0, None, None, time.time()

    @callback
    def _failed(self, target: str, lane: Lane, error: str, wait: int = 0) -> None:
        if error == PRIVATE:
            return
        now = time.time()
        lane.fails += 1
        lane.error = error
        lane.since = lane.since or now
        lane.until = now + max(wait, WAITS[min(lane.fails, len(WAITS)) - 1])
        if lane.fails == SAME_TROUBLE:
            _LOGGER.warning("Clan Radar: %s isn't taking locations (%s). They're kept and sent later.", LABEL[target], error)

    # ---------- what waits too long ----------
    async def async_prune(self) -> None:
        """Once a day, after old history is deleted."""
        if self.hub.data.get(KEY):
            await self._dropped(await self.hass.async_add_executor_job(self.hub.db.forward_prune, MAX_DAYS, MAX_WAITING))

    async def _dropped(self, counts: dict[str, int]) -> None:
        saved = False
        for target, n in counts.items():
            if n and (conf := self._conf(target)):
                conf["dropped"] = int(conf.get("dropped") or 0) + n
                saved = True
                _LOGGER.warning("Clan Radar: %s locations were left out, %s didn't take them", n, LABEL[target])
        if saved:
            await self.hub.async_save()
