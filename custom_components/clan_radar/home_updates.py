"""More updates at home: ask picked phones for a new location and battery level while they lie still at home.

Off unless an admin turns it on, and only for the people an admin picks. No setting on any phone is changed. A parked
Android phone already says hello every 15 minutes, with the time and place of its last report (OwnTracks calls it a
ping). When a picked phone does that at home and its last reading is old enough, the answer asks it to look up where it
is now. So turning it off, or taking someone off the list, works at once and leaves nothing behind on a phone.

OwnTracks on a parked iPhone can't be asked: iOS decides when it may wake up, which can be a day apart. So iPhones have a
setting of their own (KEY_IPHONE), with its own people: they're asked through the Home Assistant app on the same iPhone,
with a request_location_update notification, and only one that has that app can be picked. OwnTracks stays the main source: the answer is only used while the person is at home and lying still, and
never with a speed, so it can't start a drive, a crash check or a leave alert (_app_answer in hub.py).

Pure Python: no Home Assistant here.
"""

from __future__ import annotations

from typing import Any

from .spots import GOOD_ACC_M

KEY = "home_updates"         # in the saved data: {"minutes": 15 or 30, "members": [ids]} while it's on, nothing while it's off
KEY_IPHONE = "home_updates_iphone"  # the same for iPhones, turned on by itself
MINUTES = (15, 30)
DEFAULT_MINUTES = 30
EARLY_S = 180                # phones say hello about every 15 minutes, not exactly
ANSWER_WITHIN_S = 600        # an answer later than this isn't one to our question
EDGE_M = 50                  # this far past the edge of Home still counts as home

IPHONE, OTHER_TRACKER, NOT_CONNECTED, ANDROID, NO_APP = "iphone", "source", "waiting", "android", "app"


def clean(stored: Any) -> dict[str, Any] | None:
    """What was saved, or None while it's off."""
    if not isinstance(stored, dict):
        return None
    minutes = stored.get("minutes")
    members = stored.get("members")
    return {
        "minutes": minutes if minutes in MINUTES else DEFAULT_MINUTES,
        "members": sorted({x for x in members if isinstance(x, str)}) if isinstance(members, list) else [],
    }


def why_not(m: dict[str, Any], owntracks: bool) -> str | None:
    """Why this person can't be picked for Android phones, or None when they can."""
    if not owntracks:
        return OTHER_TRACKER
    if m.get("platform") == "ios":
        return IPHONE
    if not m.get("connected") or m.get("platform") != "android":
        return NOT_CONNECTED
    return None


def why_not_iphone(m: dict[str, Any], owntracks: bool, app: bool) -> str | None:
    """Why this person can't be picked for iPhones, or None when they can. app: the Home Assistant app is on it too."""
    if not owntracks:
        return OTHER_TRACKER
    if m.get("platform") == "android":
        return ANDROID
    if not m.get("connected") or m.get("platform") != "ios":
        return NOT_CONNECTED
    return None if app else NO_APP


def due(minutes: int, now: float, last_tst: float, asked: float | None) -> bool:
    """Whether a phone at home is due for a new reading."""
    wait = minutes * 60 - EARLY_S
    return now - last_tst >= wait and (asked is None or now - asked >= wait)


def due_app(minutes: int, now: float, heard: float, asked: float) -> bool:
    """Whether an iPhone at home is due to be asked through the Home Assistant app. Nothing to wait for here, so exactly."""
    return now - max(heard, asked) >= minutes * 60


def battery(level: Any) -> int | None:
    """A battery level the Home Assistant app gave. When an iPhone doesn't know, it's 0 or below."""
    return int(level) if isinstance(level, (int, float)) and 1 <= level <= 100 else None


def fits_home(p: dict[str, Any], meters: float, radius: float) -> str:
    """What a reading from a phone that was lying at home says: "home", "away", or "rough" when it can't tell.

    Indoors a phone's guess can land down the street. It only counts as away when the phone is sure of it, so more
    readings never mean more leave and arrive alerts. Leaving is noticed the usual way: the phone reports it by itself.
    """
    if meters <= radius:
        return "home"
    acc = p.get("acc")
    if acc is not None and acc <= GOOD_ACC_M and meters > radius + EDGE_M + acc:
        return "away"
    return "rough"
