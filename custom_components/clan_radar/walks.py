"""Walks and bike rides on an iPhone: more points on the way, for the people an admin picks. Off for everyone else.

In battery saver an iPhone app isn't told where it is at set times. iOS wakes it after a move of several hundred meters,
or when it leaves the small circle OwnTracks draws around its last report ("+follow"). That's fine for a car, which goes
live from 15 mph, but a walk or a slow ride only gave a point every 5 to 8 minutes (#194).

So a picked iPhone goes live on foot too, at an easier pace (WALK_CFG in hub.py), once it's clear that they're on their
way: it left a saved place, or two reports away from every saved place are far enough apart. GPS runs only from then until
they've stopped for a few minutes, or are back at a saved place. While a phone lies at home nothing is asked of it. The
first few minutes can still be missing: iOS decides when the app gets its first wake-up.

Pure Python: no Home Assistant here.
"""

from __future__ import annotations

from typing import Any, Callable

KEY = "walks"            # in the saved data: {"members": [ids]} while it's on, nothing while it's off
FAR_M = 100              # two reports this far apart, beyond what either could be off by: on their way
FAR_LEFT_M = 75          # the same after the phone says that it left its circle
FAR_WITHIN_S = 20 * 60   # further apart in time says nothing about now: they may have arrived long ago
EDGE_M = 50              # this far past the edge of a saved place still counts as there
PLACE_MAX_M = 500        # a bigger saved place (a town, a campus) is somewhere to walk in
UNSURE_M = 100           # for a report that doesn't say how sure it is
STILL_M = 75             # moved less than this for a few minutes: stopped
SETTLED_S, SETTLED_M = 55, 30  # at a saved place it takes less: a minute without moving
SETTLED_LOOK_S = 90
AGAIN_S = 120            # a phone that's still in the wrong mode is told again, at most this often
TAKES_S = 60             # and it gets this long to change over

ANDROID, OTHER_TRACKER, NOT_CONNECTED = "android", "source", "waiting"

Meters = Callable[[dict[str, Any], dict[str, Any]], float]


def clean(stored: Any) -> dict[str, Any] | None:
    """What was saved, or None while it's off."""
    if not isinstance(stored, dict):
        return None
    members = stored.get("members")
    return {"members": sorted({x for x in members if isinstance(x, str)}) if isinstance(members, list) else []}


def why_not(m: dict[str, Any], owntracks: bool) -> str | None:
    """Why this person can't be picked, or None when they can."""
    if not owntracks:
        return OTHER_TRACKER
    if m.get("platform") == "android":
        return ANDROID
    if not m.get("connected") or m.get("platform") != "ios":
        return NOT_CONNECTED
    return None


def _acc(p: dict[str, Any]) -> float:
    acc = p.get("acc")
    return UNSURE_M if acc is None else max(0.0, acc)


def apart(a: dict[str, Any], b: dict[str, Any], meters: Meters) -> float:
    """How far they've surely moved between two reports: the less sure one may be off by its accuracy."""
    return meters(a, b) - max(_acc(a), _acc(b))


def setting_off(before: dict[str, Any], p: dict[str, Any], meters: Meters) -> bool:
    """Whether the newest report says that they're on their way. Both must be away from saved places: a phone lying at
    home can place itself down the street, and that must never turn its GPS on."""
    if p["tst"] <= before["tst"]:
        return False
    far = apart(before, p, meters)
    return far >= FAR_M and p["tst"] - before["tst"] <= FAR_WITHIN_S or far >= FAR_LEFT_M and p.get("trig") == "C"


def stopped(pts: list[dict[str, Any]], meters: Meters, for_s: float) -> bool:
    """They've barely moved since the first of these reports, at least for_s ago. Speed doesn't count here: a phone
    indoors can claim one, and a walk or a ride leaves this circle well before the time is up."""
    return bool(pts) and pts[-1]["tst"] - pts[0]["tst"] >= for_s and all(apart(pts[0], q, meters) < STILL_M for q in pts)


def settled(pts: list[dict[str, Any]], at_place: Callable[[dict[str, Any]], bool], meters: Meters) -> bool:
    """Back at a saved place and in one spot for a minute."""
    return (bool(pts) and pts[-1]["tst"] - pts[0]["tst"] >= SETTLED_S and all(at_place(q) for q in pts)
            and max(meters(pts[0], q) for q in pts) < SETTLED_M)


def phone_mode(msg: dict[str, Any]) -> int | None:
    """The mode an iPhone says it's in (1 battery saver, 2 live). Someone who chose another one on the phone keeps it."""
    mode = msg.get("m")
    return mode if mode in (1, 2) and not isinstance(mode, bool) else None
