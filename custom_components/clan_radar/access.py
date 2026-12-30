"""Who can see what: per-login permissions that only an admin can change.

Admins always see everything. For every other Home Assistant login an admin can choose:
  - see:     "all", or a list of the people they can see on the map (person.* or a Clan Radar tracker)
  - history: "all" (trips of everyone they can see), "own" (only their own trips) or "none"
  - live:    whether tapping someone turns on live, high-accuracy tracking on that person's phone

A login always sees itself. These rules are checked here, in Home Assistant, for every
Clan Radar request, not just hidden in the card. A phone's OwnTracks app goes by them too:
it gets only the people its person's login can see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.auth.models import User
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

if TYPE_CHECKING:
    from .hub import ClanRadar

HISTORY_CHOICES = ("all", "own", "none")

# Everyone who already had a login when permissions arrived keeps doing what they could before.
FULL: dict[str, Any] = {"see": "all", "history": "all", "live": True}
# A person's login added after that starts here until an admin opens Permissions and allows more.
NEW_LOGIN: dict[str, Any] = {"see": "all", "history": "own", "live": False}
# A login with no phone of its own (a wall display, a kitchen tablet) is a family screen: it sees
# everything by default, like an admin would, but can't change anything. An admin can still limit it.
DISPLAY = FULL


def clean(perms: dict[str, Any] | None) -> dict[str, Any]:
    """Fill gaps and drop anything unexpected from a stored or submitted permission set."""
    p = dict(NEW_LOGIN)
    if not perms:
        return p
    see = perms.get("see", p["see"])
    if see == "all":
        p["see"] = "all"
    elif isinstance(see, list):
        p["see"] = sorted({str(x) for x in see if isinstance(x, str) and x})
    if perms.get("history") in HISTORY_CHOICES:
        p["history"] = perms["history"]
    if "live" in perms:
        p["live"] = bool(perms["live"])
    return p


async def async_grandfather(fl: ClanRadar) -> None:
    """First start with permissions: every existing non-admin login keeps full access."""
    access: dict[str, Any] = fl.data.setdefault("access", {})
    for user in await fl.hass.auth.async_get_users():
        if user.system_generated or not user.is_active or user.is_admin:
            continue
        access.setdefault(user.id, dict(FULL))


def has_phone(fl: ClanRadar, user: User) -> bool:
    """True if this login belongs to a person with a phone: a tracker on their Home Assistant person, or someone in
    Clan Radar linked to that person. The link alone counts: the tracker can't always be put on the person (one set up
    in Home Assistant's files), and without it their login passed for a family screen that sees everyone's trips."""
    linked = {m.get("person") for m in fl.members.values()}
    for st in fl.hass.states.async_all("person"):
        if st.attributes.get("user_id") == user.id and (st.attributes.get("device_trackers") or st.entity_id in linked):
            return True
    return False


def perms_for(fl: ClanRadar, user: User | None) -> dict[str, Any]:
    if user is None or user.is_admin:
        return dict(FULL)
    stored = fl.data.get("access", {}).get(user.id)
    if stored is None:
        return dict(NEW_LOGIN) if has_phone(fl, user) else dict(DISPLAY)
    return clean(stored)


def tracker_id(fl: ClanRadar, mid: str) -> str:
    ent = er.async_get(fl.hass).async_get_entity_id("device_tracker", DOMAIN, f"{DOMAIN}_{mid}")
    return ent or f"device_tracker.{DOMAIN}_{mid}"


def member_keys(fl: ClanRadar, mid: str) -> set[str]:
    """Every id the card might show this member under: their tracker and any person that uses it."""
    trk = tracker_id(fl, mid)
    keys = {trk}
    linked = fl.members.get(mid, {}).get("person")
    if linked:
        keys.add(linked)
    for st in fl.hass.states.async_all("person"):
        if trk in (st.attributes.get("device_trackers") or []):
            keys.add(st.entity_id)
    return keys


def is_own(fl: ClanRadar, user: User | None, mid: str) -> bool:
    if user is None:
        return False
    for key in member_keys(fl, mid):
        if key.startswith("person."):
            st = fl.hass.states.get(key)
            if st and st.attributes.get("user_id") == user.id:
                return True
    return False


def can_see(fl: ClanRadar, user: User | None, mid: str) -> bool:
    p = perms_for(fl, user)
    if p["see"] == "all" or is_own(fl, user, mid):
        return True
    return bool(member_keys(fl, mid) & set(p["see"]))


def can_history(fl: ClanRadar, user: User | None, mid: str) -> bool:
    p = perms_for(fl, user)
    if is_own(fl, user, mid):
        return p["history"] != "none"
    return p["history"] == "all" and can_see(fl, user, mid)


def can_watch(fl: ClanRadar, user: User | None, mid: str) -> bool:
    return perms_for(fl, user)["live"] and can_see(fl, user, mid)


# ---------- what a phone's OwnTracks gets (hub._reply) ----------
def _login_ids(fl: ClanRadar, mid: str) -> list[str] | None:
    """The logins a phone goes by: the one of the person it's linked to and nobody else's. Where that person has none, or
    without a link, those of everyone in Home Assistant who uses its tracker. Empty: there is none. None: can't tell, since
    people haven't loaded or the linked person is gone."""
    linked = fl.members[mid].get("person")
    st = fl.hass.states.get(linked) if linked else None
    if st is not None and st.attributes.get("user_id"):
        return [st.attributes["user_id"]]
    trk = tracker_id(fl, mid)
    ids = {
        p.attributes["user_id"] for p in fl.hass.states.async_all("person")
        if p.attributes.get("user_id") and trk in (p.attributes.get("device_trackers") or [])
    }
    if ids:
        return sorted(ids)
    if "person" not in fl.hass.config.components or (linked and (st is None or st.attributes.get("restored"))):
        return None
    return []


def note_logins(fl: ClanRadar, mid: str) -> bool:
    """Remember the logins a phone goes by. Home Assistant takes a deleted login off its person, and that must not look
    like someone who never had one. True when there's something new to save."""
    m, ids = fl.members[mid], _login_ids(fl, mid)
    if not ids or m.get("logins") == ids:
        return False
    m["logins"] = ids
    return True


async def async_phone_logins(fl: ClanRadar, mid: str) -> tuple[list[User] | None, str]:
    """Whose permissions a phone's OwnTracks follows, looked up again every time, and why if it's not a plain login:
      - logins: only who every one of them may see
      - None ("no_login"): nobody ever gave them a login, so there's nothing to limit and they get everyone
      - [] ("login_off", "person_gone"): their login was deleted or switched off, or their person is gone. They get nobody."""
    m = fl.members[mid]
    now = _login_ids(fl, mid)
    ids = now or m.get("logins")
    if not ids:
        return ([], "person_gone") if now is None else (None, "no_login")
    users = [await fl.hass.auth.async_get_user(uid) for uid in ids]
    if any(u is None or not u.is_active for u in users):
        return [], "login_off"
    return users, ""


def phone_gets(fl: ClanRadar, logins: list[User] | None, other: str) -> bool:
    if logins is None:
        return True
    return bool(logins) and all(can_see(fl, user, other) for user in logins)


async def async_list_phones(fl: ClanRadar) -> list[dict[str, Any]]:
    """The OwnTracks phones that don't go by a login, for the admin's Permissions screen."""
    out = []
    for mid in list(fl.members):
        why = (await async_phone_logins(fl, mid))[1] if mid in fl.members else ""
        if why and mid in fl.members and fl.is_owntracks(fl.members[mid]):
            out.append({"id": mid, "name": fl.members[mid]["name"], "why": why})
    return sorted(out, key=lambda p: p["name"].lower())


async def async_list_logins(fl: ClanRadar) -> list[dict[str, Any]]:
    """Every login a person could use, with what it's allowed to do. For the admin's Permissions screen."""
    people: dict[str, list[str]] = {}
    for st in fl.hass.states.async_all("person"):
        uid = st.attributes.get("user_id")
        if uid:
            people.setdefault(uid, []).append(st.entity_id)
    stored = fl.data.get("access", {})
    out = []
    for user in await fl.hass.auth.async_get_users():
        if user.system_generated or not user.is_active:
            continue
        out.append({
            "id": user.id,
            "name": user.name or "",
            "admin": user.is_admin,
            "persons": sorted(people.get(user.id, [])),
            "phone": has_phone(fl, user),
            "perms": perms_for(fl, user),
            "custom": user.id in stored,
        })
    return sorted(out, key=lambda u: u["name"].lower())
