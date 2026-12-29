"""What a clan message means, for the Home Assistant side.

This is the Python twin of the app's ``src/cloud/homes.ts``: a phone's own message
(``{t: "loc", pts}``) is about the account that signed it, and a Home Assistant's message
(``{t: "home", v: 1, name, people}``) names every person that home shares now. The app and
the integration are tested with the same examples in ``circle_messages.json``. Keep the two
in step: change the rules here and in the app together.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

MAX_PEOPLE = 30
MAX_POINTS = 1000
OLDEST = 946684800
STATUSES = ("waiting_for_phone", "live", "online", "stationary", "no_signal", "phone_dead", "location_off")
MOTIONS = ("drive", "drive_stopped", "walk", "stop")
QUIET = ("no_signal", "phone_dead")
CONNS = ("w", "m", "o")
_TRIG = re.compile(r"[A-Za-z0-9_]{1,16}\Z")
_HOME_ID = re.compile(r"clan_[a-f0-9]{12}\Z")


def _obj(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _between(v: Any, low: int | float, high: int | float) -> bool:
    return _number(v) and low <= v <= high


def _num(v: Any, low: int | float, high: int | float) -> int | float | None:
    return v if _between(v, low, high) else None


def _whole(v: Any, low: int, high: int) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        n = v
    elif isinstance(v, float) and math.isfinite(v) and v.is_integer():
        n = int(v)
    else:
        return None
    return n if low <= n <= high else None


def _among(v: Any, allowed: tuple[str, ...]) -> str | None:
    return v if isinstance(v, str) and v in allowed else None


def _text(v: Any, most: int) -> str | None:
    """As the app's text(): hidden characters go, then trim, cut to `most` characters, trim again."""
    if not isinstance(v, str):
        return None
    clean = "".join(ch for ch in v if not unicodedata.category(ch).startswith("C"))
    clean = "".join(list(clean.strip())[:most]).strip()
    return clean or None


def _js_round(x: int | float) -> int:
    """Math.round for the non-negative numbers used here (Python's round() ties differently)."""
    return int(math.floor(x + 0.5))


def clean_point(v: Any, now: int | float) -> dict[str, Any] | None:
    """One point from another phone or Home Assistant, or None when its place or time can't be true."""
    d = _obj(v)
    tst = _whole(d.get("tst"), OLDEST, int(now) + 600)
    lat = _num(d.get("lat"), -90, 90)
    lon = _num(d.get("lon"), -180, 180)
    if tst is None or lat is None or lon is None:
        return None
    trig = d.get("trig")
    backfilled = d.get("backfilled")
    return {
        "tst": tst,
        "lat": lat,
        "lon": lon,
        "acc": _num(d.get("acc"), 0, 100000),
        "vel": _num(d.get("vel"), -1, 2000),
        "alt": _num(d.get("alt"), -2000, 20000),
        "cog": _num(d.get("cog"), 0, 360),
        "batt": _whole(d.get("batt"), 0, 100),
        "bs": _whole(d.get("bs"), 0, 3),
        "conn": _among(d.get("conn"), CONNS),
        "trig": trig if isinstance(trig, str) and _TRIG.fullmatch(trig) else None,
        "backfilled": 1 if (backfilled is True or (not isinstance(backfilled, bool) and backfilled == 1)) else 0,
    }


def _points(v: Any, now: int | float) -> list[dict[str, Any]]:
    raw = v[:MAX_POINTS] if isinstance(v, list) else []
    out = [p for p in (clean_point(q, now) for q in raw) if p is not None]
    out.sort(key=lambda p: p["tst"])
    return out


def clean_snap(v: Any, now: int | float) -> dict[str, Any]:
    d = _obj(v)
    p = _obj(d.get("pin"))
    lat = _num(p.get("lat"), -90, 90)
    lon = _num(p.get("lon"), -180, 180)
    miles = _num(d.get("drive_home_miles"), 0, 5000)
    minutes = _num(d.get("drive_home_minutes"), 0, 10000)
    charging = d.get("charging")
    return {
        "status": _among(d.get("status"), STATUSES),
        "motion": _among(d.get("motion"), MOTIONS),
        "quiet": _among(d.get("quiet"), QUIET),
        "since": _whole(d.get("since"), OLDEST, int(now) + 600),
        "place": _text(d.get("place"), 80) or "not_home",
        "charging": charging if isinstance(charging, bool) else None,
        "drive_home_miles": None if miles is None else _js_round(miles * 10) / 10,
        "drive_home_minutes": None if minutes is None else _js_round(minutes),
        "pin": None if lat is None or lon is None else {"lat": lat, "lon": lon, "acc": _num(p.get("acc"), 0, 100000)},
    }


def read_loc(m: Any, kind: str, now: int | float) -> list[dict[str, Any]] | None:
    """A phone's places, oldest first. None: not such a message, or not from a phone."""
    d = _obj(m)
    return _points(d.get("pts"), now) if kind == "phone" and d.get("t") == "loc" else None


def read_home(m: Any, kind: str, now: int | float) -> dict[str, Any] | None:
    """A Home Assistant's people. None: not such a message, or not from a Home Assistant."""
    d = _obj(m)
    version = d.get("v")
    if (
        kind != "ha"
        or d.get("t") != "home"
        or isinstance(version, bool)
        or not isinstance(version, (int, float))
        or version != 1
        or not isinstance(d.get("people"), list)
    ):
        return None
    people: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in d["people"][:MAX_PEOPLE]:
        p = _obj(raw)
        pid, name = p.get("id"), _text(p.get("name"), 60)
        if not isinstance(pid, str) or not _HOME_ID.fullmatch(pid) or name is None or pid in seen:
            continue
        seen.add(pid)
        people.append({
            "rid": pid,
            "name": name,
            "kid": p.get("kid") is True,
            "snap": clean_snap(p.get("snap"), now),
            "pts": _points(p.get("pts"), now),
        })
    return {"name": _text(d.get("name"), 60) or "", "people": people}
