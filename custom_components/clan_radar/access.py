"""Who can see what: per-login permissions that only an admin can change.

Admins always see everything. For every other Home Assistant login an admin can choose:
  - see:     "all", or a list of the people they can see on the map (person.* or a Clan Radar tracker)
  - history: "all" (trips of everyone they can see), "own" (only their own trips), "none", or a list of the people
             whose trips they can see (Advanced only; those people must be on their map too)
  - driving: driving reports, the same choices. Not there: they follow the trips, as they always did (Advanced only)
  - live:    whether tapping someone turns on live, high-accuracy tracking on that person's phone
  - other_homes: whether "all" trips also covers people from another home in the login's clans (clans.py).
             Off until an admin ticks it, also for logins that could already see everyone's trips here.

Settings -> Advanced adds permission templates (#216): a named set that logins can follow, with exceptions per login.
What a login may do is always the ready-made set stored under its own id, so these checks never have to look a template
up: changing a template rewrites that set for everyone who follows it (save_template), and a deleted or missing template
can't open anything.

A login always sees itself. These rules are checked here, in Home Assistant, for every
Clan Radar request, not just hidden in the card. A phone's OwnTracks app goes by them too:
it gets only the people its person's login can see.
"""

from __future__ import annotations

import re
import secrets
from typing import TYPE_CHECKING, Any

from homeassistant.auth.models import User
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

if TYPE_CHECKING:
    from .hub import ClanRadar

HISTORY_CHOICES = ("all", "own", "none")

# What a login on a template can have its own choice for. "history" brings other_homes along: it's a part of it.
PARTS = ("see", "history", "driving", "live")
TEMPLATES = "access_templates"  # in the store: {id: {"name": ..., "perms": {...}}}
MAX_TEMPLATES = 30
NAME_MAX = 60
_ENTITY = re.compile(r"^(person|device_tracker)\.[a-z0-9_]+")

# Everyone who already had a login when permissions arrived keeps doing what they could before.
FULL: dict[str, Any] = {"see": "all", "history": "all", "live": True, "other_homes": False}
ADMIN: dict[str, Any] = {**FULL, "other_homes": True}
# A person's login added after that starts here until an admin opens Permissions and allows more.
NEW_LOGIN: dict[str, Any] = {"see": "all", "history": "own", "live": False, "other_homes": False}
# A login with no phone of its own (a wall display, a kitchen tablet) is a family screen: it sees
# everything by default, like an admin would, but can't change anything. An admin can still limit it.
DISPLAY = FULL


def _ids(value: list[Any]) -> list[str]:
    return sorted({x for x in value if isinstance(x, str) and x})


def clean(perms: dict[str, Any] | None) -> dict[str, Any]:
    """Fill gaps and drop anything unexpected from a stored or submitted permission set.

    "driving" is only in the result when an admin chose it: without it, driving reports follow the trips."""
    p = dict(NEW_LOGIN)
    if not perms:
        return p
    see = perms.get("see", p["see"])
    if see == "all":
        p["see"] = "all"
    elif isinstance(see, list):
        p["see"] = _ids(see)
    history = perms.get("history")
    if isinstance(history, list):
        p["history"] = _ids(history)
    elif history in HISTORY_CHOICES:
        p["history"] = history
    driving = perms.get("driving")
    if isinstance(driving, list):
        p["driving"] = _ids(driving)
    elif driving is not None:
        p["driving"] = driving if driving in HISTORY_CHOICES else "none"  # something unknown never opens them
    if "live" in perms:
        p["live"] = bool(perms["live"])
    # Part of "all": it never outlives an admin turning a login's trips down.
    p["other_homes"] = p["history"] == "all" and bool(perms.get("other_homes"))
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


# Each person in the home is an Admin, an Adult (no admin) or a Kid, set by an admin in their profile. It decides what
# their login may do in all of Clan Radar; Home Assistant's own admin setting only gives the starting role.
ROLES = ("admin", "adult", "kid")


def role_of(fl: ClanRadar, mid: str, owner: User | None = None) -> str:
    """Their role: the one an admin set, or until then what they were before roles: a kid is a Kid, someone whose login
    is a Home Assistant administrator is an Admin (pass that login as owner), everyone else an Adult."""
    m = fl.members.get(mid) or {}
    if m.get("role") in ROLES:
        return m["role"]
    if fl.kid_marked(mid):
        return "kid"
    return "admin" if owner is not None and owner.is_admin else "adult"


def is_admin(fl: ClanRadar | None, user: User | None) -> bool:
    """A Clan Radar admin: their person's role is Admin. A login with no person in Clan Radar (a wall display, or an
    owner who isn't tracked) goes by Home Assistant's own admin setting."""
    if user is None or not user.is_active:
        return False
    if fl is None or user.system_generated:
        return user.is_admin
    from .checkin import owned_members  # noqa: PLC0415 - checkin imports this module

    own = owned_members(fl, user)
    if own:
        return any(role_of(fl, mid, user) == "admin" for mid in own)
    return user.is_admin


def perms_for(fl: ClanRadar, user: User | None) -> dict[str, Any]:
    if user is None or is_admin(fl, user):
        return dict(ADMIN)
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


def _allows(fl: ClanRadar, user: User | None, mid: str, choice: str | list[str]) -> bool:
    if is_own(fl, user, mid):
        return choice != "none"
    if not can_see(fl, user, mid):
        return False
    if isinstance(choice, list):
        return bool(member_keys(fl, mid) & set(choice))
    return choice == "all"


def can_history(fl: ClanRadar, user: User | None, mid: str) -> bool:
    return _allows(fl, user, mid, perms_for(fl, user)["history"])


def can_driving(fl: ClanRadar, user: User | None, mid: str) -> bool:
    """Their driving report: the login's own choice for those, or else whoever's trips it may see."""
    p = perms_for(fl, user)
    return _allows(fl, user, mid, p.get("driving", p["history"]))


def can_watch(fl: ClanRadar, user: User | None, mid: str) -> bool:
    return perms_for(fl, user)["live"] and can_see(fl, user, mid)


# ---------- permission templates (Settings -> Advanced, #216) ----------
class Refused(Exception):
    """The code is what the card gets."""


def templates(fl: ClanRadar) -> dict[str, dict[str, Any]]:
    got = fl.data.get(TEMPLATES)
    return got if isinstance(got, dict) else {}


def is_advanced(entry: dict[str, Any] | None) -> bool:
    """Set with something only Advanced can show and change: the plain Permissions form must leave it alone."""
    if not entry:
        return False
    p = clean(entry)
    return bool(entry.get("template")) or "driving" in p or isinstance(p["history"], list)


def _own_parts(entry: dict[str, Any]) -> list[str]:
    own = entry.get("own")
    return [x for x in PARTS if isinstance(own, list) and x in own]


def _on_map(fl: ClanRadar, perms: dict[str, Any]) -> dict[str, Any]:
    """Only people on the map stay picked for trips and driving reports. A pick that does nothing now would be hidden in
    the form, and come back by itself the day someone puts that person on the map."""
    if perms["see"] == "all":
        return perms
    same = [member_keys(fl, mid) for mid in fl.members]
    same += [{st.entity_id, *(st.attributes.get("device_trackers") or [])} for st in fl.hass.states.async_all("person")]
    seen = set(perms["see"])
    seen |= {x for keys in same if keys & seen for x in keys}
    out = dict(perms)
    for part in ("history", "driving"):
        if isinstance(out.get(part), list):
            out[part] = [x for x in out[part] if x in seen]
    return out


def _follow(fl: ClanRadar, template: dict[str, Any], tid: str, own: list[str], perms: dict[str, Any]) -> dict[str, Any]:
    """The template's set, with the login's own choice for the parts in own."""
    base, mine = clean(template["perms"]), clean(perms)
    out: dict[str, Any] = {}
    for part in PARTS:
        src = mine if part in own else base
        if part in src:
            out[part] = src[part]
        if part == "history":
            out["other_homes"] = src["other_homes"]
    return {**_on_map(fl, clean(out)), "template": tid, "own": [x for x in PARTS if x in own]}


def check_perms(perms: dict[str, Any]) -> dict[str, Any]:
    """A set sent by the card. Ids that can't be a person or tracker are refused, not stored."""
    for part in ("see", "history", "driving"):
        got = perms.get(part)
        if isinstance(got, list) and not all(isinstance(x, str) and _ENTITY.fullmatch(x) for x in got):
            raise Refused("bad_person")
    return clean(perms)


def save_template(fl: ClanRadar, tid: str | None, name: str, perms: dict[str, Any]) -> str:
    """A new template, or new choices for one. Everyone who follows it changes with it, but for their exceptions."""
    name = " ".join(name.split())[:NAME_MAX]
    perms = _on_map(fl, check_perms(perms))
    have = templates(fl)
    if not name:
        raise Refused("no_name")
    if tid is not None and tid not in have:
        raise Refused("not_found")
    if any(t["name"].casefold() == name.casefold() for k, t in have.items() if k != tid):
        raise Refused("name_taken")
    if tid is None:
        if len(have) >= MAX_TEMPLATES:
            raise Refused("too_many")
        tid = secrets.token_hex(4)
    fl.data[TEMPLATES] = {**have, tid: {"name": name, "perms": perms}}
    access = fl.data.setdefault("access", {})
    for uid, entry in access.items():
        if entry.get("template") == tid:
            access[uid] = _follow(fl, fl.data[TEMPLATES][tid], tid, _own_parts(entry), entry)
    return tid


def delete_template(fl: ClanRadar, tid: str) -> None:
    """Whoever follows it keeps exactly what they can do now, as their own choices."""
    have = templates(fl)
    if tid not in have:
        raise Refused("not_found")
    fl.data[TEMPLATES] = {k: t for k, t in have.items() if k != tid}
    access = fl.data.setdefault("access", {})
    for uid, entry in access.items():
        if entry.get("template") == tid:
            access[uid] = clean(entry)


def set_advanced(fl: ClanRadar, uid: str, tid: str | None, own: list[str], perms: dict[str, Any]) -> dict[str, Any]:
    """One login's choices from Advanced: a template with its exceptions, or no template and all its own."""
    perms = check_perms(perms)
    if tid is None:
        entry = _on_map(fl, perms)
    else:
        have = templates(fl)
        if tid not in have:
            raise Refused("not_found")
        entry = _follow(fl, have[tid], tid, own, perms)
    fl.data.setdefault("access", {})[uid] = entry
    return entry


def forget_people(fl: ClanRadar, gone: set[str]) -> None:
    """Someone was removed: take them out of every list, so a new person with the same name doesn't take their place."""
    sets = [*fl.data.get("access", {}).values(), *(t["perms"] for t in templates(fl).values())]
    for perms in sets:
        for part in ("see", "history", "driving"):
            if isinstance(perms.get(part), list):
                perms[part] = [x for x in perms[part] if x not in gone]


def list_templates(fl: ClanRadar) -> list[dict[str, Any]]:
    out = [{"id": tid, "name": t["name"], "perms": clean(t["perms"])} for tid, t in templates(fl).items()]
    return sorted(out, key=lambda t: t["name"].casefold())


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
        entry = stored.get(user.id) or {}
        out.append({
            "id": user.id,
            "name": user.name or "",
            "admin": is_admin(fl, user),
            "persons": sorted(people.get(user.id, [])),
            "phone": has_phone(fl, user),
            "perms": perms_for(fl, user),
            "custom": user.id in stored,
            "template": entry.get("template") if entry.get("template") in templates(fl) else None,
            "own": _own_parts(entry),
            "advanced": is_advanced(entry),
        })
    return sorted(out, key=lambda u: u["name"].lower())
